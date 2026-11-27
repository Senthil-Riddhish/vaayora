import httpx

from app.config import Settings
from app.main import create_app


async def test_production_adds_hsts_and_hides_docs() -> None:
    settings = Settings(_env_file=None, app_env="production")  # type: ignore[call-arg]
    transport = httpx.ASGITransport(app=create_app(settings))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        health = await client.get("/health")
        docs = await client.get("/docs")
        openapi = await client.get("/openapi.json")
    assert "max-age" in health.headers["strict-transport-security"]
    assert docs.status_code == 404
    assert openapi.status_code == 404


async def test_docs_available_outside_production(client: httpx.AsyncClient) -> None:
    response = await client.get("/openapi.json")
    assert response.status_code == 200
    assert response.json()["info"]["title"] == "Vaayora API"
    assert "content-security-policy" not in response.headers
