"""Security tests for API auth, SSRF webhook protection, input validation, and headers."""

import pytest
from fastapi.testclient import TestClient

from app.radio.api import app
from app.radio.security import escape_html_text, sanitize_cell_id, validate_webhook_url


def test_webhook_ssrf_protection(monkeypatch):
    # Block non-HTTPS, localhost, private RFC1918, and AWS/GCP cloud metadata IPs
    for bad_url in [
        "http://hooks.slack.com/services/abc",
        "https://localhost/hook",
        "https://127.0.0.1/hook",
        "https://10.0.0.5/internal",
        "https://192.168.1.10/admin",
        "https://169.254.169.254/latest/meta-data/",
    ]:
        with pytest.raises(ValueError):
            validate_webhook_url(bad_url, resolve_dns=False)

    # Allow valid external HTTPS host when allowlist matches
    monkeypatch.setenv("ALLOWED_WEBHOOK_HOSTS", "hooks.slack.com")
    assert validate_webhook_url("https://hooks.slack.com/services/T/B/X", resolve_dns=False).startswith(
        "https://hooks.slack.com"
    )
    with pytest.raises(ValueError, match="ALLOWED_WEBHOOK_HOSTS"):
        validate_webhook_url("https://evil.example.com/exfil", resolve_dns=False)


def test_cell_id_sanitization_and_html_escaping():
    assert sanitize_cell_id("CELL_012-A.1") == "CELL_012-A.1"
    for bad in ["<script>alert(1)</script>", "CELL 01; DROP TABLE", "a" * 65, ""]:
        with pytest.raises(ValueError):
            sanitize_cell_id(bad)

    escaped = escape_html_text('<img src=x onerror="alert(1)">')
    assert "<img" not in escaped
    assert "&lt;img" in escaped


def test_api_key_enforcement_and_security_headers(monkeypatch):
    client = TestClient(app)

    # Security headers must always be present
    health = client.get("/health")
    assert health.status_code == 200
    assert health.headers["X-Content-Type-Options"] == "nosniff"
    assert health.headers["X-Frame-Options"] == "DENY"

    # When RADIO_API_KEY is set, protected endpoints reject missing/wrong keys with 401
    monkeypatch.setenv("RADIO_API_KEY", "super-secret-ericsson-key")
    resp_unauth = client.get("/alerts/recent")
    assert resp_unauth.status_code == 401

    resp_wrong = client.get("/alerts/recent", headers={"X-API-Key": "wrong-key"})
    assert resp_wrong.status_code == 401

    resp_ok = client.get("/alerts/recent", headers={"X-API-Key": "super-secret-ericsson-key"})
    assert resp_ok.status_code == 200

    # SSRF webhook rejected with 400 on /ingest/rop
    resp_ssrf = client.post(
        "/ingest/rop",
        headers={"X-API-Key": "super-secret-ericsson-key"},
        json={
            "source": "sec_test",
            "persist": False,
            "webhook_url": "https://169.254.169.254/latest/meta-data/",
            "rows": [
                {
                    "timestamp": "2026-03-16T18:00:00",
                    "cell_id": "CELL_001",
                    "traffic_gb": 2.5,
                    "active_users": 80.0,
                    "prb_utilization_pct": 45.0,
                    "drop_call_rate_pct": 0.6,
                    "handover_success_pct": 98.9,
                    "avg_sinr_db": 15.0,
                    "throughput_mbps": 45.0,
                }
            ],
        },
    )
    assert resp_ssrf.status_code == 400
    assert "Blocked webhook_url" in resp_ssrf.json()["detail"]

    # Malicious cell_id rejected with 422
    resp_xss = client.post(
        "/score",
        headers={"X-API-Key": "super-secret-ericsson-key"},
        json={
            "rows": [
                {
                    "timestamp": "2026-03-16T18:00:00",
                    "cell_id": "<script>alert(1)</script>",
                    "traffic_gb": 2.5,
                    "active_users": 80.0,
                    "prb_utilization_pct": 45.0,
                    "drop_call_rate_pct": 0.6,
                    "handover_success_pct": 98.9,
                    "avg_sinr_db": 15.0,
                    "throughput_mbps": 45.0,
                }
            ]
        },
    )
    assert resp_xss.status_code == 422
