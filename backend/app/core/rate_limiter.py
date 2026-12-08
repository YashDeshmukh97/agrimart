from collections import defaultdict, deque
import ipaddress
import threading
import time
from typing import Protocol
import uuid

from fastapi import Request
import redis
from redis.exceptions import RedisError

from app.core.config import settings


class RateLimitBackendUnavailable(Exception):
    """Raised when a configured distributed rate-limiter backend cannot be reached."""


class RateLimiterBackend(Protocol):
    """Shared protocol for single-process and distributed sliding-window rate limiters."""

    def check_and_increment(
        self, key: str, limit: int, window_seconds: int = 60
    ) -> tuple[bool, int]:
        """Atomically check and consume one request token. Returns (allowed, retry_after_sec)."""

    def ping(self) -> bool:
        """Return True if the rate-limit backend is reachable and healthy."""

    def clear(self) -> None:
        """Clear stored rate-limit buckets cleanly (primarily for automated tests)."""

    def close(self) -> None:
        """Release any open connections cleanly during shutdown."""


class InMemorySlidingWindowBackend:
    """Thread-safe process-local sliding window limiter (suitable for single-worker dev/tests)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check_and_increment(
        self, key: str, limit: int, window_seconds: int = 60
    ) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            dq = self._buckets[key]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= limit:
                retry_after = max(1, int(window_seconds - (now - dq[0])) + 1)
                return False, retry_after
            dq.append(now)
            return True, 0

    def ping(self) -> bool:
        return True

    def clear(self) -> None:
        with self._lock:
            self._buckets.clear()

    def close(self) -> None:
        self.clear()


_REDIS_SLIDING_WINDOW_LUA = """
local key = KEYS[1]
local now_ms = tonumber(ARGV[1])
local window_ms = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local member = ARGV[4]
local cutoff = now_ms - window_ms

redis.call('ZREMRANGEBYSCORE', key, '-inf', cutoff)
local current = redis.call('ZCARD', key)

if current < limit then
    redis.call('ZADD', key, now_ms, member)
    redis.call('PEXPIRE', key, window_ms)
    return {1, 0}
end

local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
local retry_after = 1
if #oldest >= 2 then
    local oldest_ms = tonumber(oldest[2])
    retry_after = math.max(1, math.ceil((oldest_ms + window_ms - now_ms) / 1000))
