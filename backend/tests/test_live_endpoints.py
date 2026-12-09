import asyncio
import os

import httpx
import pytest

BASE_URL = os.getenv("AEGIS_LIVE_API_BASE_URL", "http://localhost:8000/api")

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        os.getenv("AEGIS_RUN_LIVE_TESTS") != "1",
        reason="Live endpoint tests require a running server (set AEGIS_RUN_LIVE_TESTS=1).",
    ),
]

@pytest.mark.asyncio
async def test_live_health():
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(f"{BASE_URL}/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert data["database"] == "ok"

@pytest.mark.asyncio
async def test_live_scan_lifecycle():
    async with httpx.AsyncClient(timeout=30.0) as client:
        # Create scan
        resp = await client.post(f"{BASE_URL}/scans", json={"url": "https://httpbin.org/get"})
        assert resp.status_code == 202
        scan = resp.json()
        scan_id = scan["id"]
        assert scan["status"] == "pending"

        # Poll until completed or failed
        final_scan = None
        for _ in range(25):
            await asyncio.sleep(1.0)
            status_resp = await client.get(f"{BASE_URL}/scans/{scan_id}")
            assert status_resp.status_code == 200
            final_scan = status_resp.json()
            if final_scan["status"] in ("completed", "failed"):
                break

        assert final_scan is not None
        print("Final scan state:", final_scan["status"], final_scan.get("error_message"))

        if final_scan["status"] == "completed":
            # Findings
            findings_resp = await client.get(f"{BASE_URL}/scans/{scan_id}/findings")
            assert findings_resp.status_code == 200
            findings = findings_resp.json()
            assert isinstance(findings, list)

            # Visualizations
            viz_resp = await client.get(f"{BASE_URL}/scans/{scan_id}/visualizations")
            assert viz_resp.status_code == 200
            viz = viz_resp.json()
            assert "latency" in viz
            assert "flow" in viz
            assert "findings_by_severity" in viz

            # PDF Report
            report_resp = await client.get(f"{BASE_URL}/scans/{scan_id}/report")
            assert report_resp.status_code == 200
            assert report_resp.headers["content-type"] == "application/pdf"
            assert len(report_resp.content) > 1000

            # Category detection
            cat_resp = await client.get(f"{BASE_URL}/scans/{scan_id}/category")
            assert cat_resp.status_code == 200
            cat_data = cat_resp.json()
            assert "category" in cat_data
            assert "confidence" in cat_data
            assert "reason" in cat_data
            assert "detection_method" in cat_data

            # Manual category correction
            corr_resp = await client.post(
                f"{BASE_URL}/scans/{scan_id}/category",
                json={"category": "General REST API"}
            )
            assert corr_resp.status_code == 200
            corr_data = corr_resp.json()
            assert corr_data["user_category"] == "General REST API"

            # Alternative API discovery (Step 2)
            alts_resp = await client.get(f"{BASE_URL}/scans/{scan_id}/alternatives")
            assert alts_resp.status_code == 200
            alts_data = alts_resp.json()
            assert "alternatives" in alts_data
            assert "total_found" in alts_data
            assert "category" in alts_data
            assert alts_data["category"] == "General REST API"
            assert alts_data["total_found"] > 0
            first_alt = alts_data["alternatives"][0]
            assert "provider_name" in first_alt
            assert "documentation_url" in first_alt
            assert "relevance_score" in first_alt
            assert "relevance_reason" in first_alt
            assert first_alt["verification_status"] == "verified"

            # Trigger discovery endpoint
            disc_resp = await client.post(f"{BASE_URL}/scans/{scan_id}/alternatives/discover")
            assert disc_resp.status_code == 200
            disc_data = disc_resp.json()
            assert disc_data["total_found"] > 0

@pytest.mark.asyncio
async def test_live_categories_list():
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(f"{BASE_URL}/categories")
        assert resp.status_code == 200
        data = resp.json()
        assert "categories" in data
        assert "AI / LLM API" in data["categories"]
        assert "Payment API" in data["categories"]
        assert "Unknown / Unclassified" in data["categories"]

@pytest.mark.asyncio
async def test_live_history_and_compare():
    async with httpx.AsyncClient(timeout=15.0) as client:
        # History
        hist_resp = await client.get(f"{BASE_URL}/scans/history")
        assert hist_resp.status_code == 200
        hist = hist_resp.json()
        assert "scans" in hist
        assert "total" in hist

        if len(hist["scans"]) >= 2:
            id_a = hist["scans"][0]["id"]
            id_b = hist["scans"][1]["id"]
            comp_resp = await client.post(
                f"{BASE_URL}/scans/{id_a}/compare",
                json={"scan_id_a": id_a, "scan_id_b": id_b}
            )
            assert comp_resp.status_code == 200
            comp = comp_resp.json()
            assert "scan_a" in comp
            assert "scan_b" in comp

@pytest.mark.asyncio
async def test_live_spec_analyzer():
    async with httpx.AsyncClient(timeout=15.0) as client:
        sample_spec = """
openapi: 3.0.0
info:
  title: Sample Test API
  version: 1.0.0
servers:
  - url: https://api.example.com
paths:
  /users:
    get:
      summary: List users
      responses:
        '200':
          description: Successful response
"""
        files = {"file": ("openapi.yaml", sample_spec.encode("utf-8"), "application/x-yaml")}
        resp = await client.post(f"{BASE_URL}/specifications/analyze", files=files)
        assert resp.status_code == 200
        data = resp.json()
        assert data["title"] == "Sample Test API"
        assert data["total_endpoints"] >= 1
