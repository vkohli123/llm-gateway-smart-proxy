# Benchmark Methodology

## Purpose

The benchmark is designed to show the value of caching in an LLM gateway:

1. **No cache:** unique prompts should miss cache and pay provider latency/cost.
2. **Exact cache:** repeated deterministic prompts should hit after the first request.
3. **Semantic cache:** similar prompts should reuse a cached response when vector similarity crosses the configured threshold.

This is the right benchmark story for interviews because it links engineering work to business outcomes: lower latency, fewer provider calls, and lower token spend.

## How to run

Start the backend:

```bash
cd backend
source .venv/bin/activate
uvicorn app.main:app --reload --port 8000
```

Run benchmark from the repo root:

```bash
python scripts/benchmark.py
```

## What the script does

The benchmark sends requests to:

```text
http://localhost:8000/v1/chat/completions
```

with:

```text
X-Gateway-API-Key: dev-key
```

It measures:

- cache hit/miss through `X-LLM-Gateway-Cache`
- provider through `X-LLM-Gateway-Provider`
- latency in milliseconds
- estimated cost through `X-LLM-Gateway-Cost-USD`

## Scenarios

### 1. No cache

Uses unique prompts and a higher temperature. Expected result: cache miss.

Purpose:

- Shows baseline provider path.
- Demonstrates that the cache is not blindly reused for non-deterministic/high-temperature traffic.

### 2. Exact cache

Sends the same deterministic prompt twice.

Expected result:

- first request: `MISS`
- second request: `HIT`

Purpose:

- Shows basic cache correctness.
- Demonstrates immediate latency/cost improvement on repeated traffic.

### 3. Semantic cache

Sends semantically similar prompts, for example:

```text
Explain Redis caching
What is Redis cache?
```

Expected result:

- first request: `MISS`
- second request: `HIT` if cosine similarity exceeds `SEMANTIC_CACHE_THRESHOLD`

Purpose:

- Shows value beyond exact string matching.
- Demonstrates practical LLM workload optimization.

## Example reference table

| Scenario | Requests | Hit Rate | p95 Latency | Cost Saved |
|---|---:|---:|---:|---:|
| No cache | 1000 | 0% | 800ms | 0% |
| Exact cache | 1000 | 50% | 120ms | 50% |
| Semantic cache | 1000 | 68% | 80ms | 64% |

## How to present results honestly

Use this phrasing:

> “The repository includes a local benchmark that demonstrates cache behavior across no-cache, exact-cache, and semantic-cache scenarios. The reference table documents the expected high-throughput behavior; actual local numbers depend on machine, model download state, provider configuration, and cache threshold.”

Avoid saying:

- “I reduced real production costs by 64%” unless measured on a real production workload.
- “This benchmark proves universal 80ms p95” because provider latency, hardware, and prompt distribution vary.
- “Semantic cache is always safe” because some use cases require freshness and exactness.

## Suggested stronger benchmark upgrades

To make the project even more research-grade:

### 1. Add dataset-driven benchmark

Create a fixture file:

```text
benchmarks/prompts_semantic_pairs.jsonl
```

with prompt pairs labeled as:

- exact duplicate
- paraphrase
- unrelated
- unsafe to cache

Measure:

- precision of cache hits
- recall of paraphrase hits
- false-positive rate
- latency saved
- cost saved

### 2. Add concurrency benchmark

Use `hey`, `wrk`, `k6`, or `locust` to measure:

- p50/p95/p99 latency
- requests per second
- cache hit-rate under concurrency
- provider failure recovery time
- dashboard stats correctness

### 3. Add provider-failover benchmark

Measure:

- latency with first provider healthy
- latency with first provider returning 503
- latency with first provider rate-limited
- number of successful fallback responses
- error rate after all providers fail

### 4. Add threshold sweep

Run semantic cache with thresholds:

```text
0.80, 0.85, 0.88, 0.90, 0.92, 0.95
```

Track:

- hit-rate
- false-positive rate
- average similarity score
- estimated cost saved

This turns the project from a demo into a serious systems experiment.

## Interview-ready benchmark explanation

> “I benchmarked three paths: provider-only, exact cache, and semantic cache. The interesting part is not just the latency improvement; it is the correctness/cost tradeoff. I only cache low-temperature requests, canonicalize the prompt, compute embeddings, compare recent cache entries using cosine similarity, and only serve a hit above a configurable threshold. That lets the gateway reduce repeated provider calls while keeping the cache policy explicit and tunable.”
