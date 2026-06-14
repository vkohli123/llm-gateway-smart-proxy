import json
import urllib.request

payload = {
    "model": "mock-free-local",
    "messages": [
        {"role": "system", "content": "You are concise."},
        {"role": "user", "content": "What does this gateway do?"},
    ],
    "temperature": 0,
    "max_tokens": 120,
}

request = urllib.request.Request(
    "http://localhost:8000/v1/chat/completions",
    data=json.dumps(payload).encode("utf-8"),
    headers={"Content-Type": "application/json", "X-Gateway-API-Key": "dev-key"},
    method="POST",
)
with urllib.request.urlopen(request) as response:
    print("status", response.status)
    print("cache", response.headers.get("X-LLM-Gateway-Cache"))
    print(response.read().decode("utf-8"))
