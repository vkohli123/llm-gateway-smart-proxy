# LLM Gateway / Smart Proxy

> **Self-hosted OpenAI-compatible gateway for resilient, cost-aware LLM traffic.**  
> This project demonstrates production-style AI infrastructure: semantic caching, provider failover, token-aware budgets, cost attribution, and live observability.

![Dashboard Screenshot](dashboard_screenshot.png)

<p>
  <img alt="Python" src="https://img.shields.io/badge/Python-3.11%2B-blue">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-Gateway-green">
  <img alt="Next.js" src="https://img.shields.io/badge/Next.js-Dashboard-black">
  <img alt="SQLite" src="https://img.shields.io/badge/SQLite-Telemetry-lightgrey">
  <img alt="License" src="https://img.shields.io/badge/License-MIT-purple">
</p>

## Executive summary

Most LLM applications call one provider directly. This project builds the missing infrastructure layer in front of providers: a gateway that accepts OpenAI-style chat completion requests, authenticates gateway keys, checks token/cost budgets, serves cache hits when prompts are semantically similar, routes misses through an ordered provider chain, records telemetry, and exposes a dashboard for latency, cache hit-rate, provider usage, and estimated spend.

The design maps closely to problems real platform teams solve:

- **Reliability:** retry/failover on provider 429, 5xx, network errors, and timeouts.
- **Cost control:** configurable per-key token and daily dollar budgets.
- **Latency optimization:** semantic caching for repeated or near-duplicate prompts.
- **Portability:** mock provider for free local demos; OpenAI-compatible and Anthropic adapters for real inference.
- **Observability:** request logs, p50/p95 latency, cache hit-rate, provider breakdown, and cost tracking.

## Architecture

![Architecture](docs/images/architecture.svg)

```mermaid
flowchart LR
    A[Client / SDK] --> B[FastAPI Gateway<br>/v1/chat/completions]
    B --> C[Gateway API Key Auth]
    C --> D[Token + Dollar Budget Limiter]
    D --> E{Cacheable?<br/>temperature <= threshold}
    E -- yes --> F[Semantic Cache Lookup<br/>Embedding + Cosine Similarity]
    F -- hit --> G[Return Cached Response<br/>X-LLM-Gateway-Cache: HIT]
    F -- miss --> H[Provider Router]
    E -- no --> H
    H --> I[Mock Provider]
    H --> J[Groq / OpenAI Compatible]
    H --> K[Anthropic Adapter]
    I --> L[SQLite Telemetry + Cache Store]
    J --> L
    K --> L
    L --> M[Next.js Dashboard]
```

More details:

- [Architecture deep dive](docs/ARCHITECTURE.md)
- [API reference](docs/API.md)
- [Benchmark methodology](docs/BENCHMARKS.md)
- [Operations guide](docs/OPERATIONS.md)
- [Security notes](docs/SECURITY.md)
- [Production roadmap](docs/ROADMAP.md)

## Core features

| Capability | What it demonstrates |
|---|---|
| OpenAI-compatible endpoint | Drop-in `/v1/chat/completions` style API for clients and SDKs |
| Semantic cache | Embedding-based similarity lookup using configurable cosine threshold |
| Provider failover | Ordered routing across mock, Groq, OpenAI-compatible, and Anthropic providers |
| Budget enforcement | Per-key token-per-minute, token-per-day, and dollar-per-day controls |
| Cost tracking | Estimated cost attribution from provider usage metadata |
| Telemetry store | SQLite-backed request logs and cache entries for local demos |
| Dashboard | Next.js UI for traffic, cache hit-rate, p50/p95 latency, provider mix, and cost |
| Free demo mode | Mock provider lets reviewers run the project without paid API keys |

## Request lifecycle

```mermaid
sequenceDiagram
    participant C as Client
    participant G as Gateway
    participant B as Budget Limiter
    participant S as Semantic Cache
    participant R as Provider Router
    participant P as Provider
    participant DB as SQLite Store
    participant D as Dashboard

    C->>G: POST /v1/chat/completions
    G->>G: Validate gateway key
    G->>B: Reserve estimated tokens
    B-->>G: Allowed
    G->>S: Lookup canonical prompt
    alt Cache hit
        S-->>G: Cached response + similarity score
        G->>DB: Log HIT request
        G-->>C: Response + cache headers
    else Cache miss
        G->>R: Route provider chain
        R->>P: Call provider
        P-->>R: Completion + usage
        R-->>G: Provider result
        G->>S: Store response embedding
        G->>DB: Log MISS request
        DB-->>D: Stats and recent traffic
        G-->>C: Response + provider/cost headers
    end
```

## Quick start: backend only

```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

Health check:

```bash
curl http://localhost:8000/health
```

Test chat completion:

```bash
curl -i -X POST http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "X-Gateway-API-Key: dev-key" \
  -d '{
    "model": "mock-free-local",
    "messages": [
      {"role": "user", "content": "Explain semantic caching in one sentence."}
    ],
    "temperature": 0,
    "max_tokens": 120
  }'
