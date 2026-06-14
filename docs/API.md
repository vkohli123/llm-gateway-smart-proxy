# API Reference

## Base URL

Local backend:

```text
http://localhost:8000
```

## Authentication

Use either:

```http
X-Gateway-API-Key: dev-key
```

or:

```http
Authorization: Bearer dev-key
```

When `GATEWAY_API_KEYS` is empty, the backend behaves in local dev mode. When configured, requests must provide one of the accepted keys.

## Health

```http
GET /health
```

Example response:

```json
{
  "status": "ok",
  "service": "LLM Gateway / Smart Proxy",
  "providers": ["mock-primary", "mock-unreliable", "mock-backup", "groq", "openai", "anthropic"]
}
```

## Chat completions

```http
POST /v1/chat/completions
Content-Type: application/json
X-Gateway-API-Key: dev-key
```

### Request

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

### Response

The response follows an OpenAI-style chat completion shape:

```json
{
  "id": "chatcmpl-mock-...",
  "object": "chat.completion",
  "created": 1760000000,
  "model": "mock-free-local",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "[mock-primary] This is a free local demo response..."
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 10,
    "completion_tokens": 30,
    "total_tokens": 40
  }
}
```

### Gateway response headers

| Header | Example | Meaning |
|---|---|---|
| `X-LLM-Gateway-Provider` | `mock-primary` | Provider that served the request |
| `X-LLM-Gateway-Cache` | `HIT` / `MISS` | Whether semantic/exact cache served the response |
| `X-LLM-Gateway-Cache-Score` | `0.9321` | Cosine similarity score for cache hits |
| `X-LLM-Gateway-Cost-USD` | `0.00000123` | Estimated provider cost for cache misses |

## Dashboard stats

```http
GET /dashboard/stats
```

Example response:

```json
{
  "total_requests": 42,
  "cache_hit_rate": 0.5,
  "p50_latency_ms": 12.3,
  "p95_latency_ms": 80.4,
  "avg_latency_ms": 24.1,
  "total_cost_usd": 0.00042,
  "provider_breakdown": {
    "mock-primary": 20,
    "mock-backup": 22
  }
}
```

## Recent requests

```http
GET /dashboard/recent?limit=8
```

Example response:

```json
{
  "requests": [
    {
      "id": 1,
      "created_at": 1760000000.0,
      "api_key_hash": "abc123",
      "provider": "mock-primary",
      "model": "mock-free-local",
      "status": "ok",
      "cache_hit": 0,
      "latency_ms": 34.2,
      "prompt_tokens": 10,
      "completion_tokens": 30,
      "total_tokens": 40,
      "cost_usd": 0.000001,
      "error": null
    }
  ]
}
```

## Metrics endpoint

```http
GET /metrics
```

Currently returns the same JSON statistics used by the dashboard. A production version can expose Prometheus format from this endpoint.

## Error responses

### Invalid gateway key

```http
401 Unauthorized
```

```json
{"detail": "Invalid gateway API key"}
```

### Token rate limit exceeded

```http
429 Too Many Requests
```

```json
{"detail": "Token rate limit exceeded for this gateway key"}
```

### Daily token budget exceeded

```http
429 Too Many Requests
```

```json
{"detail": "Daily token budget exceeded for this gateway key"}
```

### Daily dollar budget exceeded

```http
429 Too Many Requests
```

```json
{"detail": "Budget exceeded"}
```

### Streaming disabled

```http
400 Bad Request
```

```json
{
  "detail": "Streaming is intentionally disabled in this starter; add SSE passthrough as a next milestone"
}
```

### All providers failed

```http
503 Service Unavailable
```

```json
{
  "detail": {
    "message": "All providers failed",
    "errors": [
      "mock-unreliable:503:Service Unavailable..."
    ]
  }
}
```

## OpenAI client compatibility note

Because the gateway exposes `/v1/chat/completions` and accepts an OpenAI-style body, many OpenAI-compatible clients can be pointed at the gateway base URL with minimal changes. Use the gateway API key as the client key in local demos.
