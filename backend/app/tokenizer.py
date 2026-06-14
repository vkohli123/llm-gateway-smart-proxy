from .models import ChatCompletionRequest


def estimate_tokens_from_text(text: str) -> int:
    # Cheap approximation that is good enough for gateway budgets.
    # Replace with tiktoken / provider token-count APIs for production-grade accounting.
    return max(1, len(text) // 4)


def message_content_to_text(content) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        pieces: list[str] = []
        for item in content:
            if isinstance(item, dict):
                if item.get("type") == "text" and isinstance(item.get("text"), str):
                    pieces.append(item["text"])
                else:
                    pieces.append(str(item))
            else:
                pieces.append(str(item))
        return "\n".join(pieces)
    return str(content)


def canonical_prompt(req: ChatCompletionRequest) -> str:
    parts: list[str] = []
    for m in req.messages:
        parts.append(f"{m.role}: {message_content_to_text(m.content).strip()}")
    return "\n".join(parts).strip()


def estimate_request_tokens(req: ChatCompletionRequest) -> int:
    prompt_tokens = estimate_tokens_from_text(canonical_prompt(req))
    return prompt_tokens + int(req.max_tokens or 0)
