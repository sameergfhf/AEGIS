from __future__ import annotations

from app.config import Settings


def test_cors_origins_normalizes_and_includes_frontend_url():
    settings = Settings(
        _env_file=None,
        allowed_origins="http://localhost:3000/, https://custom.example.com/",
        frontend_url="https://aegis-app.vercel.app/auth/callback",
    )
    assert settings.cors_origins == [
        "http://localhost:3000",
        "https://custom.example.com",
        "https://aegis-app.vercel.app",
    ]


def test_cors_origins_deduplicates_frontend_url():
    settings = Settings(
        _env_file=None,
        allowed_origins="https://aegis-app.vercel.app",
        frontend_url="https://aegis-app.vercel.app/",
    )
    assert settings.cors_origins == ["https://aegis-app.vercel.app"]
