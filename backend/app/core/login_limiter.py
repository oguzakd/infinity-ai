from __future__ import annotations

import hashlib
import hmac
import ipaddress
import threading
import time
from collections import OrderedDict, deque
from dataclasses import dataclass


@dataclass(frozen=True)
class LimitResult:
    limited: bool
    retry_after: int = 0


class LoginRateLimiter:
    """Bounded, process-local sliding-window limiter for login failures."""

    def __init__(self, *, window_seconds: int = 300, source_limit: int = 30,
                 account_limit: int = 10, max_buckets: int = 10000,
                 clock=time.monotonic) -> None:
        self.window = window_seconds
        self.source_limit = source_limit
        self.account_limit = account_limit
        self.max_buckets = max_buckets
        self.clock = clock
        self._buckets: OrderedDict[str, deque[float]] = OrderedDict()
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> deque[float] | None:
        bucket = self._buckets.get(key)
        if bucket is None:
            expired = [name for name, values in self._buckets.items()
                       if not values or values[-1] <= now - self.window]
            for name in expired:
                self._buckets.pop(name, None)
            if len(self._buckets) >= self.max_buckets:
                return None
            bucket = deque()
            self._buckets[key] = bucket
        while bucket and bucket[0] <= now - self.window:
            bucket.popleft()
        self._buckets.move_to_end(key)
        return bucket

    def check(self, source: str, account_digest: str) -> LimitResult:
        now = self.clock()
        with self._lock:
            for key, limit in ((f"source:{source}", self.source_limit),
                               (f"account:{account_digest}", self.account_limit)):
                bucket = self._prune(key, now)
                if bucket is None:
                    return LimitResult(True, self.window)
                if len(bucket) >= limit:
                    return LimitResult(True, max(1, int(bucket[0] + self.window - now + 0.999)))
        return LimitResult(False)

    def failure(self, source: str, account_digest: str) -> None:
        now = self.clock()
        with self._lock:
            for key in (f"source:{source}", f"account:{account_digest}"):
                bucket = self._prune(key, now)
                if bucket is not None:
                    bucket.append(now)

    def success(self, account_digest: str) -> None:
        with self._lock:
            self._buckets.pop(f"account:{account_digest}", None)


def account_key(email: str, secret: str) -> str:
    return hmac.new(secret.encode(), email.strip().lower().encode(), hashlib.sha256).hexdigest()


def client_address(request, trusted_proxy_cidrs: list[str]) -> str:
    peer = request.client.host if request.client else "unknown"
    try:
        peer_ip = ipaddress.ip_address(peer)
    except ValueError:
        return peer
    trusted = False
    for cidr in trusted_proxy_cidrs:
        try:
            trusted |= peer_ip in ipaddress.ip_network(cidr, strict=False)
        except ValueError:
            continue
    if not trusted:
        return str(peer_ip)
    forwarded = request.headers.get("x-forwarded-for", "").strip()
    # The configured proxy must overwrite this header with one address.
    if forwarded and "," not in forwarded:
        try:
            return str(ipaddress.ip_address(forwarded))
        except ValueError:
            pass
    return str(peer_ip)
