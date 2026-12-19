"""Embedding calls must be bounded, ordered, validated, and retry only transient errors."""

import requests
import pytest

from app.services.mas.embedding_provider import EmbeddingError, ZhipuEmbeddingProvider


class Response:
    def __init__(self, status, data=None):
        self.status_code = status
        self.data = data

    def json(self):
        return self.data


class Session:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.calls = []

    def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        result = next(self.responses)
        if isinstance(result, Exception):
            raise result
        return result


def test_embeddings_are_ordered_and_key_not_in_payload():
    vectors = [[float(i)] * 1024 for i in (1, 2)]
    session = Session([Response(200, {"data": [
        {"index": 1, "embedding": vectors[1]}, {"index": 0, "embedding": vectors[0]},
    ]})])
    provider = ZhipuEmbeddingProvider(api_key="secret", session=session)
    assert provider.embed_batch(["one", "two"]) == vectors
    url, kwargs = session.calls[0]
    assert url.startswith("https://")
    assert kwargs["json"] == {"model": "embedding-3", "input": ["one", "two"], "dimensions": 1024}
    assert "secret" not in repr(kwargs["json"])
    assert kwargs["timeout"] == (5, 30)


def test_transient_error_retries_and_invalid_response_fails(monkeypatch):
    monkeypatch.setattr("app.services.mas.embedding_provider.time.sleep", lambda _seconds: None)
    session = Session([requests.Timeout(), Response(429), Response(200, {"data": [{
        "index": 0, "embedding": [0.1] * 1024,
    }]})])
    assert len(ZhipuEmbeddingProvider(api_key="secret", session=session).embed_batch(["question"])) == 1
    assert len(session.calls) == 3
    bad = Session([Response(200, {"data": [{"index": 0, "embedding": [float("nan")] * 1024}]})])
    with pytest.raises(EmbeddingError):
        ZhipuEmbeddingProvider(api_key="secret", session=bad).embed_batch(["question"])


def test_rejected_request_is_not_retried_and_input_is_bounded():
    session = Session([Response(401)])
    provider = ZhipuEmbeddingProvider(api_key="secret", session=session)
    with pytest.raises(EmbeddingError):
        provider.embed_batch(["question"])
    assert len(session.calls) == 1
    with pytest.raises(ValueError):
        provider.embed_batch(["x"] * 33)
    with pytest.raises(ValueError):
        provider.embed_batch([""])
