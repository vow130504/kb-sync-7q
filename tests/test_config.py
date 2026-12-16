from kbsync.config import env_float, env_int


def test_empty_env_value_uses_default(monkeypatch):
    monkeypatch.setenv("ARTICLE_LIMIT", "")
    assert env_int("ARTICLE_LIMIT", 0) == 0
    monkeypatch.setenv("UPLOAD_DELAY_S", "   ")
    assert env_float("UPLOAD_DELAY_S", 1.0) == 1.0


def test_env_value_is_parsed(monkeypatch):
    monkeypatch.setenv("ARTICLE_LIMIT", "40")
    assert env_int("ARTICLE_LIMIT", 0) == 40
    monkeypatch.delenv("UPLOAD_DELAY_S", raising=False)
    assert env_float("UPLOAD_DELAY_S", 1.0) == 1.0
