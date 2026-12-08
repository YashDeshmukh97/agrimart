from concurrent.futures import ThreadPoolExecutor
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

from fastapi.testclient import TestClient
import httpx
from pydantic import ValidationError
import pytest
import redis
from sqlalchemy.orm import Session

from app.core.config import Settings, settings
from app.core.logging import StructuredJsonFormatter, sanitize_log_text
from app.core.metrics import metrics_registry
from app.core.rate_limiter import RedisSlidingWindowBackend, extract_client_ip, reset_rate_limiter_cache
from app.core.security import hash_password
from app.core.security_middleware import clear_rate_limit_buckets
from app.models import User

TEST_REDIS_URL = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/15")


def _require_live_redis() -> redis.Redis:
    try:
        client = redis.Redis.from_url(TEST_REDIS_URL, decode_responses=True, socket_timeout=1.0)
        assert client.ping() is True
        return client
    except Exception as exc:
        pytest.fail(
            f"Live Redis is required for Phase 11 distributed tests at {TEST_REDIS_URL}: {exc}"
        )


def test_config_profiles_trusted_proxies_and_log_sanitization():
    # Reject wildcard CORS in staging/production
    with pytest.raises(ValidationError):
        Settings(
            APP_ENV="staging",
            JWT_SECRET_KEY="a-very-strong-staging-jwt-secret-key-32plus",
            CORS_ORIGINS="*",
            _env_file=None,
        )

    # Reject redis backend without REDIS_URL
    with pytest.raises(ValidationError):
        Settings(RATE_LIMIT_BACKEND="redis", REDIS_URL="", _env_file=None)

    # Reject invalid CIDR
    with pytest.raises(ValidationError):
        Settings(TRUSTED_PROXY_CIDRS="not-a-cidr", _env_file=None)

    # Reject default dev postgres password in production
    with pytest.raises(ValidationError):
        Settings(
            APP_ENV="production",
            JWT_SECRET_KEY="a-very-strong-prod-jwt-secret-key-at-least-32chars",
            CORS_ORIGINS="https://mandimitra.in",
            DATABASE_URL="postgresql+psycopg://mandimitra:mandimitra_dev_only@db:5432/mandimitra",
            _env_file=None,
        )

    # Log sanitization & JSON formatter never leak bearer tokens, passwords, or Redis credentials
    raw = "Auth failed for redis://admin:s3cr3tPass@redis:6379/0 with Bearer eyJhbGciOiJIUzI1NiJ9.abc.def password=MySecret123"
    scrubbed = sanitize_log_text(raw)
    assert "s3cr3tPass" not in scrubbed
    assert "eyJhbGciOiJIUzI1NiJ9" not in scrubbed
    assert "MySecret123" not in scrubbed

    formatter = StructuredJsonFormatter()
    rec = logging.LogRecord(
        name="mandimitra",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="GET /api/v1/health/ready -> 200 (1.5ms)",
        args=(),
        exc_info=None,
    )
    rec.request_id = "req-json-test-01"
    rec.method = "GET"
    rec.route = "/api/v1/health/ready"
    rec.status_code = 200
    rec.duration_ms = 1.5
    parsed = json.loads(formatter.format(rec))
    assert parsed["request_id"] == "req-json-test-01"
    assert parsed["status_code"] == 200
    assert parsed["route"] == "/api/v1/health/ready"


def test_trusted_proxy_ip_extraction_and_spoof_resistance():
    class _Client:
        def __init__(self, host: str) -> None:
            self.host = host

    class _FakeReq:
        def __init__(self, direct_host: str, xff: str | None = None) -> None:
            self.client = _Client(direct_host)
            self.headers = {"X-Forwarded-For": xff} if xff is not None else {}

    trusted = Settings(TRUSTED_PROXY_CIDRS="127.0.0.1/32,10.0.0.0/8", _env_file=None).trusted_proxy_networks

    # Direct client outside trusted CIDR cannot spoof X-Forwarded-For
    assert extract_client_ip(_FakeReq("198.51.100.22", "1.2.3.4"), trusted) == "198.51.100.22"

    # Empty trusted CIDRs always uses direct host
    assert extract_client_ip(_FakeReq("127.0.0.1", "203.0.113.5"), ()) == "127.0.0.1"

    # Right-to-left walk ignores left-spoofed IPs and strips trusted proxy hops cleanly
    assert (
        extract_client_ip(
            _FakeReq("127.0.0.1", "8.8.8.8, 203.0.113.45, 10.2.3.4"), trusted
        )
        == "203.0.113.45"
    )


