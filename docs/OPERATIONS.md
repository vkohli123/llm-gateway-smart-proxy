# Operations Guide

## Local runbook

### 1. Start backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

### 2. Start dashboard

```bash
cd dashboard
npm install
npm run dev
```

### 3. Open services

```text
Backend health: http://localhost:8000/health
Dashboard:      http://localhost:3000
```

## Docker runbook

```bash
docker compose up --build
```

Stop:

```bash
docker compose down
```

Reset local DB:

```bash
rm -f backend/gateway.db gateway.db
```

## Common verification checks

### Health

```bash
curl http://localhost:8000/health
```

### Cache hit check

```bash
curl -i -X POST http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "X-Gateway-API-Key: dev-key" \
  -d '{"model":"mock-free-local","messages":[{"role":"user","content":"Explain caching"}],"temperature":0,"max_tokens":80}'
```

Run twice. The second response should include:

```text
X-LLM-Gateway-Cache: HIT
```

### Failover check

Set:

```env
PROVIDER_ORDER=mock-unreliable,mock-backup
```

Restart backend, then send a request. Expected result:

```text
X-LLM-Gateway-Provider: mock-backup
```

### Budget check

Set:

```env
DOLLARS_PER_DAY_PER_KEY=0.00001
```

Restart backend and send repeated requests. Expected result:

```http
429 Too Many Requests
```

with:

```json
{"detail": "Budget exceeded"}
```

## Observability

The dashboard polls:

```text
GET /dashboard/stats
GET /dashboard/recent?limit=8
```

It displays:

- total request count
- cache hit-rate
- p50 latency
- p95 latency
- average latency
- total estimated cost
- provider breakdown
- recent request rows

## Troubleshooting

### Backend cannot import packages

Run:

```bash
cd backend
source .venv/bin/activate
pip install -r requirements.txt
```

### Dashboard cannot reach backend

Check:

```bash
curl http://localhost:8000/health
```

Then set:

```env
NEXT_PUBLIC_GATEWAY_URL=http://localhost:8000
```

### Cache does not hit

Check:

- `ENABLE_SEMANTIC_CACHE=true`
- `temperature <= CACHE_ONLY_TEMPERATURE_LTE`
- prompt similarity is high enough
- `SEMANTIC_CACHE_THRESHOLD` is not too strict
- request is sent with same or similar prompt structure

### Provider always falls back to mock

Check real provider keys:

```env
GROQ_API_KEY=...
OPENAI_API_KEY=...
ANTHROPIC_API_KEY=...
```

Check provider order:

```env
PROVIDER_ORDER=groq,openai,anthropic,mock
```

### SQLite locked errors

For local demos, avoid running many backend processes sharing the same SQLite file. Production should use Postgres or Redis.

## Production deployment notes

### Recommended production architecture

```mermaid
flowchart LR
    A[Client Apps] --> B[API Gateway / Load Balancer]
    B --> C[LLM Gateway Pods]
    C --> D[(Redis<br/>rate limits + cache)]
    C --> E[(Postgres + pgvector<br/>semantic cache)]
    C --> F[(Telemetry Store)]
    C --> G[LLM Providers]
    F --> H[Prometheus / Grafana]
```

### Production hardening checklist

- Use HTTPS only.
- Store provider keys in a secret manager.
- Use Redis for distributed rate limits.
- Use pgvector/Redis vector DB for semantic cache.
- Add request/response PII redaction.
- Add audit logs for budget changes.
- Add per-team keys and ownership metadata.
- Add Prometheus metrics and tracing.
- Add CI tests for cache/failover/budget behavior.
- Add canary rollout and rollback strategy.
