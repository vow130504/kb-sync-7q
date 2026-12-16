import os
from types import SimpleNamespace as NS

os.environ.setdefault("GEMINI_API_KEY", "test")
import pytest  # noqa: E402
from google.genai import errors  # noqa: E402

import web.app as web_app  # noqa: E402
from web.app import BotUnavailable, answer, model_candidates, sources_from  # noqa: E402


def chunk(url):
    return NS(retrieved_context=NS(custom_metadata=[NS(key="url", string_value=url)]))


def test_sources_deduped_and_capped_at_3():
    resp = NS(candidates=[NS(grounding_metadata=NS(grounding_chunks=[chunk(u) for u in "aabcde"]))])
    assert sources_from(resp) == ["a", "b", "c"]


def test_sources_missing_metadata_is_safe():
    assert sources_from(NS(candidates=[NS(grounding_metadata=None)])) == []


class FakeModels:
    """generate_content stand-in: each model either raises an HTTP code or answers."""

    def __init__(self, behaviour):
        self.behaviour, self.calls = behaviour, []

    def generate_content(self, model, contents, config):
        self.calls.append(model)
        code = self.behaviour[model]
        if code != 200:
            raise errors.APIError(code, {"error": {"code": code, "message": "x", "status": "X"}})
        return NS(text="Use the YouTube app.", candidates=[NS(grounding_metadata=NS(grounding_chunks=[chunk("u1")]))])


@pytest.fixture
def fake(monkeypatch):
    monkeypatch.setenv("FILE_SEARCH_STORE", "fileSearchStores/s1")
    monkeypatch.setenv("GEMINI_MODEL", "busy-model, backup-model")

    monkeypatch.setattr(web_app, "_busy_until", {})

    def install(behaviour):
        models = FakeModels(behaviour)
        monkeypatch.setattr(web_app, "client", NS(models=models))
        return models

    return install


def test_model_candidates_parsing(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", " a , b ,, c ")
    assert model_candidates() == ["a", "b", "c"]
    monkeypatch.setenv("GEMINI_MODEL", "")
    assert len(model_candidates()) >= 2  # falls back to the default list


def test_falls_back_when_first_model_is_busy(fake):
    models = fake({"busy-model": 503, "backup-model": 200})
    out = answer("How do I add a YouTube video?")
    assert models.calls == ["busy-model", "backup-model"]
    assert out["model"] == "backup-model"
    assert "Article URL: u1" in out["answer"]  # citation appended from grounding metadata


def test_all_models_busy_raises_bot_unavailable(fake):
    fake({"busy-model": 503, "backup-model": 429})
    with pytest.raises(BotUnavailable):
        answer("hi")


def test_non_retryable_error_is_not_hidden(fake):
    models = fake({"busy-model": 403, "backup-model": 200})
    with pytest.raises(errors.APIError):
        answer("hi")
    assert models.calls == ["busy-model"]  # a 403 (bad key / no access) must surface, not be skipped


def test_chat_endpoint_returns_friendly_503(fake):
    from fastapi.testclient import TestClient

    fake({"busy-model": 503, "backup-model": 503})
    r = TestClient(web_app.app).post("/api/chat", json={"question": "hi"})
    assert r.status_code == 503
    assert "busy" in r.json()["error"]


def test_busy_model_is_skipped_on_the_next_question(fake):
    models = fake({"busy-model": 503, "backup-model": 200})
    answer("first")
    answer("second")
    # 1st question: busy -> backup. 2nd question goes straight to backup (circuit breaker).
    assert models.calls == ["busy-model", "backup-model", "backup-model"]


def test_cooled_down_model_is_tried_again(fake):
    models = fake({"busy-model": 503, "backup-model": 200})
    answer("first")
    web_app._busy_until["busy-model"] = 0  # cooldown expired
    models.behaviour["busy-model"] = 200
    answer("second")
    assert models.calls[-1] == "busy-model"