def test_real_redis_atomic_sliding_window_expiry_and_fail_modes(
    client: TestClient, db_session: Session, monkeypatch
):
    r_client = _require_live_redis()
    r_client.flushdb()

    backend = RedisSlidingWindowBackend(
        TEST_REDIS_URL, key_prefix="mandimitra:test_rl", socket_timeout=1.0
    )
    try:
        # 1. Window expiration & PEXPIRE TTL bounded memory
        assert backend.check_and_increment("exp_key", limit=2, window_seconds=1) == (True, 0)
        assert backend.check_and_increment("exp_key", limit=2, window_seconds=1) == (True, 0)
        allowed, retry_after = backend.check_and_increment("exp_key", limit=2, window_seconds=1)
        assert allowed is False
        assert retry_after >= 1
        ttl_ms = r_client.pttl("mandimitra:test_rl:exp_key")
        assert 0 < ttl_ms <= 1000

        time.sleep(1.15)
        assert backend.check_and_increment("exp_key", limit=2, window_seconds=1) == (True, 0)

        # 2. Atomic concurrent requests on live Redis: limit=5 across 15 concurrent threads -> exactly 5 allowed
        def _hit(_idx: int) -> bool:
            ok, _ = backend.check_and_increment("burst_key", limit=5, window_seconds=60)
            return ok

        with ThreadPoolExecutor(max_workers=10) as pool:
            results = list(pool.map(_hit, range(15)))
        assert results.count(True) == 5
        assert results.count(False) == 10
    finally:
        backend.clear()
        backend.close()

    # 3. End-to-end middleware with live Redis + trusted proxy + secondary user key + metrics + readiness
    monkeypatch.setattr(settings, "REDIS_URL", TEST_REDIS_URL)
    monkeypatch.setattr(settings, "RATE_LIMIT_BACKEND", "redis")
    monkeypatch.setattr(settings, "RATE_LIMIT_REDIS_KEY_PREFIX", "mandimitra:e2e_rl")
    monkeypatch.setattr(settings, "TRUSTED_PROXY_CIDRS", "127.0.0.1/32")
    monkeypatch.setattr(settings, "RATE_LIMIT_AUTH_PER_MINUTE", 3)
    monkeypatch.setattr(settings, "RATE_LIMIT_ADMIN_EXPORT_PER_MINUTE", 2)
    clear_rate_limit_buckets()

    try:
        # Readiness probe confirms PostgreSQL + Redis connected cleanly
        ready = client.get("/api/v1/health/ready")
        assert ready.status_code == 200
        assert ready.json()["database"] == "connected"
        assert ready.json()["redis"] == "connected"

        # Untrusted spoofed IP rejected via direct TestClient testclient IP vs XFF when trusted=127.0.0.1:
        # Note: TestClient client.host is "testclient" (not in 127.0.0.1/32), so XFF is ignored!
        for _ in range(3):
            client.post(
                "/api/v1/auth/login",
                json={"identifier": "9990001111", "password": "BadPassword@123"},
                headers={"X-Forwarded-For": f"198.51.100.{uuid.uuid4().int % 200 + 1}"},
            )
        throttled = client.post(
            "/api/v1/auth/login",
            json={"identifier": "9990001111", "password": "BadPassword@123"},
            headers={"X-Forwarded-For": "203.0.113.99"},
        )
        assert throttled.status_code == 429
        assert throttled.json()["code"] == "RATE_LIMIT_EXCEEDED"
        assert int(throttled.headers["retry-after"]) >= 1

        # Create admin and verify secondary user-identity rate limit on /admin/reports/users/export
        admin = User(
            full_name="Metrics Admin",
            phone="9899000001",
            email="metrics_admin@mandimitra.in",
            password_hash=hash_password("StrongAdmin@123"),
            role="admin",
            state="Maharashtra",
            district="Pune",
            verification_status="verified",
            is_active=True,
        )
        db_session.add(admin)
        db_session.commit()
        clear_rate_limit_buckets()
        adm_login = client.post(
            "/api/v1/auth/login",
            json={"identifier": "9899000001", "password": "StrongAdmin@123"},
        )
        assert adm_login.status_code == 200
        a_hdrs = {"Authorization": f"Bearer {adm_login.json()['access_token']}"}

        # Metrics endpoint is RBAC protected & reports Prometheus + JSON cleanly
        assert client.get("/api/v1/admin/metrics").status_code == 401
        m_res = client.get("/api/v1/admin/metrics", headers=a_hdrs)
        assert m_res.status_code == 200
        assert m_res.json()["redis_status"] == "connected"
        prom = client.get("/api/v1/admin/metrics?format=prometheus", headers=a_hdrs)
        assert prom.status_code == 200
        assert "mandimitra_http_requests_total" in prom.text

        # Even if client IP could vary behind trusted proxy, secondary user limiter enforces limit=2
        for _ in range(2):
            exp_ok = client.get("/api/v1/admin/reports/users/export", headers=a_hdrs)
            assert exp_ok.status_code == 200
        exp_429 = client.get("/api/v1/admin/reports/users/export", headers=a_hdrs)
        assert exp_429.status_code == 429

        # 4. Redis unavailability -> fail-open vs fail-closed behavior
        monkeypatch.setattr(settings, "REDIS_URL", "redis://127.0.0.1:6399/0")
        monkeypatch.setattr(settings, "RATE_LIMIT_REDIS_SOCKET_TIMEOUT", 0.2)
        reset_rate_limiter_cache()

        ready_deg = client.get("/api/v1/health/ready")
        assert ready_deg.status_code == 503
        assert ready_deg.json()["redis"] == "unavailable"
        assert client.get("/api/v1/health/live").status_code == 200

        monkeypatch.setattr(settings, "RATE_LIMIT_FAIL_MODE", "open")
        open_res = client.post(
            "/api/v1/auth/login",
            json={"identifier": "9899000001", "password": "StrongAdmin@123"},
        )
        assert open_res.status_code == 200

        monkeypatch.setattr(settings, "RATE_LIMIT_FAIL_MODE", "closed")
        closed_res = client.post(
            "/api/v1/auth/login",
            json={"identifier": "9899000001", "password": "StrongAdmin@123"},
        )
        assert closed_res.status_code == 503
        assert closed_res.json()["code"] == "RATE_LIMITER_UNAVAILABLE"
    finally:
        reset_rate_limiter_cache()
        r_client.flushdb()


