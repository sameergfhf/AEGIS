from __future__ import annotations

import os

from app.config import Settings, load_environment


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


def test_load_environment_fills_blank_env_vars_for_render_secret_file(tmp_path, monkeypatch):
    render_secret_env = tmp_path / ".env"
    render_secret_env.write_text(
        "VIRUSTOTAL_API_KEY=vt-secret-key\nGOOGLE_SAFE_BROWSING_API_KEY=gsb-secret-key\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("VIRUSTOTAL_API_KEY", "")
    monkeypatch.setenv("GOOGLE_SAFE_BROWSING_API_KEY", "   ")

    loaded = load_environment([render_secret_env])

    assert loaded == [render_secret_env]
    settings = Settings(_env_file=None)
    assert settings.virustotal_enabled is True
    assert settings.safe_browsing_enabled is True
    assert settings.virustotal_api_key == "vt-secret-key"
    assert settings.google_safe_browsing_api_key == "gsb-secret-key"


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
