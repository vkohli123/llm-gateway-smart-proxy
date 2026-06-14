from __future__ import annotations

import time
import uuid
from typing import Any

import httpx

from .models import ChatCompletionRequest, ProviderResult, Usage
from .tokenizer import canonical_prompt, estimate_tokens_from_text, message_content_to_text


class ProviderError(Exception):
    def __init__(self, provider: str, status_code: int, message: str, retryable: bool):
        super().__init__(message)
        self.provider = provider
        self.status_code = status_code
        self.message = message
        self.retryable = retryable


def _usage_from_openai_response(body: dict[str, Any]) -> Usage:
    usage = body.get("usage") or {}
    prompt_tokens = int(usage.get("prompt_tokens") or usage.get("input_tokens") or 0)
    completion_tokens = int(usage.get("completion_tokens") or usage.get("output_tokens") or 0)
    total_tokens = int(usage.get("total_tokens") or prompt_tokens + completion_tokens)
    return Usage(prompt_tokens=prompt_tokens, completion_tokens=completion_tokens, total_tokens=total_tokens)


def calculate_cost(usage: Usage, input_price_per_million: float, output_price_per_million: float) -> float:
    return (
        usage.prompt_tokens * input_price_per_million + usage.completion_tokens * output_price_per_million
    ) / 1_000_000


class BaseProvider:
    name: str

    async def chat_completion(self, req: ChatCompletionRequest) -> ProviderResult:
        raise NotImplementedError


class MockProvider(BaseProvider):
    def __init__(self, name: str = "mock", model: str = "mock-free-local", input_price: float = 0.0, output_price: float = 0.0):
        self.name = name
        self.model = model
        self.input_price = input_price
        self.output_price = output_price

    async def chat_completion(self, req: ChatCompletionRequest) -> ProviderResult:
        prompt = canonical_prompt(req)
        last_user = ""
        for message in reversed(req.messages):
            if message.role == "user":
                last_user = message_content_to_text(message.content)
                break
        content = (
            f"[{self.name}] This is a free local demo response from the LLM Gateway.\n\n"
            f"You asked: {last_user[:600]}\n\n"
            "To use real inference, set GROQ_API_KEY, OPENAI_API_KEY, or ANTHROPIC_API_KEY and update PROVIDER_ORDER."
        )
        prompt_tokens = estimate_tokens_from_text(prompt)
        completion_tokens = estimate_tokens_from_text(content)
        usage = Usage(prompt_tokens=prompt_tokens, completion_tokens=completion_tokens, total_tokens=prompt_tokens + completion_tokens)
        response = {
            "id": f"chatcmpl-mock-{uuid.uuid4().hex[:12]}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": req.model or self.model,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": content},
                    "finish_reason": "stop",
                }
            ],
            "usage": usage.model_dump(),
        }
        cost = calculate_cost(usage, self.input_price, self.output_price)
        return ProviderResult(provider=self.name, model=response["model"], response=response, usage=usage, cost_usd=cost)


class MockUnreliableProvider(BaseProvider):
    name = "mock-unreliable"

    async def chat_completion(self, req: ChatCompletionRequest) -> ProviderResult:
        raise ProviderError(
            provider=self.name,
            status_code=503,
            message="Service Unavailable (Simulated flaky network/provider outage)",
            retryable=True,
        )