def test_real_redis_multi_worker_uvicorn_shared_rate_limiting():
    """
    Launch two independent Uvicorn single-worker API processes on different ports
    sharing the exact same live Redis instance and prove global distributed limit enforcement.
    """
    r_client = _require_live_redis()
    r_client.flushdb()

    backend_dir = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env.update(
        {
            "APP_ENV": "development",
            "REDIS_URL": TEST_REDIS_URL,
            "RATE_LIMIT_BACKEND": "redis",
            "RATE_LIMIT_FAIL_MODE": "closed",
            "RATE_LIMIT_REDIS_KEY_PREFIX": "mandimitra:mw_rl",
            "RATE_LIMIT_AUTH_PER_MINUTE": "4",
        }
    )

    p1 = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "18101"],
        cwd=str(backend_dir),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    p2 = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "18102"],
        cwd=str(backend_dir),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        with httpx.Client(trust_env=False, timeout=3.0) as http:
            # Wait for both independent worker processes to report live
            for url in (
                "http://127.0.0.1:18101/api/v1/health/live",
                "http://127.0.0.1:18102/api/v1/health/live",
            ):
                deadline = time.time() + 15
                up = False
                while time.time() < deadline:
                    try:
                        if http.get(url, timeout=1.0).status_code == 200:
                            up = True
                            break
                    except httpx.HTTPError:
                        time.sleep(0.25)
                assert up, f"Worker failed to start: {url}"

            # Send 2 auth attempts to worker 1 and 2 to worker 2 -> total 4 (allowed)
            for idx, base in enumerate(
                [
                    "http://127.0.0.1:18101",
                    "http://127.0.0.1:18102",
                    "http://127.0.0.1:18101",
                    "http://127.0.0.1:18102",
                ]
            ):
                res = http.post(
                    f"{base}/api/v1/auth/login",
                    json={"identifier": f"98000999{idx}", "password": "BadPassword@123"},
                )
                assert res.status_code == 401

            # 5th request hitting worker 1 MUST be blocked with 429 because Redis shared state tracks all workers
            res5 = http.post(
                "http://127.0.0.1:18101/api/v1/auth/login",
                json={"identifier": "980009995", "password": "BadPassword@123"},
            )
            assert res5.status_code == 429
            assert res5.json()["code"] == "RATE_LIMIT_EXCEEDED"
    finally:
        for proc in (p1, p2):
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        r_client.flushdb()


