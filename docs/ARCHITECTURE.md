# Architecture Deep Dive

## System goal

The LLM Gateway / Smart Proxy sits between client applications and external LLM providers. Its job is to make LLM usage more reliable, cheaper, observable, and easier to control.

Instead of every application calling OpenAI, Groq, or Anthropic directly, applications send OpenAI-style requests to the gateway. The gateway then decides whether to serve the response from cache, route it to a provider, retry another provider, or block it because a token/cost budget has been exceeded.

## High-level architecture

![Architecture](images/architecture.svg)

```mermaid
flowchart TB
    subgraph ClientSide["Client Layer"]
        A[App / SDK / curl]
    end

    subgraph Gateway["Gateway Backend - FastAPI"]
        B[/v1/chat/completions]
        C[Gateway API Key Auth]
        D[Token + Dollar Budget Limiter]
        E[Canonical Prompt Builder]
        F[Semantic Cache]
        G[Provider Router]
    end

    subgraph Providers["Provider Layer"]
        H[Mock Provider]
        I[OpenAI-compatible Provider<br/>OpenAI / Groq]
        J[Anthropic Provider]
    end

    subgraph Data["Local Data Plane"]
        K[(SQLite semantic_cache)]
        L[(SQLite request_logs)]
    end

    subgraph UI["Observability"]
        M[Next.js Dashboard]
    end

    A --> B --> C --> D --> E --> F
    F -- hit --> B
    F -- miss --> G
    G --> H
    G --> I
    G --> J
    H --> L
    I --> L
    J --> L
    F --> K
    L --> M
    K --> M
```

## Main components

### 1. FastAPI gateway

The backend exposes `/health`, `/metrics`, `/dashboard/stats`, `/dashboard/recent`, and `/v1/chat/completions`.

The critical endpoint is `/v1/chat/completions`. It follows an OpenAI-like request/response shape so clients can be adapted with minimal changes.

Responsibilities:

- Parse chat completion requests.
- Authenticate gateway keys.
- Estimate token usage before provider calls.
- Enforce per-key budgets.
- Check semantic cache for deterministic requests.
- Route cache misses to providers.
- Record telemetry for both cache hits and misses.
- Return gateway-specific response headers.

### 2. Gateway API key auth

The gateway accepts either:

- `X-Gateway-API-Key: ...`
- `Authorization: Bearer ...`

For logging and budget isolation, raw keys are hashed before storage. This is a good local-demo pattern because request logs can group traffic per gateway key without storing plaintext keys.

### 3. Token and dollar budget limiter

The budget limiter enforces:

- Tokens per minute per key.
- Tokens per day per key.
- Dollars per day per key.

The current implementation uses in-memory state, which is perfect for a local demo. A production deployment should move this to Redis so multiple gateway replicas share the same counters.

### 4. Canonical prompt builder

Requests are normalized into a canonical prompt representation before cache lookup. This matters because the cache should compare the semantic meaning of the full conversation, not just the last user message.

### 5. Semantic cache

The semantic cache stores:

- canonical prompt text
- embedding vector
- provider response JSON
- provider name
- model name
- hit count

Lookup flow:

1. Embed the incoming canonical prompt.
2. Load recent cache entries.
3. Compare vectors using cosine similarity.
4. Return the best match above the configured threshold.
5. Increment hit count for the matched cache row.

The current local cache scans recent candidates from SQLite. That is a clean demo implementation. Production should use a vector index such as pgvector, Redis Vector Similarity Search, Qdrant, Milvus, or FAISS.

### 6. Provider router

The provider router iterates through the configured provider order. Retryable failures such as 429, 503, timeout, and network errors allow the gateway to try the next provider. Non-retryable failures stop the chain.

Supported provider categories:

- mock providers for free local demos
- OpenAI-compatible providers for OpenAI and Groq
- Anthropic provider with request/response transformation

### 7. SQLite telemetry and cache store

SQLite is used for two local tables:

- `semantic_cache`: cached prompt embeddings and provider responses
- `request_logs`: request status, provider, latency, token usage, cache flag, cost, and errors

This keeps the demo self-contained. No external database is needed.

### 8. Next.js dashboard

The dashboard polls backend stats and recent traffic. It visualizes:

- total requests
- cache hit-rate
- p50/p95/average latency
- total estimated cost
- per-provider traffic
- recent request log
- an interactive prompt box for testing cache behavior

## Request lifecycle

```mermaid
sequenceDiagram
    participant Client
    participant Gateway
    participant Limiter
    participant Cache
    participant Router
    participant Provider
    participant Store
    participant Dashboard

    Client->>Gateway: POST /v1/chat/completions
    Gateway->>Gateway: Validate key and hash identity
    Gateway->>Limiter: Reserve estimated prompt tokens
    Limiter-->>Gateway: Allowed
    Gateway->>Cache: Lookup canonical prompt

    alt Semantic cache hit
        Cache-->>Gateway: Cached completion + score
        Gateway->>Store: Log cache HIT
        Gateway-->>Client: Completion + cache headers
    else Cache miss
        Gateway->>Router: Iterate provider order
        Router->>Provider: Send provider request
        alt Retryable provider failure
            Provider-->>Router: 429/503/timeout
            Router->>Provider: Retry next provider
        else Provider success
            Provider-->>Router: Completion + usage
        end
        Router-->>Gateway: ProviderResult
        Gateway->>Cache: Store response for future reuse
        Gateway->>Store: Log cache MISS
        Store-->>Dashboard: Metrics available
        Gateway-->>Client: Completion + provider/cost headers
    end
```

## Design tradeoffs

| Decision | Why it is good for a portfolio demo | Production upgrade |
|---|---|---|
| SQLite cache/log store | Zero external infra; easy for reviewers to run | Postgres, Redis, or OLAP store |
| Recent-candidate vector scan | Simple and inspectable | ANN vector index |
| In-memory budget limiter | Small and easy to understand | Redis distributed counters |
| Mock providers | Free demos without API keys | Real provider staging/prod configs |
| JSON dashboard stats | Fast local observability | Prometheus + Grafana + tracing |
| Non-streaming responses | Smaller first implementation | SSE streaming passthrough |

## Failure handling model

The gateway treats provider failures as normal distributed-systems events.

Retryable:

- 408 Request Timeout
- 409 Conflict
- 429 Rate Limited
- 500 Internal Error
- 502 Bad Gateway
- 503 Service Unavailable
- 504 Gateway Timeout
- network errors
- client timeout exceptions

Non-retryable:

- malformed request
- invalid gateway key
- provider-specific non-retryable errors

## Why this architecture is credible

A serious LLM platform team cares about more than model calls. This architecture demonstrates:

- API compatibility
- provider abstraction
- fallback routing
- quota enforcement
- cache economics
- telemetry-driven debugging
- local reproducibility
- clear production upgrade path
