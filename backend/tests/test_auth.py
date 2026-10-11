from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from tests.conftest import TEACHER


async def _new_client(app: FastAPI) -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")


async def test_health_contains_authors(client: AsyncClient) -> None:
    response = await client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["authors"] == ["Piminov M.A. 333gr", "Parshikov R.E. 333gr"]


async def test_setup_flow(client: AsyncClient) -> None:
    assert (await client.get("/api/auth/status")).json() == {"setup_required": True}
    assert (await client.get("/api/auth/me")).status_code == 401

    response = await client.post("/api/auth/setup", json=TEACHER)
    assert response.status_code == 201
    assert response.json()["login"] == "teacher"
    assert "heimdall_session" in response.cookies

    me = await client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["full_name"] == TEACHER["full_name"]
    assert (await client.get("/api/auth/status")).json() == {"setup_required": False}


async def test_setup_only_once(teacher_client: AsyncClient) -> None:
    response = await teacher_client.post("/api/auth/setup", json={**TEACHER, "login": "another"})
    assert response.status_code == 409


async def test_setup_validation(client: AsyncClient) -> None:
    short = await client.post("/api/auth/setup", json={**TEACHER, "password": "123"})
    assert short.status_code == 422
    bad_login = await client.post("/api/auth/setup", json={**TEACHER, "login": "логин с пробелом"})
    assert bad_login.status_code == 422


async def test_login_and_logout(teacher_client: AsyncClient, app: FastAPI) -> None:
    async with await _new_client(app) as other:
        wrong = await other.post("/api/auth/login", json={"login": "teacher", "password": "nope"})
        assert wrong.status_code == 401
        assert (await other.get("/api/auth/me")).status_code == 401

        ok = await other.post(
            "/api/auth/login", json={"login": "teacher", "password": TEACHER["password"]}
        )
        assert ok.status_code == 200
        assert (await other.get("/api/auth/me")).status_code == 200

        assert (await other.post("/api/auth/logout")).status_code == 204
        assert (await other.get("/api/auth/me")).status_code == 401

    # Сессия первого клиента не затронута
    assert (await teacher_client.get("/api/auth/me")).status_code == 200


async def test_login_rate_limit(teacher_client: AsyncClient) -> None:
    for _ in range(5):
        response = await teacher_client.post(
            "/api/auth/login", json={"login": "teacher", "password": "wrong"}
        )
        assert response.status_code == 401
    blocked = await teacher_client.post(
        "/api/auth/login", json={"login": "teacher", "password": TEACHER["password"]}
    )
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers


async def test_change_password_revokes_other_sessions(
    teacher_client: AsyncClient, app: FastAPI
) -> None:
    async with await _new_client(app) as other:
        await other.post(
            "/api/auth/login", json={"login": "teacher", "password": TEACHER["password"]}
        )
        assert (await other.get("/api/auth/me")).status_code == 200

        wrong = await teacher_client.post(
            "/api/auth/password",
            json={"current_password": "wrong", "new_password": "new-password-1"},
        )
        assert wrong.status_code == 400

        ok = await teacher_client.post(
            "/api/auth/password",
            json={"current_password": TEACHER["password"], "new_password": "new-password-1"},
        )
        assert ok.status_code == 204
        assert (await teacher_client.get("/api/auth/me")).status_code == 200
        assert (await other.get("/api/auth/me")).status_code == 401

    async with await _new_client(app) as fresh:
        response = await fresh.post(
            "/api/auth/login", json={"login": "teacher", "password": "new-password-1"}
        )
        assert response.status_code == 200


async def test_update_profile(teacher_client: AsyncClient) -> None:
    response = await teacher_client.patch("/api/auth/me", json={"full_name": "  Петров П.П.  "})
    assert response.status_code == 200
    assert response.json()["full_name"] == "Петров П.П."


async def test_foreign_origin_rejected(teacher_client: AsyncClient) -> None:
    response = await teacher_client.patch(
        "/api/auth/me", json={"full_name": "Взлом"}, headers={"Origin": "http://evil.example"}
    )
    assert response.status_code == 403
    same = await teacher_client.patch(
        "/api/auth/me", json={"full_name": "Свой"}, headers={"Origin": "http://testserver"}
    )
    assert same.status_code == 200
