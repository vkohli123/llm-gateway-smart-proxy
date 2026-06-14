from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_mock_chat_completion_and_cache():
    payload = {
        "model": "mock-free-local",
        "messages": [{"role": "user", "content": "Explain semantic caching in one sentence."}],
        "temperature": 0,
        "max_tokens": 64,
    }
    first = client.post("/v1/chat/completions", json=payload, headers={"X-Gateway-API-Key": "dev-key"})
    assert first.status_code == 200
    assert first.headers["X-LLM-Gateway-Cache"] in {"MISS", "HIT"}

    second = client.post("/v1/chat/completions", json=payload, headers={"X-Gateway-API-Key": "dev-key"})
    assert second.status_code == 200
    assert second.headers["X-LLM-Gateway-Cache"] == "HIT"
