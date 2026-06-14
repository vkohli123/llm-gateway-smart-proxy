from __future__ import annotations

import time
from collections import defaultdict, deque
from dataclasses import dataclass
from fastapi import HTTPException


@dataclass
class BudgetState:
    minute_events: deque[tuple[float, int]]
    day_started_at: float
    tokens_today: int = 0
    dollars_today: float = 0.0


class TokenBudgetLimiter:
    """In-memory token-aware limiter. Swap with Redis for multi-instance production."""

    def __init__(self, tokens_per_minute: int, tokens_per_day: int, dollars_per_day: float):
        self.tokens_per_minute = tokens_per_minute
        self.tokens_per_day = tokens_per_day
        self.dollars_per_day = dollars_per_day
        self.states: dict[str, BudgetState] = defaultdict(lambda: BudgetState(deque(), time.time()))

    def reserve(self, api_key_hash: str, estimated_tokens: int) -> None:
        now = time.time()
        state = self.states[api_key_hash]

        if now - state.day_started_at > 24 * 60 * 60:
            state.day_started_at = now
            state.tokens_today = 0
            state.dollars_today = 0.0
            state.minute_events.clear()

        while state.minute_events and now - state.minute_events[0][0] > 60:
            state.minute_events.popleft()

        tokens_last_minute = sum(tokens for _, tokens in state.minute_events)
        if tokens_last_minute + estimated_tokens > self.tokens_per_minute:
            raise HTTPException(status_code=429, detail="Token rate limit exceeded for this gateway key")
        if state.tokens_today + estimated_tokens > self.tokens_per_day:
            raise HTTPException(status_code=429, detail="Daily token budget exceeded for this gateway key")

        state.minute_events.append((now, estimated_tokens))
        state.tokens_today += estimated_tokens

    def record_cost(self, api_key_hash: str, cost_usd: float) -> None:
        state = self.states[api_key_hash]
        state.dollars_today += cost_usd
        if state.dollars_today > self.dollars_per_day:
            # This blocks the next request via the explicit check below.
            pass

    def assert_cost_budget(self, api_key_hash: str) -> None:
        state = self.states[api_key_hash]
        if state.dollars_today > self.dollars_per_day:
            raise HTTPException(status_code=429, detail="Budget exceeded")
