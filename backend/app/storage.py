from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from statistics import median
from typing import Any


class GatewayStore:
    def __init__(self, sqlite_path: str):
        self.sqlite_path = sqlite_path
        Path(sqlite_path).parent.mkdir(parents=True, exist_ok=True)
        self._init()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.sqlite_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS semantic_cache (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at REAL NOT NULL,
                    prompt TEXT NOT NULL,
                    vector_json TEXT NOT NULL,
                    response_json TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    hit_count INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS request_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at REAL NOT NULL,
                    api_key_hash TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    status TEXT NOT NULL,
                    cache_hit INTEGER NOT NULL,
                    latency_ms REAL NOT NULL,
                    prompt_tokens INTEGER NOT NULL,
                    completion_tokens INTEGER NOT NULL,
                    total_tokens INTEGER NOT NULL,
                    cost_usd REAL NOT NULL,
                    error TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_semantic_cache_created_at ON semantic_cache(created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_request_logs_created_at ON request_logs(created_at DESC);
                """
            )

    def add_cache_entry(self, prompt: str, vector: list[float], response: dict[str, Any], provider: str, model: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO semantic_cache(created_at, prompt, vector_json, response_json, provider, model)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (time.time(), prompt, json.dumps(vector), json.dumps(response), provider, model),
            )

    def recent_cache_entries(self, limit: int) -> list[sqlite3.Row]:
        with self._connect() as conn:
            return list(
                conn.execute(
                    "SELECT * FROM semantic_cache ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                )
            )

    def mark_cache_hit(self, cache_id: int) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE semantic_cache SET hit_count = hit_count + 1 WHERE id = ?", (cache_id,))

    def log_request(
        self,
        *,
        api_key_hash: str,
        provider: str,
        model: str,
        status: str,
        cache_hit: bool,
        latency_ms: float,
        prompt_tokens: int,
        completion_tokens: int,
        total_tokens: int,
        cost_usd: float,
        error: str | None = None,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO request_logs(
                    created_at, api_key_hash, provider, model, status, cache_hit, latency_ms,
                    prompt_tokens, completion_tokens, total_tokens, cost_usd, error
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    time.time(), api_key_hash, provider, model, status, int(cache_hit), latency_ms,
                    prompt_tokens, completion_tokens, total_tokens, cost_usd, error,
                ),
            )

    def stats(self) -> dict[str, Any]:
        with self._connect() as conn:
            rows = list(conn.execute("SELECT * FROM request_logs ORDER BY created_at DESC LIMIT 5000"))
        if not rows:
            return {
                "total_requests": 0,
                "cache_hit_rate": 0.0,
                "p50_latency_ms": 0.0,
                "p95_latency_ms": 0.0,
                "avg_latency_ms": 0.0,
                "total_cost_usd": 0.0,
                "provider_breakdown": {},
            }
        latencies = sorted(float(r["latency_ms"]) for r in rows)
        p95_index = min(len(latencies) - 1, int(len(latencies) * 0.95))
        provider_breakdown: dict[str, int] = {}
        for r in rows:
            provider_breakdown[r["provider"]] = provider_breakdown.get(r["provider"], 0) + 1
        return {
            "total_requests": len(rows),
            "cache_hit_rate": sum(int(r["cache_hit"]) for r in rows) / len(rows),
            "p50_latency_ms": float(median(latencies)),
            "p95_latency_ms": float(latencies[p95_index]),
            "avg_latency_ms": sum(latencies) / len(latencies),
            "total_cost_usd": sum(float(r["cost_usd"]) for r in rows),
            "provider_breakdown": provider_breakdown,
        }

    def recent_requests(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = list(conn.execute("SELECT * FROM request_logs ORDER BY created_at DESC LIMIT ?", (limit,)))
        return [dict(row) for row in rows]