class OpenAICompatibleProvider(BaseProvider):
    def __init__(
        self,
        *,
        name: str,
        api_key: str,
        base_url: str,
        default_model: str,
        timeout_seconds: float,
        input_price_per_million: float,
        output_price_per_million: float,
    ):
        self.name = name
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.default_model = default_model
        self.timeout_seconds = timeout_seconds
        self.input_price_per_million = input_price_per_million
        self.output_price_per_million = output_price_per_million

    async def chat_completion(self, req: ChatCompletionRequest) -> ProviderResult:
        if not self.api_key:
            raise ProviderError(self.name, 401, f"{self.name} API key is not configured", retryable=True)
        body = req.model_dump(exclude_none=True)
        body["model"] = req.model or self.default_model
        body["stream"] = False
        url = f"{self.base_url}/chat/completions"
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                resp = await client.post(url, headers=headers, json=body)
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            raise ProviderError(self.name, 503, str(exc), retryable=True) from exc

        if resp.status_code >= 400:
            retryable = resp.status_code in {408, 409, 429, 500, 502, 503, 504}
            raise ProviderError(self.name, resp.status_code, resp.text[:1000], retryable=retryable)

        data = resp.json()
        usage = _usage_from_openai_response(data)
        cost = calculate_cost(usage, self.input_price_per_million, self.output_price_per_million)
        return ProviderResult(provider=self.name, model=data.get("model", body["model"]), response=data, usage=usage, cost_usd=cost)


class AnthropicProvider(BaseProvider):
    name = "anthropic"

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        default_model: str,
        anthropic_version: str,
        timeout_seconds: float,
        input_price_per_million: float,
        output_price_per_million: float,
    ):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.default_model = default_model
        self.anthropic_version = anthropic_version
        self.timeout_seconds = timeout_seconds
        self.input_price_per_million = input_price_per_million
        self.output_price_per_million = output_price_per_million

    def _to_anthropic_body(self, req: ChatCompletionRequest) -> dict[str, Any]:
        system_parts: list[str] = []
        messages: list[dict[str, str]] = []
        for m in req.messages:
            text = message_content_to_text(m.content)
            if m.role == "system":
                system_parts.append(text)
            elif m.role in {"user", "assistant"}:
                messages.append({"role": m.role, "content": text})
            else:
                messages.append({"role": "user", "content": text})
        body: dict[str, Any] = {
            "model": req.model or self.default_model,
            "max_tokens": req.max_tokens or 512,
            "messages": messages,
        }
        if system_parts:
            body["system"] = "\n\n".join(system_parts)
        # Some new Claude models reject non-default sampling values; omit when absent/default.
        if req.temperature not in (None, 0, 0.0):
            body["temperature"] = req.temperature
        return body

    async def chat_completion(self, req: ChatCompletionRequest) -> ProviderResult:
        if not self.api_key:
            raise ProviderError(self.name, 401, "Anthropic API key is not configured", retryable=True)
        url = f"{self.base_url}/v1/messages"
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": self.anthropic_version,
            "content-type": "application/json",
        }
        body = self._to_anthropic_body(req)
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                resp = await client.post(url, headers=headers, json=body)
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            raise ProviderError(self.name, 503, str(exc), retryable=True) from exc

        if resp.status_code >= 400:
            retryable = resp.status_code in {408, 409, 429, 500, 502, 503, 504}
            raise ProviderError(self.name, resp.status_code, resp.text[:1000], retryable=retryable)

        data = resp.json()
        text = "".join(part.get("text", "") for part in data.get("content", []) if isinstance(part, dict))
        raw_usage = data.get("usage") or {}
        usage = Usage(
            prompt_tokens=int(raw_usage.get("input_tokens") or 0),
            completion_tokens=int(raw_usage.get("output_tokens") or 0),
            total_tokens=int(raw_usage.get("input_tokens") or 0) + int(raw_usage.get("output_tokens") or 0),
        )
        transformed = {
            "id": data.get("id", f"msg_{uuid.uuid4().hex[:12]}"),
            "object": "chat.completion",
            "created": int(time.time()),
            "model": data.get("model", body["model"]),
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": text},
                    "finish_reason": data.get("stop_reason") or "stop",
                }
            ],
            "usage": usage.model_dump(),
            "_raw_provider_response": data,
        }
        cost = calculate_cost(usage, self.input_price_per_million, self.output_price_per_million)
        return ProviderResult(provider=self.name, model=transformed["model"], response=transformed, usage=usage, cost_usd=cost)
