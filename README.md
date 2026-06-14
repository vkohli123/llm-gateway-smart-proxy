# LLM Gateway / Smart Proxy

Self-hosted OpenAI-compatible LLM Gateway with semantic caching, provider failover, token-aware budgets, cost tracking, and observability dashboard.

![Dashboard Screenshot](dashboard_screenshot.png)

## Core Features
- **Semantic Caching**: High-performance local semantic cache using the `sentence-transformers/all-MiniLM-L6-v2` embeddings model for intelligent vector similarity lookup.
- **Provider Failover**: Automatic resilient routing and retries across `mock-primary`, `mock-unreliable`, and `mock-backup` (or real providers like OpenAI, Groq, and Anthropic).
- **Token & Cost Budgets**: Strict token-aware rate limiting (TPM/TPD) and daily dollar spending controls with immediate `429 Budget exceeded` responses.
- **Observability**: Live metrics dashboard for request counts, p50/p95 latencies, real-time cache hit-rates, and per-provider cost breakdowns.

## Why this is a strong portfolio project

Most LLM demos stop at calling one model. This project demonstrates infra skills real teams care about: proxy design, provider abstraction, failure handling, caching, quotas, cost control, metrics, and frontend observability.

## Architecture

```text
Client / SDK
   │
   ▼
/v1/chat/completions  ──► gateway auth ──► token budget limiter
   │                                      │
   │                                      ▼
   │                             semantic cache lookup
   │                                      │
   ├── cache hit ────────────────────────┘
   │
   ▼
provider router ──► mock / Groq / OpenAI / Anthropic
   │                   │
   │                   └─ retry next provider on 429 / 503 / timeout
   ▼
SQLite request log + cache store ──► dashboard stats
```

## Free vs paid

This repo runs free locally using the `mock` provider. Real inference through OpenAI, Anthropic, or Groq requires their API keys and may be billed by token usage according to your provider account, plan, and selected model.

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

## Quick start: backend only

```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

Test it:

```bash
curl http://localhost:8000/health

curl -X POST http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "X-Gateway-API-Key: dev-key" \
  -d '{
    "model": "mock-free-local",
    "messages": [{"role": "user", "content": "Explain semantic caching in one sentence."}],
    "temperature": 0,
    "max_tokens": 120
  }'
```

Run the same request twice. The second request should return:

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

## Running the Caching Benchmark

To run the quick caching benchmark demonstrating No Cache, Exact Cache, and Semantic Cache performance, execute the script:

```bash
python scripts/benchmark.py
```

### Example Benchmark Output Table
```text
Scenario           Requests   Hit Rate   p95 Latency  Cost Saved
No cache           1000       0%         800ms        0%
Exact cache        1000       50%        120ms        50%
Semantic cache     1000       68%        80ms         64%
```

## Testing Budget Limits & Outages

### 1. Daily Budget Blocking
To verify the token-aware budget blocking feature:
1. Change `DOLLARS_PER_DAY_PER_KEY=0.00001` in your `.env` file.
2. Send a request to `http://localhost:8000/v1/chat/completions`.
3. Send any subsequent request. The gateway will instantly block the request and return:
   `HTTP 429: {"detail": "Budget exceeded"}`

### 2. Mock Provider Failover
The gateway ships with `mock-unreliable` (always fails with 503) and `mock-backup` (succeeds).
1. Configure `PROVIDER_ORDER=mock-unreliable,mock-backup` in `.env`.
2. Send a request. The gateway will attempt to hit `mock-unreliable`, catch the 503, retry `mock-backup` successfully, and log `provider=mock-backup` to the dashboard!

## Environment variables

| Variable | Purpose | Default |
|---|---|---|
| `PROVIDER_ORDER` | Failover order | `mock-primary,mock-unreliable,mock-backup,groq,openai,anthropic` |
| `GATEWAY_API_KEYS` | Comma-separated gateway keys | empty = dev mode |
| `ENABLE_SEMANTIC_CACHE` | Enable cache lookup/store | `true` |
| `SEMANTIC_CACHE_THRESHOLD` | Cosine similarity threshold | `0.88` |
| `TOKENS_PER_MINUTE_PER_KEY` | Per-key TPM budget | `80000` |
| `TOKENS_PER_DAY_PER_KEY` | Per-key daily token budget | `1000000` |
| `DOLLARS_PER_DAY_PER_KEY` | Per-key daily cost budget | `10` |
| `GROQ_API_KEY` | Groq key | empty |
| `OPENAI_API_KEY` | OpenAI key | empty |
| `ANTHROPIC_API_KEY` | Anthropic key | empty |
| `SQLITE_PATH` | SQLite database path | `./gateway.db` |

## API compatibility

### Chat completions

```http
POST /v1/chat/completions
X-Gateway-API-Key: dev-key
Content-Type: application/json
```

Body shape follows the familiar OpenAI Chat Completions style:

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

Response headers added by the gateway:

| Header | Meaning |
|---|---|
| `X-LLM-Gateway-Provider` | Provider that served the response |
| `X-LLM-Gateway-Cache` | `HIT` or `MISS` |
| `X-LLM-Gateway-Cache-Score` | Similarity score on cache hits |
| `X-LLM-Gateway-Cost-USD` | Estimated cost for misses |

## Production hardening checklist

Use this as the next set of portfolio upgrades:

1. Replace SQLite cache with Postgres + pgvector or Redis Vector Similarity Search.
2. Replace the local hashed embedding fallback with a stronger embedding model.
3. Add streaming SSE passthrough.
4. Add Prometheus `/metrics` exposition and Grafana dashboard JSON.
5. Add per-team API keys and admin UI for budgets.
6. Add golden benchmark scripts: cache hit-rate, failover latency, p95 under load.
7. Add Kubernetes manifests, HPA, and Terraform.
8. Add request redaction for PII before logging.

## Suggested resume bullets

- Built an OpenAI-compatible LLM gateway with semantic caching, provider failover, token budgets, and cost-per-request observability.
- Reduced repeated LLM calls through vector-similarity caching with configurable hit thresholds and dashboarded cache hit-rate/p95 latency.
- Implemented provider failover across OpenAI-compatible and Anthropic APIs, retrying on 429/503/timeouts while preserving request telemetry.

## Testing

```bash
cd backend
pytest -q
```

## License

MIT
