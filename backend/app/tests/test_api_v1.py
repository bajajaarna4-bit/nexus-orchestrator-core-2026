from __future__ import annotations

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from backend.app.db.seed import seed_database
from backend.app.main import app


@pytest_asyncio.fixture(scope="function")
async def client() -> AsyncClient:  # type: ignore[misc]
    await seed_database()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


@pytest.mark.asyncio
async def test_health_ready_and_security_headers(client: AsyncClient) -> None:
    res = await client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.json()["status"] == "healthy"
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert res.headers["X-Frame-Options"] == "DENY"
    assert "X-Correlation-ID" in res.headers

    ready = await client.get("/api/v1/ready")
    assert ready.status_code == 200

    prom = await client.get("/api/v1/metrics/prometheus")
    assert prom.status_code == 200


@pytest.mark.asyncio
async def test_authz_enforcement_and_full_api_flow(client: AsyncClient) -> None:
    # 1. Unauthenticated request blocked
    unauth = await client.get("/api/v1/tools")
    assert unauth.status_code == 401

    # 2. Login with seeded admin
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@nexus.local", "password": "NexusAdmin2026!"},
    )
    assert login_res.status_code == 200
    tokens = login_res.json()
    access_token = tokens["access_token"]
    refresh_token = tokens["refresh_token"]
    headers = {"Authorization": f"Bearer {access_token}"}

    # 3. Refresh token rotation
    ref_res = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
    assert ref_res.status_code == 200
    assert ref_res.json()["refresh_token"] != refresh_token

    # 4. API key creation & auth via X-API-Key
    key_res = await client.post("/api/v1/auth/api-keys", json={"name": "ci-key"}, headers=headers)
    assert key_res.status_code == 201
    raw_key = key_res.json()["raw_key"]

    me_via_key = await client.get("/api/v1/auth/me", headers={"X-API-Key": raw_key})
    assert me_via_key.status_code == 200
    assert me_via_key.json()["email"] == "admin@nexus.local"

    # 5. List tools and capabilities
    tools_res = await client.get("/api/v1/tools", headers=headers)
    assert tools_res.status_code == 200
    assert len(tools_res.json()) >= 10

    # 6. Plan workflow from goal
    plan_res = await client.post(
        "/api/v1/workflows/plan",
        json={"goal": "Research competitors, pull sales data, draft a report, email it for approval"},
        headers=headers,
    )
    assert plan_res.status_code == 201
    wf_id = plan_res.json()["id"]

    # 7. Start run -> pauses at approval gate for email_send
    run_res = await client.post(
        "/api/v1/runs",
        json={"workflow_id": wf_id, "routing_strategy": "best_score"},
        headers=headers,
    )
    assert run_res.status_code == 201
    run_data = run_res.json()
    assert run_data["status"] == "paused"

    # 8. Verify checkpoints & routing decisions
    cps = await client.get(f"/api/v1/runs/{run_data['id']}/checkpoints", headers=headers)
    assert cps.status_code == 200
    assert len(cps.json()) == 5

    routing = await client.get(f"/api/v1/runs/{run_data['id']}/routing", headers=headers)
    assert routing.status_code == 200
    assert len(routing.json()) >= 5

    # 9. Audit chain verification
    audit_verify = await client.get("/api/v1/audit/verify", headers=headers)
    assert audit_verify.status_code == 200
    assert audit_verify.json()["is_valid"] is True
