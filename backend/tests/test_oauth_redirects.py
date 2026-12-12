from __future__ import annotations

from urllib.parse import parse_qs, urlparse

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import auth_routes
from app.config import Settings


def _make_app() -> FastAPI:
    app = FastAPI()
    app.include_router(auth_routes.router, prefix="/api")
    return app


def test_oauth_uses_explicit_google_and_github_redirect_uri_env_vars(monkeypatch):
    cfg = Settings(
        _env_file=None,
        google_client_id="g-client",
        github_client_id="gh-client",
        google_redirect_uri="https://aegis-backend-mc7j.onrender.com/api/auth/oauth/google/callback",
        github_redirect_uri="https://aegis-backend-mc7j.onrender.com/api/auth/oauth/github/callback",
        backend_url="http://localhost:8000",
        frontend_url="https://fullstack-xi-ashy.vercel.app",
    )
    monkeypatch.setattr(auth_routes, "get_settings", lambda: cfg)

    with TestClient(_make_app()) as client:
        g_resp = client.get("/api/auth/oauth/google", follow_redirects=False)
        gh_resp = client.get("/api/auth/oauth/github", follow_redirects=False)

    assert g_resp.status_code == 307
    g_qs = parse_qs(urlparse(g_resp.headers["location"]).query)
    assert g_qs["redirect_uri"] == [
        "https://aegis-backend-mc7j.onrender.com/api/auth/oauth/google/callback"
    ]

    assert gh_resp.status_code == 307
    gh_qs = parse_qs(urlparse(gh_resp.headers["location"]).query)
    assert gh_qs["redirect_uri"] == [
        "https://aegis-backend-mc7j.onrender.com/api/auth/oauth/github/callback"
    ]


def test_oauth_falls_back_to_proxy_host_when_backend_url_is_localhost(monkeypatch):
    cfg = Settings(
        _env_file=None,
        google_client_id="g-client",
        backend_url="http://localhost:8000",
        frontend_url="http://localhost:3000",
        allowed_origins="https://fullstack-xi-ashy.vercel.app",
        jwt_secret_key="a" * 32,
    )
    monkeypatch.setattr(auth_routes, "get_settings", lambda: cfg)

    with TestClient(_make_app()) as client:
        resp = client.get(
            "/api/auth/oauth/google?redirect_origin=https://fullstack-xi-ashy.vercel.app",
            headers={
                "host": "aegis-backend-mc7j.onrender.com",
                "x-forwarded-proto": "https",
            },
            follow_redirects=False,
        )

    assert resp.status_code == 307
    qs = parse_qs(urlparse(resp.headers["location"]).query)
    assert qs["redirect_uri"] == [
        "https://aegis-backend-mc7j.onrender.com/api/auth/oauth/google/callback"
    ]
    decoded_fe = auth_routes._decode_oauth_state(qs["state"][0], cfg)
    assert decoded_fe == "https://fullstack-xi-ashy.vercel.app"


def test_oauth_rejects_unallowlisted_redirect_origin_and_handles_cancel(monkeypatch):
    cfg = Settings(
        _env_file=None,
        google_client_id="g-client",
        backend_url="https://aegis-backend-mc7j.onrender.com",
        frontend_url="https://fullstack-xi-ashy.vercel.app",
        allowed_origins="https://fullstack-xi-ashy.vercel.app",
        jwt_secret_key="b" * 32,
    )
    monkeypatch.setattr(auth_routes, "get_settings", lambda: cfg)

    with TestClient(_make_app()) as client:
        start_resp = client.get(
            "/api/auth/oauth/google?redirect_origin=https://evil.example.com",
            follow_redirects=False,
        )
        qs = parse_qs(urlparse(start_resp.headers["location"]).query)
        assert auth_routes._decode_oauth_state(qs["state"][0], cfg) == "https://fullstack-xi-ashy.vercel.app"

        err_resp = client.get(
            "/api/auth/oauth/google/callback?error=access_denied",
            follow_redirects=False,
        )

    assert err_resp.status_code == 307
    assert err_resp.headers["location"] == "https://fullstack-xi-ashy.vercel.app/auth/callback?error=access_denied"
