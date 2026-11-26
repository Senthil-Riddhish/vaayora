import httpx
import pytest
from fastapi import FastAPI
from pydantic import BaseModel

from app.errors import AppError


class Payload(BaseModel):
    minutes_outdoors: int


@pytest.fixture
def app_with_routes(app: FastAPI) -> FastAPI:
    @app.get("/boom-app")
    async def boom_app() -> None:
        raise AppError("Member not found", code="member_not_found", status_code=404)

    @app.get("/boom-unexpected")
    async def boom_unexpected() -> None:
        raise RuntimeError("database password is hunter2-secret")

    @app.post("/echo")
    async def echo(payload: Payload) -> Payload:
        return payload

    return app


@pytest.fixture
async def routes_client(app_with_routes: FastAPI) -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=app_with_routes, raise_app_exceptions=False)
    return httpx.AsyncClient(transport=transport, base_url="http://test")


async def test_app_error_envelope(routes_client: httpx.AsyncClient) -> None:
    response = await routes_client.get("/boom-app")
    assert response.status_code == 404
    assert response.json() == {"error": {"code": "member_not_found", "message": "Member not found"}}


async def test_unexpected_error_hides_details(routes_client: httpx.AsyncClient) -> None:
    response = await routes_client.get("/boom-unexpected")
    assert response.status_code == 500
    body = response.json()
    assert body["error"]["code"] == "internal_error"
    assert "hunter2" not in response.text


async def test_validation_error_envelope(routes_client: httpx.AsyncClient) -> None:
    response = await routes_client.post("/echo", json={"minutes_outdoors": "lots"})
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    assert "minutes_outdoors" in body["error"]["message"]


async def test_not_found_envelope(routes_client: httpx.AsyncClient) -> None:
    response = await routes_client.get("/does-not-exist")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_app_error_defaults() -> None:
    error = AppError("Bad input")
    assert error.status_code == 400
    assert error.code == "bad_request"
