import ipaddress
from typing import Protocol
from uuid import UUID

from redis.asyncio import BlockingConnectionPool, Redis
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from app.envelope import ApiError, error_response
from app.logs import PROBLEMS

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address
IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network

WINDOW_SECONDS = 60
IP_LIMIT = 300
USER_READ_LIMIT = 120
USER_WRITE_LIMIT = 10
READ_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
HEALTH_PATH = "/health"
IPV6_PREFIX = 64
REDIS_TIMEOUT_SECONDS = 1.0
REDIS_RETRIES = 1
REDIS_POOL_SIZE = 50

COUNT_AND_EXPIRE = """
local count = redis.call('INCR', KEYS[1])
if count == 1 or redis.call('TTL', KEYS[1]) < 0 then
  redis.call('EXPIRE', KEYS[1], ARGV[1])
end
return {count, redis.call('TTL', KEYS[1])}
"""


class RateLimited(ApiError):
    def __init__(self, retry_after: int) -> None:
        super().__init__(429, headers={"Retry-After": str(retry_after)})


class LimiterUnavailable(ApiError):
    def __init__(self) -> None:
        super().__init__(503)


def connect_redis(url: str) -> Redis:
    # The default pool raises when full, which would look like an outage
    pool = BlockingConnectionPool.from_url(
        url,
        max_connections=REDIS_POOL_SIZE,
        timeout=REDIS_TIMEOUT_SECONDS,
        socket_timeout=REDIS_TIMEOUT_SECONDS,
        socket_connect_timeout=REDIS_TIMEOUT_SECONDS,
        retry=Retry(NoBackoff(), REDIS_RETRIES),
    )
    return Redis.from_pool(pool)


class Counter(Protocol):
    async def hit(self, key: str, window_seconds: int) -> tuple[int, int]: ...


class RedisCounter:
    def __init__(self, client: "Redis") -> None:
        self._script = client.register_script(COUNT_AND_EXPIRE)

    async def hit(self, key: str, window_seconds: int) -> tuple[int, int]:
        count, ttl = await self._script(keys=[key], args=[window_seconds])
        return int(count), int(ttl)


class RateLimiter:
    def __init__(self, counter: Counter) -> None:
        self._counter = counter

    async def check(self, key: str, limit: int, *, read: bool) -> None:
        try:
            count, ttl = await self._counter.hit(key, WINDOW_SECONDS)
        except (RedisError, OSError) as error:
            PROBLEMS.warning("rate limiter unavailable error=%s", type(error).__name__)
            if read:
                return
            raise LimiterUnavailable from None
        if count > limit:
            raise RateLimited(max(ttl, 1))

    async def check_user(self, user_id: UUID, *, read: bool) -> None:
        kind, limit = ("read", USER_READ_LIMIT) if read else ("write", USER_WRITE_LIMIT)
        await self.check(f"rl:user:{user_id}:{kind}", limit, read=read)


def _unmap(ip: IPAddress) -> IPAddress:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    return ip


def _bucket(ip: IPAddress) -> str:
    if isinstance(ip, ipaddress.IPv6Address):
        return str(ipaddress.ip_network(f"{ip}/{IPV6_PREFIX}", strict=False))
    return str(ip)


def _trusted(ip: IPAddress, networks: tuple[IPNetwork, ...]) -> bool:
    return any(ip in network for network in networks)


def client_key(scope: Scope, trusted_proxies: tuple[IPNetwork, ...]) -> str:
    client = scope.get("client")
    host = str(client[0]) if client else "unknown"
    try:
        peer = _unmap(ipaddress.ip_address(host))
    except ValueError:
        return host
    if not _trusted(peer, trusted_proxies):
        return _bucket(peer)
    forwarded = Headers(scope=scope).getlist("x-forwarded-for")
    entries = [e.strip() for value in forwarded for e in value.split(",") if e.strip()]
    candidate = peer
    for entry in reversed(entries):
        try:
            candidate = _unmap(ipaddress.ip_address(entry))
        except ValueError:
            return _bucket(peer)
        if not _trusted(candidate, trusted_proxies):
            break
    return _bucket(candidate)


class IpRateLimit:
    def __init__(
        self,
        app: ASGIApp,
        limiter: RateLimiter,
        trusted_proxies: tuple[IPNetwork, ...] = (),
    ) -> None:
        self.app = app
        self.limiter = limiter
        self.trusted_proxies = trusted_proxies

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] == HEALTH_PATH:
            await self.app(scope, receive, send)
            return
        key = f"rl:ip:{client_key(scope, self.trusted_proxies)}"
        try:
            await self.limiter.check(
                key, IP_LIMIT, read=scope["method"] in READ_METHODS
            )
        except ApiError as refusal:
            response = error_response(
                scope,
                refusal.status_code,
                code=refusal.code,
                message=refusal.message,
                headers=refusal.headers,
            )
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)