```

Run the same request twice. The second response should include:

```text
X-LLM-Gateway-Cache: HIT
```

## Quick start: dashboard

In a second terminal:

```bash
cd dashboard
npm install
npm run dev
```

Open:

```text
http://localhost:3000
```

## Docker compose

```bash
docker compose up --build
```

Then open:

```text
Backend:   http://localhost:8000/health
Dashboard: http://localhost:3000
```

## Free vs paid execution

This repository runs free locally using mock providers. Real inference through OpenAI, Groq, or Anthropic requires provider API keys and may be billed according to your provider account, model, and token usage.

Recommended free demo setup:

```env
PROVIDER_ORDER=mock-primary,mock-unreliable,mock-backup,groq,openai,anthropic
GATEWAY_API_KEYS=dev-key
```

Recommended real-provider setup:

```env
PROVIDER_ORDER=groq,openai,anthropic,mock
GROQ_API_KEY=...
OPENAI_API_KEY=...
ANTHROPIC_API_KEY=...
```

## Benchmarking

Run the local benchmark:

```bash
python scripts/benchmark.py
```

The benchmark demonstrates three scenarios:

| Scenario | Goal |
|---|---|
| No cache | Unique high-temperature prompts should miss the cache |
| Exact cache | Repeated deterministic prompt should hit after first request |
| Semantic cache | Similar prompts such as “Explain Redis caching” and “What is Redis cache?” should reuse cached response if similarity crosses threshold |

Example reference table:

| Scenario | Requests | Hit Rate | p95 Latency | Cost Saved |
|---|---:|---:|---:|---:|
| No cache | 1000 | 0% | 800ms | 0% |
| Exact cache | 1000 | 50% | 120ms | 50% |
| Semantic cache | 1000 | 68% | 80ms | 64% |

See [Benchmark methodology](docs/BENCHMARKS.md) for how to present these numbers honestly in interviews.

## Testing budget limits

Set a very low daily budget:

```env
DOLLARS_PER_DAY_PER_KEY=0.00001
```

Send a request, then send another request. The gateway should reject the next request with:

```json
{"detail": "Budget exceeded"}
```

## Testing provider failover

Use an intentionally failing provider followed by a backup:

```env
PROVIDER_ORDER=mock-unreliable,mock-backup
```

Send a request. The gateway should attempt `mock-unreliable`, observe a retryable 503, retry `mock-backup`, and log the final provider in dashboard telemetry.

## Environment variables

| Variable | Purpose | Default |
|---|---|---|
| `PROVIDER_ORDER` | Ordered provider failover chain | `mock-primary,mock-unreliable,mock-backup,groq,openai,anthropic` |
| `GATEWAY_API_KEYS` | Comma-separated gateway keys | Empty = local dev mode |
| `ENABLE_SEMANTIC_CACHE` | Enable cache lookup/store | `true` |
| `SEMANTIC_CACHE_THRESHOLD` | Cosine similarity hit threshold | `0.88` |
| `SEMANTIC_CACHE_MAX_CANDIDATES` | Recent cache rows scanned per lookup | `500` |
| `CACHE_ONLY_TEMPERATURE_LTE` | Only cache deterministic/low-temperature requests | `0.2` |
| `TOKENS_PER_MINUTE_PER_KEY` | Per-key TPM budget | `80000` |
| `TOKENS_PER_DAY_PER_KEY` | Per-key daily token budget | `1000000` |
| `DOLLARS_PER_DAY_PER_KEY` | Per-key daily cost budget | `10` |
| `GROQ_API_KEY` | Groq API key | empty |
| `OPENAI_API_KEY` | OpenAI API key | empty |
| `ANTHROPIC_API_KEY` | Anthropic API key | empty |
| `SQLITE_PATH` | SQLite database path | `./gateway.db` |

## API compatibility

```http
POST /v1/chat/completions
X-Gateway-API-Key: dev-key
Content-Type: application/json
```

Request body follows the familiar OpenAI Chat Completions shape:

```json
{
  "model": "mock-free-local",
  "messages": [
    {"role": "system", "content": "You are concise."},
    {"role": "user", "content": "What does this gateway do?"}
  ],
  "temperature": 0,
  "max_tokens": 120
}
```

Gateway response headers:

| Header | Meaning |
|---|---|
| `X-LLM-Gateway-Provider` | Provider that served the response |
| `X-LLM-Gateway-Cache` | `HIT` or `MISS` |
| `X-LLM-Gateway-Cache-Score` | Similarity score for cache hits |
| `X-LLM-Gateway-Cost-USD` | Estimated cost for cache misses |

## What makes this portfolio-grade

This is not just a chatbot demo. It shows platform-engineering judgment:

1. **Abstraction:** provider-specific APIs are hidden behind a gateway contract.
2. **Resilience:** provider failures are treated as expected distributed-system behavior.
3. **Economics:** token and dollar budgets are first-class controls.
4. **Performance:** repeated/near-duplicate prompts can avoid provider round trips.
5. **Observability:** every request contributes to measurable latency, cost, provider, and cache metrics.
6. **Local reproducibility:** reviewers can run it without paid provider keys.

## Production hardening roadmap

- Replace SQLite cache with Postgres + pgvector or Redis Vector Similarity Search.
- Replace in-memory budgets with Redis-backed distributed counters.
- Add streaming SSE passthrough.
- Add Prometheus `/metrics` exposition and Grafana dashboard JSON.
- Add per-team API keys, admin budget UI, and usage export.
- Add load tests for cache hit-rate, failover latency, and p95 under concurrency.
- Add Kubernetes manifests, HPA, and Terraform.
- Add request/response redaction before telemetry persistence.
- Add response safety filters and cache invalidation policy.
- Add model-aware pricing registry with versioned price history.

## Resume bullets

- Built an OpenAI-compatible LLM gateway with semantic caching, provider failover, token budgets, and cost-per-request observability.
- Implemented vector-similarity caching with configurable cosine thresholds, reducing repeated provider calls for exact and semantically similar prompts.
- Designed resilient provider routing across mock, OpenAI-compatible, Groq, and Anthropic adapters with retry handling for 429/5xx/timeouts.
- Added dashboard telemetry for request volume, cache hit-rate, p50/p95 latency, provider breakdown, token usage, and estimated spend.

## Testing

```bash
cd backend
pytest -q
```

## License

MIT
