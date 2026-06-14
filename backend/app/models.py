from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant", "tool"] | str
    content: str | list[Any] | None = None


class ChatCompletionRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    model: str | None = None
    messages: list[ChatMessage]
    temperature: float | None = 0.0
    max_tokens: int | None = Field(default=512, ge=1)
    stream: bool | None = False
    user: str | None = None


class Usage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class ProviderResult(BaseModel):
    provider: str
    model: str
    response: dict[str, Any]
    usage: Usage
    cost_usd: float


class GatewayStats(BaseModel):
    total_requests: int
    cache_hit_rate: float
    p50_latency_ms: float
    p95_latency_ms: float
    avg_latency_ms: float
    total_cost_usd: float
    provider_breakdown: dict[str, int]