def test_uvicorn_proxy_headers_alignment_and_spoof_resistance():
    """
    Verify Uvicorn --proxy-headers + --forwarded-allow-ips aligns strictly with TRUSTED_PROXY_CIDRS
    and refuses spoofed X-Forwarded-For headers when direct peer is untrusted or proxy headers are disabled.
    """
    r_client = _require_live_redis()
    r_client.flushdb()

    backend_dir = Path(__file__).resolve().parents[1]
    base_env = os.environ.copy()
    base_env.update(
        {
            "APP_ENV": "development",
            "REDIS_URL": TEST_REDIS_URL,
            "RATE_LIMIT_BACKEND": "redis",
            "RATE_LIMIT_FAIL_MODE": "closed",
            "RATE_LIMIT_REDIS_KEY_PREFIX": "mandimitra:proxy_rl",
            "RATE_LIMIT_AUTH_PER_MINUTE": "2",
        }
    )

    # Worker A: TRUSTED_PROXY_CIDRS=127.0.0.1/32 matching --forwarded-allow-ips=127.0.0.1/32
    env_a = dict(base_env)
    env_a["TRUSTED_PROXY_CIDRS"] = "127.0.0.1/32"
    p_a = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            "18103",
            "--proxy-headers",
            "--forwarded-allow-ips",
            "127.0.0.1/32",
        ],
        cwd=str(backend_dir),
        env=env_a,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    # Worker B: untrusted / empty proxy config (--no-proxy-headers) -> ignores X-Forwarded-For even from 127.0.0.1
    env_b = dict(base_env)
    env_b["TRUSTED_PROXY_CIDRS"] = ""
    p_b = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            "18104",
            "--no-proxy-headers",
        ],
        cwd=str(backend_dir),
        env=env_b,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        with httpx.Client(trust_env=False, timeout=3.0) as http:
            for url in (
                "http://127.0.0.1:18103/api/v1/health/live",
                "http://127.0.0.1:18104/api/v1/health/live",
            ):
                deadline = time.time() + 15
                up = False
                while time.time() < deadline:
                    try:
                        if http.get(url, timeout=1.0).status_code == 200:
                            up = True
                            break
                    except httpx.HTTPError:
                        time.sleep(0.25)
                assert up, f"Proxy test worker failed to start: {url}"

            # On Worker A (trusted 127.0.0.1/32), forged left XFF hop (8.8.8.8, 1.1.1.1) with real right hop 203.0.113.77
            # extracts 203.0.113.77 on all attempts, so attempt 3 is 429 even if attacker rotates leftmost spoofed IP!
            for spoof in ("8.8.8.8", "9.9.9.9"):
                r = http.post(
                    "http://127.0.0.1:18103/api/v1/auth/login",
                    json={"identifier": "9800088801", "password": "BadPassword@123"},
                    headers={"X-Forwarded-For": f"{spoof}, 203.0.113.77"},
                )
                assert r.status_code == 401
            r_a3 = http.post(
                "http://127.0.0.1:18103/api/v1/auth/login",
                json={"identifier": "9800088802", "password": "BadPassword@123"},
                headers={"X-Forwarded-For": "4.4.4.4, 203.0.113.77"},
            )
            assert r_a3.status_code == 429

            # On Worker B (--no-proxy-headers, empty TRUSTED_PROXY_CIDRS), rotating XFF cannot evade direct client IP bucket!
            for idx, spoof_ip in enumerate(("198.51.100.1", "198.51.100.2")):
                r = http.post(
                    "http://127.0.0.1:18104/api/v1/auth/login",
                    json={"identifier": f"980008881{idx}", "password": "BadPassword@123"},
                    headers={"X-Forwarded-For": spoof_ip},
                )
                assert r.status_code == 401
            r_b3 = http.post(
                "http://127.0.0.1:18104/api/v1/auth/login",
                json={"identifier": "9800088813", "password": "BadPassword@123"},
                headers={"X-Forwarded-For": "198.51.100.3"},
            )
            assert r_b3.status_code == 429
    finally:
        for proc in (p_a, p_b):
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        r_client.flushdb()
