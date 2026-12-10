from __future__ import annotations

import os

from app.config import load_environment


def test_load_environment_populates_os_environ_without_overriding(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "AEGIS_DOTENV_NEW=from_dotenv\nAEGIS_DOTENV_EXISTING=from_dotenv\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("AEGIS_DOTENV_NEW", raising=False)
    monkeypatch.setenv("AEGIS_DOTENV_EXISTING", "from_platform")

    loaded = load_environment([env_file])

    assert loaded == [env_file]
    assert os.getenv("AEGIS_DOTENV_NEW") == "from_dotenv"
    assert os.getenv("AEGIS_DOTENV_EXISTING") == "from_platform"


def test_load_environment_prefers_backend_env_over_root_env(tmp_path, monkeypatch):
    backend_env = tmp_path / "backend.env"
    root_env = tmp_path / "root.env"
    backend_env.write_text("AEGIS_DOTENV_PRECEDENCE=backend\n", encoding="utf-8")
    root_env.write_text(
        "AEGIS_DOTENV_PRECEDENCE=root\nAEGIS_DOTENV_FALLBACK=root_only\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("AEGIS_DOTENV_PRECEDENCE", raising=False)
    monkeypatch.delenv("AEGIS_DOTENV_FALLBACK", raising=False)

    loaded = load_environment([backend_env, root_env])

    assert loaded == [backend_env, root_env]
    assert os.getenv("AEGIS_DOTENV_PRECEDENCE") == "backend"
    assert os.getenv("AEGIS_DOTENV_FALLBACK") == "root_only"
