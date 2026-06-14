from __future__ import annotations

import hashlib
import time
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .cache import SemanticCache
from .config import Settings, get_settings
from .embeddings import LocalHashEmbedding, SentenceTransformerEmbedding
from .models import ChatCompletionRequest
from .providers import AnthropicProvider, MockProvider, MockUnreliableProvider, OpenAICompatibleProvider, ProviderError
from .rate_limit import TokenBudgetLimiter
from .storage import GatewayStore
from .tokenizer import canonical_prompt, estimate_request_tokens

settings = get_settings()
store = GatewayStore(settings.sqlite_path)
embedder = SentenceTransformerEmbedding("sentence-transformers/all-MiniLM-L6-v2")
semantic_cache = SemanticCache(
    store=store,
    embedder=embedder,
    threshold=settings.semantic_cache_threshold,
    max_candidates=settings.semantic_cache_max_candidates,
)
limiter = TokenBudgetLimiter(
    tokens_per_minute=settings.tokens_per_minute_per_key,
    tokens_per_day=settings.tokens_per_day_per_key,
    dollars_per_day=settings.dollars_per_day_per_key,
)

app = FastAPI(title=settings.app_name, version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[
    "X-LLM-Gateway-Provider",
    "X-LLM-Gateway-Cache",
    "X-LLM-Gateway-Cache-Score",
    "X-LLM-Gateway-Cost-Usd",
    ],
)

def _hash_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:16]


async def gateway_key(
    authorization: Annotated[str | None, Header()] = None,
    x_gateway_api_key: Annotated[str | None, Header()] = None,
) -> str:
    raw = x_gateway_api_key or ""
    if authorization and authorization.lower().startswith("bearer "):
        raw = authorization.split(" ", 1)[1].strip()

    accepted = settings.accepted_gateway_keys
    if not accepted:
        return _hash_key(raw or "dev-key")
    if raw not in accepted:
        raise HTTPException(status_code=401, detail="Invalid gateway API key")
    return _hash_key(raw)


def build_providers(settings: Settings):
    providers = {
        "mock": MockProvider(
            name="mock",
            input_price=settings.mock_input_price_per_million,
            output_price=settings.mock_output_price_per_million,
        ),
        "mock-primary": MockProvider(
            name="mock-primary",
            input_price=settings.mock_input_price_per_million,
            output_price=settings.mock_output_price_per_million,
        ),
        "mock-unreliable": MockUnreliableProvider(),
        "mock-backup": MockProvider(
            name="mock-backup",
            input_price=settings.mock_input_price_per_million,
            output_price=settings.mock_output_price_per_million,
        ),
        "openai": OpenAICompatibleProvider(
            name="openai",
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
            default_model=settings.openai_default_model,
            timeout_seconds=settings.provider_timeout_seconds,
            input_price_per_million=settings.openai_input_price_per_million,
            output_price_per_million=settings.openai_output_price_per_million,
        ),
        "groq": OpenAICompatibleProvider(
            name="groq",
            api_key=settings.groq_api_key,
            base_url=settings.groq_base_url,
            default_model=settings.groq_default_model,
            timeout_seconds=settings.provider_timeout_seconds,
            input_price_per_million=settings.groq_input_price_per_million,
            output_price_per_million=settings.groq_output_price_per_million,
        ),
        "anthropic": AnthropicProvider(
            api_key=settings.anthropic_api_key,
            base_url=settings.anthropic_base_url,
            default_model=settings.anthropic_default_model,
            anthropic_version=settings.anthropic_version,
            timeout_seconds=settings.provider_timeout_seconds,
            input_price_per_million=settings.anthropic_input_price_per_million,
            output_price_per_million=settings.anthropic_output_price_per_million,
        ),
    }
    return [providers[p] for p in settings.provider_names if p in providers]


@app.get("/health")
def health():
    return {"status": "ok", "service": settings.app_name, "providers": settings.provider_names}


@app.get("/metrics")
def metrics():
    # JSON metrics for the dashboard. Add Prometheus exposition here if desired.
    return store.stats()


@app.get("/dashboard/stats")
def dashboard_stats():
    return store.stats()


@app.get("/dashboard/recent")
def dashboard_recent(limit: int = 25):
    return {"requests": store.recent_requests(limit)}


@app.post("/v1/chat/completions")
async def chat_completions(
    req: ChatCompletionRequest,
    request: Request,
    api_key_hash: Annotated[str, Depends(gateway_key)],
):
    started = time.perf_counter()
    prompt = canonical_prompt(req)
    estimated_tokens = estimate_request_tokens(req)
    limiter.assert_cost_budget(api_key_hash)
    limiter.reserve(api_key_hash, estimated_tokens)

    if req.stream:
        raise HTTPException(status_code=400, detail="Streaming is intentionally disabled in this starter; add SSE passthrough as a next milestone")

    should_cache = (
        settings.enable_semantic_cache
        and (req.temperature is None or req.temperature <= settings.cache_only_temperature_lte)
    )

    if should_cache:
        hit = semantic_cache.lookup(prompt)
        if hit:
            latency_ms = (time.perf_counter() - started) * 1000
            usage = hit.response.get("usage") or {}
            store.log_request(
                api_key_hash=api_key_hash,
                provider=hit.provider,
                model=hit.model,
                status="ok",
                cache_hit=True,
                latency_ms=latency_ms,
                prompt_tokens=int(usage.get("prompt_tokens", 0)),
                completion_tokens=int(usage.get("completion_tokens", 0)),
                total_tokens=int(usage.get("total_tokens", 0)),
                cost_usd=0.0,
            )
            return JSONResponse(
                content=hit.response,
                headers={
                    "X-LLM-Gateway-Cache": "HIT",
                    "X-LLM-Gateway-Cache-Score": f"{hit.score:.4f}",
                    "X-LLM-Gateway-Provider": hit.provider,
                },
            )

    errors: list[str] = []
    for provider in build_providers(settings):
        try:
            result = await provider.chat_completion(req)
            latency_ms = (time.perf_counter() - started) * 1000
            limiter.record_cost(api_key_hash, result.cost_usd)
            if should_cache:
                semantic_cache.store_response(prompt, result.response, result.provider, result.model)
            store.log_request(
                api_key_hash=api_key_hash,
                provider=result.provider,
                model=result.model,
                status="ok",
                cache_hit=False,
                latency_ms=latency_ms,
                prompt_tokens=result.usage.prompt_tokens,
                completion_tokens=result.usage.completion_tokens,
                total_tokens=result.usage.total_tokens,
                cost_usd=result.cost_usd,
            )
            return JSONResponse(
                content=result.response,
                headers={
                    "X-LLM-Gateway-Cache": "MISS",
                    "X-LLM-Gateway-Provider": result.provider,
                    "X-LLM-Gateway-Cost-USD": f"{result.cost_usd:.8f}",
                },
            )
        except ProviderError as exc:
            errors.append(f"{exc.provider}:{exc.status_code}:{exc.message[:180]}")
            if not exc.retryable:
                break

    latency_ms = (time.perf_counter() - started) * 1000
    store.log_request(
        api_key_hash=api_key_hash,
        provider="none",
        model=req.model or "unknown",
        status="error",
        cache_hit=False,
        latency_ms=latency_ms,
        prompt_tokens=estimated_tokens,
        completion_tokens=0,
        total_tokens=estimated_tokens,
        cost_usd=0.0,
        error=" | ".join(errors),
    )
    raise HTTPException(status_code=503, detail={"message": "All providers failed", "errors": errors})
