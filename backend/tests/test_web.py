from pathlib import Path

from httpx import ASGITransport, AsyncClient

from heimdall_server.config import Settings
from heimdall_server.main import create_app


async def test_serves_built_cabinet(database_url: str, tmp_path: Path) -> None:
    web = tmp_path / "web"
    (web / "assets").mkdir(parents=True)
    (web / "index.html").write_text("<html>Heimdall</html>", encoding="utf-8")
    (web / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (web / "favicon.svg").write_text("<svg/>", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("nope", encoding="utf-8")

    app = create_app(Settings(database_url=database_url, data_dir=tmp_path, web_dir=web))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as c:
        # Маршруты SPA отдают index.html
        for path in ("/", "/groups/1", "/students/5"):
            response = await c.get(path)
            assert response.status_code == 200
            assert "Heimdall" in response.text

        assert (await c.get("/assets/app.js")).text == "console.log(1)"
        assert (await c.get("/favicon.svg")).text == "<svg/>"
        # Выйти за пределы папки кабинета нельзя
        assert "nope" not in (await c.get("/..%2Fsecret.txt")).text
        # Неизвестные пути API — 404, а не index.html
        api_missing = await c.get("/api/does-not-exist")
        assert api_missing.status_code == 404
        assert api_missing.json()["detail"]
        assert (await c.get("/api/health")).status_code == 200
