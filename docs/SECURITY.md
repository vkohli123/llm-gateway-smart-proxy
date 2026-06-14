# Security Notes

## Threat model

This gateway sits between client applications and external LLM providers. It handles prompts, responses, provider API keys, gateway keys, usage metadata, and cost controls. The most important risks are:

- provider key leakage
- unauthorized gateway usage
- prompt/response leakage through logs
- budget bypass
- cache poisoning or unsafe cache reuse
- denial of service through high-volume requests

## Current local-demo security posture

### Gateway API key support

The gateway accepts API keys through:

- `X-Gateway-API-Key`
- `Authorization: Bearer`

When configured, requests must match a key in `GATEWAY_API_KEYS`.

### Hashed key storage

The gateway hashes the raw gateway key before logging request metadata. This avoids storing raw gateway keys in SQLite request logs.

### Budget enforcement

The gateway enforces per-key:

- token-per-minute limits
- daily token budgets
- daily dollar budgets

This protects against runaway provider spend during demos.

## Security gaps to close before production

### 1. Secret management

Do not store provider API keys in plaintext `.env` files in production.

Use:

- AWS Secrets Manager
- GCP Secret Manager
- Azure Key Vault
- Kubernetes Secrets with external secret operator
- Vault

### 2. Distributed rate limiting

The current in-memory limiter works for one process. Production should use Redis so multiple gateway replicas share the same budget state.

### 3. Request and response redaction

Before storing telemetry, redact:

- emails
- phone numbers
- API keys
- access tokens
- customer identifiers
- payment data
- health data
- other sensitive PII

### 4. Cache safety

Semantic caching can be unsafe for prompts requiring strict freshness, user-specific authorization, or exact context.

Recommended controls:

- cache only low-temperature requests
- include model and tenant/key scope in cache key
- allow per-request cache bypass
- avoid caching prompts with sensitive data
- add TTL and invalidation policy
- store similarity score and matched prompt for audit/debugging

### 5. Tenant isolation

Production cache entries should be scoped by:

- organization ID
- team ID
- gateway key ID
- model/provider
- safety policy

Do not share cached responses across tenants unless explicitly intended.

### 6. Provider response handling

Provider responses can contain sensitive data. Logs should store metadata by default, not full responses. If full response storage is required, encrypt it and apply retention limits.

### 7. Admin API

If budget administration is added, protect it with:

- role-based access control
- audit logs
- CSRF protection for browser admin UI
- strong authentication
- rate limits

## Recommended security headers and controls

- HTTPS only
- CORS restricted to trusted origins
- request size limits
- timeout limits
- structured audit logs
- dependency scanning
- secret scanning
- Docker image scanning
- SAST checks in CI

## Interview-ready explanation

> “The current version is intentionally local-demo friendly. It avoids raw gateway-key logging, supports budget enforcement, and keeps provider keys in environment variables. For production, I would add Redis-backed distributed limits, secret-manager integration, PII redaction, tenant-scoped cache keys, TTL-based cache invalidation, and Prometheus/audit logging.”
