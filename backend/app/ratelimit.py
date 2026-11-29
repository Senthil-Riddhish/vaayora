"""Per-client sliding-window rate limits (in memory) and the client-identity rule.

Good enough for one backend instance (the free Render service).

Client identity behind a proxy: set TRUSTED_PROXY_HOPS to the number of proxies in front of
the app (Render: 1). The client is then the address that many entries from the RIGHT of
X-Forwarded-For: proxies append, so right-hand entries come from infrastructure we trust and
left-hand ones can be forged by the client. With 0 hops the socket peer is used. Never run
uvicorn with --forwarded-allow-ips='*' (it trusts the forgeable leftmost entry).
"""

import ipaddress
import time
from collections import OrderedDict, deque
from collections.abc import Callable

from fastapi import Request

from app.errors import AppError

MAX_TRACKED_CLIENTS = 10_000


class RateLimited(AppError):
    status_code = 429
    code = "rate_limited"


class RateLimiter:
    def __init__(
        self, limit: int, window_s: float, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.limit = limit
        self.window_s = window_s
        self._clock = clock
        # Least recently seen client first, so eviction drops idle clients, not active ones.
        self._hits: OrderedDict[str, deque[float]] = OrderedDict()

    def _evict(self, now: float) -> None:
        """Bound memory without resetting anyone's active limit."""
        for client in list(self._hits):
            if len(self._hits) <= MAX_TRACKED_CLIENTS:
                return
            hits = self._hits[client]
            if not hits or now - hits[-1] >= self.window_s:
                del self._hits[client]  # idle: forgetting it changes nothing
        while len(self._hits) > MAX_TRACKED_CLIENTS:
            self._hits.popitem(last=False)  # still too many: drop least recently seen

    def allow(self, client_id: str, cost: int = 1) -> bool:
        """Record `cost` hits if they fit in the window; return whether they did."""
        now = self._clock()
        hits = self._hits.get(client_id)
        if hits is None:
            hits = self._hits[client_id] = deque()
            if len(self._hits) > MAX_TRACKED_CLIENTS:
                self._evict(now)
        else:
            self._hits.move_to_end(client_id)
        while hits and now - hits[0] >= self.window_s:
            hits.popleft()
        if len(hits) + cost > self.limit:
            return False
        hits.extend([now] * cost)
        return True

    def fits(self, client_id: str, cost: int = 1) -> bool:
        """Whether `cost` more hits would fit now, without recording them."""
        now = self._clock()
        hits = self._hits.get(client_id)
        if hits is None:
            return cost <= self.limit
        recent = sum(1 for t in hits if now - t < self.window_s)
        return recent + cost <= self.limit

    def check(self, client_id: str) -> None:
        if not self.allow(client_id):
            raise RateLimited("Too many requests. Please wait a moment and try again.")


def _network(address: str) -> str:
    """IPv6 clients are limited per /64 (one home or phone usually owns a whole /64)."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return address
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is None:
        return str(ipaddress.ip_network(f"{ip}/64", strict=False))
    return str(ip.ipv4_mapped or ip) if isinstance(ip, ipaddress.IPv6Address) else str(ip)


def client_id(request: Request, trusted_proxy_hops: int) -> str:
    if trusted_proxy_hops > 0:
        forwarded = request.headers.get("x-forwarded-for", "")
        parts = [p.strip() for p in forwarded.split(",") if p.strip()]
        if len(parts) >= trusted_proxy_hops:
            return _network(parts[-trusted_proxy_hops])
    return _network(request.client.host) if request.client else "unknown"


def rate_limit(name: str) -> Callable[[Request], None]:
    """Dependency: apply the app's limiter called `name` (see create_app)."""

    def dependency(request: Request) -> None:
        limiter: RateLimiter = request.app.state.limiters[name]
        limiter.check(client_id(request, request.app.state.settings.trusted_proxy_hops))

    return dependency


def allow_all(limiters: "list[RateLimiter]", client_id: str, cost: int = 1) -> bool:
    """Record `cost` in every limiter only if it fits in all of them (no window is spent when
    another one refuses)."""
    if not all(limiter.fits(client_id, cost) for limiter in limiters):
        return False
    return all(limiter.allow(client_id, cost) for limiter in limiters)
