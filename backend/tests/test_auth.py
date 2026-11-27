"""Login verification (JWKS, claims, algorithms), health encryption and the admin delete tool."""

import uuid
from collections.abc import AsyncIterator

import httpx
import jwt
import pytest
import respx
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.asymmetric import ec

from app.auth import AuthUnavailable, TokenVerifier, Unauthorized
from app.crypto import HealthCipher, HealthStorageUnavailable
from app.tools import supabase_admin
from app.tools.base import RetryPolicy, ToolError, ToolUnavailable
from tests.family_fixtures import JWKS_URL, SUPABASE_URL, jwks, make_token

USER = uuid.uuid4()


async def no_sleep(_: float) -> None:
    return None


@pytest.fixture
async def http() -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient() as client:
        yield client


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


async def test_valid_token(block_network: respx.MockRouter, http: httpx.AsyncClient) -> None:
    route = block_network.get(JWKS_URL).respond(json=jwks())
    verifier = TokenVerifier(SUPABASE_URL + "/", http)
    assert (await verifier.verify(make_token(USER))).id == USER
    assert (await verifier.verify(make_token(USER))).id == USER
    assert route.call_count == 1  # keys are cached


@pytest.mark.parametrize(
    "claims",
    [
        {"exp": 1},  # expired long ago
        {"aud": "anon"},
        {"iss": "https://evil.example/auth/v1"},
        {"role": "anon"},
        {"role": "service_role"},
        {"sub": "not-a-uuid"},
        {"sub": None},
    ],
)
async def test_rejects_bad_claims(
    block_network: respx.MockRouter, http: httpx.AsyncClient, claims: dict[str, object]
) -> None:
    block_network.get(JWKS_URL).respond(json=jwks())
    with pytest.raises(Unauthorized):
        await TokenVerifier(SUPABASE_URL, http).verify(make_token(USER, **claims))


async def test_rejects_forged_and_malformed(
    block_network: respx.MockRouter, http: httpx.AsyncClient
) -> None:
    block_network.get(JWKS_URL).respond(json=jwks())
    verifier = TokenVerifier(SUPABASE_URL, http)
    other_key = ec.generate_private_key(ec.SECP256R1())
    forged = make_token(USER, key=other_key)
    hs256 = jwt.encode({"sub": str(USER)}, "x" * 32, algorithm="HS256", headers={"kid": "k"})
    unsigned = jwt.encode({"sub": str(USER)}, None, algorithm="none")
    for token in (forged, hs256, unsigned, "garbage", ""):
        with pytest.raises(Unauthorized):
            await verifier.verify(token)


async def test_unknown_kid_refreshes_at_most_once_a_minute(
    block_network: respx.MockRouter, http: httpx.AsyncClient
) -> None:
    route = block_network.get(JWKS_URL).respond(json=jwks())
    clock = Clock()
    verifier = TokenVerifier(SUPABASE_URL, http, clock=clock)
    for _ in range(3):
        with pytest.raises(Unauthorized):
            await verifier.verify(make_token(USER, kid="rotated"))
    assert route.call_count == 1
    clock.now += 61
    route.respond(json=jwks(kid="rotated"))
    assert (await verifier.verify(make_token(USER, kid="rotated"))).id == USER
    assert route.call_count == 2


async def test_jwks_outage(block_network: respx.MockRouter, http: httpx.AsyncClient) -> None:
    route = block_network.get(JWKS_URL).respond(status_code=503)
    clock = Clock()
    verifier = TokenVerifier(SUPABASE_URL, http, clock=clock)
    with pytest.raises(AuthUnavailable):
        await verifier.verify(make_token(USER))
    # No retry storm: within the interval the outage is answered without calling Supabase.
    with pytest.raises(AuthUnavailable):
        await verifier.verify(make_token(USER))
    assert route.call_count == 1
    clock.now += 61
    # With keys already cached, a later outage keeps working on the cached keys.
    route.respond(json=jwks())
    await verifier.verify(make_token(USER))
    clock.now += 700
    route.respond(status_code=500)
    assert (await verifier.verify(make_token(USER))).id == USER
    calls = route.call_count
    assert (await verifier.verify(make_token(USER))).id == USER
    assert route.call_count == calls  # failed refresh is not retried on every request


async def test_not_configured(http: httpx.AsyncClient) -> None:
    with pytest.raises(AuthUnavailable):
        await TokenVerifier(None, http).verify(make_token(USER))


def test_health_cipher_round_trip_and_binding() -> None:
    cipher = HealthCipher(Fernet.generate_key().decode())
    a, b = uuid.uuid4(), uuid.uuid4()
    token = cipher.encrypt(a, ["copd", "asthma"])
    assert b"asthma" not in token
    assert cipher.decrypt(a, token) == ["asthma", "copd"]
    with pytest.raises(HealthStorageUnavailable):
        cipher.decrypt(b, token)  # ciphertext moved to another member
    with pytest.raises(HealthStorageUnavailable):
        HealthCipher(Fernet.generate_key().decode()).decrypt(a, token)  # wrong key
    with pytest.raises(HealthStorageUnavailable):
        cipher.decrypt(a, b"tampered")


@pytest.mark.parametrize("key", [None, "", "not-a-fernet-key"])
def test_health_cipher_without_key(key: str | None) -> None:
    cipher = HealthCipher(key)
    assert not cipher.available
    with pytest.raises(HealthStorageUnavailable):
        cipher.encrypt(USER, ["asthma"])


ADMIN_URL = f"{SUPABASE_URL}/auth/v1/admin/users/{USER}"
FAST = RetryPolicy(attempts=2, sleep=no_sleep)


@pytest.mark.parametrize(
    ("status", "body"),
    [(200, {}), (204, None), (404, {"code": 404, "error_code": "user_not_found"})],
)
async def test_admin_delete_ok(
    block_network: respx.MockRouter, http: httpx.AsyncClient, status: int, body: object
) -> None:
    route = block_network.delete(ADMIN_URL).respond(status_code=status, json=body)
    await supabase_admin.delete_user(http, SUPABASE_URL, "svc-key-123", USER, FAST)
    request = route.calls.last.request
    assert request.headers["apikey"] == "svc-key-123"
    assert request.headers["authorization"] == "Bearer svc-key-123"


async def test_admin_delete_errors(
    block_network: respx.MockRouter, http: httpx.AsyncClient
) -> None:
    route = block_network.delete(ADMIN_URL).respond(status_code=403)
    with pytest.raises(ToolError):
        await supabase_admin.delete_user(http, SUPABASE_URL, "k", USER, FAST)
    # A 404 from a wrong URL or proxy is not "already deleted".
    for body in ({"message": "no Route matched"}, None):
        route.respond(status_code=404, json=body)
        with pytest.raises(ToolError):
            await supabase_admin.delete_user(http, SUPABASE_URL, "k", USER, FAST)
    route.side_effect = [httpx.ConnectError("down"), httpx.Response(500)]
    with pytest.raises(ToolUnavailable):
        await supabase_admin.delete_user(http, SUPABASE_URL, "k", USER, FAST)
    route.side_effect = [httpx.Response(503), httpx.Response(204)]
    await supabase_admin.delete_user(http, SUPABASE_URL, "k", USER, FAST)