end
redis.call('PEXPIRE', key, window_ms)
return {0, retry_after}
"""


class RedisSlidingWindowBackend:
    """Atomic Redis Sorted-Set (Lua) sliding-window limiter for multi-worker deployments."""

    def __init__(
        self,
        redis_url: str,
        *,
        key_prefix: str = "mandimitra:rl",
        socket_timeout: float = 1.0,
    ) -> None:
        self._prefix = key_prefix.rstrip(":")
        self._client = redis.Redis.from_url(
            redis_url,
            decode_responses=True,
            socket_timeout=socket_timeout,
            socket_connect_timeout=socket_timeout,
        )
        self._script = self._client.register_script(_REDIS_SLIDING_WINDOW_LUA)

    def _prefixed_key(self, key: str) -> str:
        return f"{self._prefix}:{key}"

    def check_and_increment(
        self, key: str, limit: int, window_seconds: int = 60
    ) -> tuple[bool, int]:
        now_ms = int(time.time() * 1000)
        window_ms = int(window_seconds * 1000)
        member = f"{now_ms}:{uuid.uuid4().hex}"
        try:
            res = self._script(
                keys=[self._prefixed_key(key)],
                args=[now_ms, window_ms, int(limit), member],
            )
            allowed = bool(int(res[0]))
            retry_after = int(res[1])
            return allowed, retry_after
        except RedisError as exc:
            raise RateLimitBackendUnavailable(type(exc).__name__) from exc

    def ping(self) -> bool:
        try:
            return bool(self._client.ping())
        except RedisError:
            return False

    def clear(self) -> None:
        try:
            pattern = f"{self._prefix}:*"
            batch: list[str] = []
            for key in self._client.scan_iter(match=pattern, count=200):
                batch.append(key)
                if len(batch) >= 200:
                    self._client.delete(*batch)
                    batch.clear()
            if batch:
                self._client.delete(*batch)
        except RedisError:
            pass

    def close(self) -> None:
        try:
            self._client.close()
        except RedisError:
            pass


_backend_lock = threading.Lock()
_memory_backend = InMemorySlidingWindowBackend()
_cached_backend_key: tuple[str, str, float, str] | None = None
_cached_redis_backend: RedisSlidingWindowBackend | None = None


def get_rate_limiter_backend() -> RateLimiterBackend:
    """Return the active rate-limiter backend configured by Settings."""
    global _cached_backend_key, _cached_redis_backend

    resolved = settings.resolved_rate_limit_backend
    if resolved == "memory":
        return _memory_backend

    redis_url = settings.REDIS_URL.strip()
    target_key = (
        resolved,
        redis_url,
        settings.RATE_LIMIT_REDIS_SOCKET_TIMEOUT,
        settings.RATE_LIMIT_REDIS_KEY_PREFIX,
    )
    with _backend_lock:
        if _cached_backend_key != target_key or _cached_redis_backend is None:
            if _cached_redis_backend is not None:
                _cached_redis_backend.close()
            _cached_redis_backend = RedisSlidingWindowBackend(
                redis_url,
                key_prefix=settings.RATE_LIMIT_REDIS_KEY_PREFIX,
                socket_timeout=settings.RATE_LIMIT_REDIS_SOCKET_TIMEOUT,
            )
            _cached_backend_key = target_key
        return _cached_redis_backend


def reset_rate_limiter_cache() -> None:
    """Clear in-memory buckets and close any cached Redis client cleanly."""
    global _cached_backend_key, _cached_redis_backend
    _memory_backend.clear()
    with _backend_lock:
        if _cached_redis_backend is not None:
            _cached_redis_backend.close()
            _cached_redis_backend = None
        _cached_backend_key = None


def _parse_ip(raw: str | None) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    if not raw:
        return None
    candidate = raw.strip()
    if candidate.startswith("[") and "]" in candidate:
        candidate = candidate[1 : candidate.index("]")]
    try:
        return ipaddress.ip_address(candidate)
    except ValueError:
        return None


def _is_trusted_proxy(
    ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address | None,
    trusted_networks: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...],
) -> bool:
    if ip_obj is None or not trusted_networks:
        return False
    return any(ip_obj in net for net in trusted_networks)


def extract_client_ip(
    request: Request,
    trusted_networks: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...] | None = None,
) -> str:
    """
    Resolve client IP safely:
    - Never trust client-supplied X-Forwarded-For unless direct peer is in TRUSTED_PROXY_CIDRS.
    - When behind trusted proxies, walk X-Forwarded-For right-to-left and stop at the first non-trusted hop.
    """
    direct_host = request.client.host if request.client and request.client.host else "unknown"
    networks = (
        settings.trusted_proxy_networks if trusted_networks is None else trusted_networks
    )
    if not networks:
        return direct_host

    direct_ip = _parse_ip(direct_host)
    if not _is_trusted_proxy(direct_ip, networks):
        return direct_host

    xff = request.headers.get("X-Forwarded-For", "").strip()
    if not xff:
        return direct_host

    hops = [part.strip() for part in xff.split(",") if part.strip()]
    for hop in reversed(hops):
        hop_ip = _parse_ip(hop)
        if hop_ip is None:
            return direct_host
        if not _is_trusted_proxy(hop_ip, networks):
            return str(hop_ip)

    leftmost_ip = _parse_ip(hops[0]) if hops else None
    return str(leftmost_ip) if leftmost_ip is not None else direct_host
