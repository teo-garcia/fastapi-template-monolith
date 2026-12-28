from pathlib import Path

from pytest import MonkeyPatch

from app.config.settings import Settings


def test_redis_url_encodes_password() -> None:
    redis_password = "p@ss/word"  # noqa: S105
    settings = Settings(redis_host="redis", redis_port=6379, redis_password=redis_password, redis_db=0)

    assert settings.redis_url == "redis://:p%40ss%2Fword@redis:6379/0"


def test_local_dev_defaults_to_docs_unless_explicitly_disabled(monkeypatch: MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DOCS_ENABLED", raising=False)
    monkeypatch.delenv("DOCS_DEV_DEFAULT", raising=False)
    assert Settings().docs_enabled is False
    monkeypatch.setenv("DOCS_DEV_DEFAULT", "true")
    assert Settings().docs_enabled is True
    (tmp_path / ".env").write_text("DOCS_ENABLED=false\n")
    assert Settings().docs_enabled is False
    monkeypatch.setenv("DOCS_ENABLED", "true")
    assert Settings().docs_enabled is True
