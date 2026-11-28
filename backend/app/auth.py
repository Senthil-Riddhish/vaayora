"""Supabase login verification.

Supabase signs access tokens with an asymmetric key (ES256/RS256) and publishes the public keys
at `<SUPABASE_URL>/auth/v1/.well-known/jwks.json`, so no shared secret is needed. Only
asymmetric algorithms are accepted (never HS256 or "none"). Checked: signature, expiry,
issuer, audience "authenticated", role "authenticated" and a UUID subject.

The keys are fetched with the shared httpx client and cached; an unknown key id triggers at
most one refresh per minute (key rotation without letting junk tokens hammer Supabase).
"""

import asyncio
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Annotated, Any
from uuid import UUID

import httpx
import jwt
from fastapi import Depends, Request

from app.errors import AppError
from app.ratelimit import RateLimiter, client_id

logger = logging.getLogger(__name__)

ALGORITHMS = ["ES256", "RS256"]
JWKS_TTL_S = 600.0
MIN_REFRESH_INTERVAL_S = 60.0
LEEWAY_S = 30


class Unauthorized(AppError):
    status_code = 401
    code = "unauthorized"


class AuthUnavailable(AppError):
    status_code = 503
    code = "auth_unavailable"


@dataclass(frozen=True)
class CurrentUser:
    id: UUID


@dataclass
class TokenVerifier:
    supabase_url: str | None
    client: httpx.AsyncClient
    clock: Callable[[], float] = time.monotonic
    _keys: dict[str, Any] = field(default_factory=dict)
    _fetched_at: float | None = None
    _last_attempt: float | None = None
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    @property
    def issuer(self) -> str:
        return f"{(self.supabase_url or '').rstrip('/')}/auth/v1"

    async def _refresh(self, *, force: bool) -> None:
        # Keys we already hold stay usable while someone else is fetching: never queue on it.
        if self._keys and self._lock.locked():
            return
        async with self._lock:
            now = self.clock()
            fresh = self._fetched_at is not None and now - self._fetched_at < JWKS_TTL_S
            if fresh and not force:
                return
            # At most one attempt per interval, successful or not, so an outage or a stream of
            # tokens with unknown key ids never turns into a stream of calls to Supabase.
            if self._last_attempt is not None and now - self._last_attempt < MIN_REFRESH_INTERVAL_S:
                if not self._keys:
                    raise AuthUnavailable("Sign-in can't be checked right now.")
                return
            self._last_attempt = now
            try:
                response = await self.client.get(
                    f"{self.issuer}/.well-known/jwks.json", timeout=5.0
                )
                response.raise_for_status()
                keys: dict[str, Any] = {}
                for jwk in response.json().get("keys", []):
                    if jwk.get("kid") and jwk.get("alg") in ALGORITHMS:
                        keys[jwk["kid"]] = jwt.PyJWK(jwk).key
            except (httpx.HTTPError, ValueError, jwt.PyJWKError) as exc:
                logger.warning("JWKS fetch failed: %s", type(exc).__name__)
                if not self._keys:
                    raise AuthUnavailable("Sign-in can't be checked right now.") from exc
                return  # keep serving with the keys we already have
            self._keys = keys
            self._fetched_at = now

    async def _key_for(self, kid: str) -> Any:
        await self._refresh(force=False)
        if kid not in self._keys:
            await self._refresh(force=True)
        if kid not in self._keys:
            raise Unauthorized("Please sign in again.")
        return self._keys[kid]

    async def verify(self, token: str) -> CurrentUser:
        if not self.supabase_url:
            raise AuthUnavailable("Sign-in is not set up.")
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as exc:
            raise Unauthorized("Please sign in again.") from exc
        kid = header.get("kid")
        if header.get("alg") not in ALGORITHMS or not isinstance(kid, str):
            raise Unauthorized("Please sign in again.")
        key = await self._key_for(kid)
        try:
            claims = jwt.decode(
                token,
                key,
                algorithms=ALGORITHMS,
                audience="authenticated",
                issuer=self.issuer,
                leeway=LEEWAY_S,
                options={"require": ["exp", "sub", "iss", "aud"]},
            )
            if claims.get("role") != "authenticated":
                raise Unauthorized("Please sign in again.")
            return CurrentUser(id=UUID(str(claims["sub"])))
        except (jwt.PyJWTError, ValueError) as exc:
            raise Unauthorized("Please sign in again.") from exc


def _bearer(request: Request) -> str:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise Unauthorized("Please sign in.")
    return token.strip()


async def current_user(request: Request) -> CurrentUser:
    # Per-IP limit first, so junk tokens can't make us do unlimited signature checks.
    ip_limiter: RateLimiter = request.app.state.limiters["auth"]
    ip_limiter.check(client_id(request, request.app.state.settings.trusted_proxy_hops))
    token = _bearer(request)
    verifier: TokenVerifier = request.app.state.token_verifier
    user = await verifier.verify(token)
    limiter: RateLimiter = request.app.state.limiters["me"]
    limiter.check(str(user.id))
    return user


User = Annotated[CurrentUser, Depends(current_user)]


async def optional_user(request: Request) -> CurrentUser | None:
    """Guests (no Authorization header) are allowed; a header that is present must be valid."""
    if not request.headers.get("authorization"):
        return None
    return await current_user(request)


MaybeUser = Annotated[CurrentUser | None, Depends(optional_user)]
