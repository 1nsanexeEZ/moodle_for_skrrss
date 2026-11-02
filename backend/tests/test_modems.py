"""Справочник модемов и опрос сервером. Вместо железа — эмулятор UHP-20X."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from heimdall_server.models import LabModem
from heimdall_server.services.modem_poller import ModemPoller
from heimdall_server.uhp.emulator import Air, build_air, create_emulator_app


class Network(httpx.AsyncBaseTransport):
    """Сеть аудитории: запрос уходит в эмулятор модема с таким IP, иначе — нет связи."""

    def __init__(self, air: Air) -> None:
        self.modems = {
            modem.management_ip: httpx.ASGITransport(app=create_emulator_app(modem))
            for modem in air.modems
        }

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        transport = self.modems.get(request.url.host)
        if transport is None:
            raise httpx.ConnectError("Нет маршрута до узла", request=request)
        return await transport.handle_async_request(request)


class SlowProfiles(Network):
    """Модем не успевает отдать таблицу профилей /cc3, остальные страницы отдаёт сразу."""

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/cc3":
            raise httpx.ReadTimeout("Модем не успел ответить", request=request)
        return await super().handle_async_request(request)


@pytest.fixture
async def air(app: FastAPI) -> AsyncIterator[Air]:
    """Два модема (10.0.1.101 и 10.0.1.102), пара уже настроена и связь есть."""
    air = build_air(2, ready_pairs=1)
    poller: ModemPoller = app.state.modem_poller
    poller.transport = Network(air)
    yield air
    poller.transport = None


async def add_modem(client: AsyncClient, title: str, address: str) -> dict:
    response = await client.post("/api/labs/modems", json={"title": title, "address": address})
    assert response.status_code == 201, response.text
    return response.json()


async def test_requires_teacher(client: AsyncClient):
    assert (await client.get("/api/labs/modems")).status_code == 401


async def test_create_normalizes_address_and_rejects_duplicates(teacher_client: AsyncClient):
    modem = await add_modem(teacher_client, "Стол 1", " http://10.0.1.101:8080/ ")
    assert modem["address"] == "10.0.1.101:8080"
    assert modem["web_url"] == "http://10.0.1.101:8080"
    assert modem["state"] == "unknown"
    assert modem["status"] is None

    duplicate = await teacher_client.post(
        "/api/labs/modems", json={"title": "Стол 2", "address": "10.0.1.101:8080"}
    )
    assert duplicate.status_code == 409

    for bad in ("", "10.0.1.101/ss40", "10.0.1.101:70000", "мой модем"):
        response = await teacher_client.post(
            "/api/labs/modems", json={"title": "Стол 3", "address": bad}
        )
        assert response.status_code == 422, bad


async def test_check_reads_modem_through_web_interface(teacher_client: AsyncClient, air: Air):
    modem = await add_modem(teacher_client, "Стол 1", "10.0.1.101")
    response = await teacher_client.post(f"/api/labs/modems/{modem['id']}/check")
    assert response.status_code == 200, response.text
    checked = response.json()
    assert checked["state"] == "online"
    assert checked["serial_number"] == air.modems[0].serial_number
    assert checked["model"] == "UHP-20X"
    assert checked["status"]["unit"]["mode"] == "SCPC modem"
    assert checked["status"]["demodulator"]["is_up"] is True
    assert checked["config"]["active_profile"]["tx"]["frequency_khz"] == 1_410_000

    listed = (await teacher_client.get("/api/labs/modems")).json()
    assert [item["serial_number"] for item in listed] == [air.modems[0].serial_number]


async def test_unreachable_modem_is_offline(teacher_client: AsyncClient, air: Air):
    modem = await add_modem(teacher_client, "Стол 9", "10.0.1.250")
    checked = (await teacher_client.post(f"/api/labs/modems/{modem['id']}/check")).json()
    assert checked["state"] == "offline"
    assert "не отвечает" in checked["last_error"]
    assert checked["serial_number"] is None


async def test_status_is_kept_when_config_times_out(
    app: FastAPI, teacher_client: AsyncClient, air: Air
):
    poller: ModemPoller = app.state.modem_poller
    poller.transport = SlowProfiles(air)
    modem = await add_modem(teacher_client, "Стол 1", "10.0.1.101")
    checked = (await teacher_client.post(f"/api/labs/modems/{modem['id']}/check")).json()
    assert checked["state"] == "online"
    assert checked["last_error"] is None
    assert checked["serial_number"] == air.modems[0].serial_number
    assert checked["status"]["unit"]["mode"] == "SCPC modem"
    assert checked["config"] is None
    assert "/cc3" in checked["config_error"]

    # Модем «отпустило» — настройки дочитаны, ошибка ушла.
    poller.transport = Network(air)
    checked = (await teacher_client.post(f"/api/labs/modems/{modem['id']}/check")).json()
    assert checked["config"]["active_profile"]["tx"]["frequency_khz"] == 1_410_000
    assert checked["config_error"] is None


async def test_other_modem_at_address_is_not_accepted(teacher_client: AsyncClient, air: Air):
    modem = await add_modem(teacher_client, "Стол 1", "10.0.1.101")
    await teacher_client.post(f"/api/labs/modems/{modem['id']}/check")

    # Студент «переставил» адреса: теперь по адресу стола 1 отвечает второй модем.
    response = await teacher_client.patch(
        f"/api/labs/modems/{modem['id']}", json={"address": "10.0.1.102"}
    )
    assert response.status_code == 200
    checked = (await teacher_client.post(f"/api/labs/modems/{modem['id']}/check")).json()
    assert checked["state"] == "wrong_device"
    assert air.modems[1].serial_number in checked["last_error"]
    assert checked["serial_number"] == air.modems[0].serial_number

    # Модем заменили осознанно — забываем старый SN.
    await teacher_client.patch(f"/api/labs/modems/{modem['id']}", json={"forget_serial": True})
    checked = (await teacher_client.post(f"/api/labs/modems/{modem['id']}/check")).json()
    assert checked["state"] == "online"
    assert checked["serial_number"] == air.modems[1].serial_number


async def test_poller_reads_config_less_often(app: FastAPI, teacher_client: AsyncClient, air: Air):
    first = await add_modem(teacher_client, "Стол 1", "10.0.1.101")
    await add_modem(teacher_client, "Стол 2", "10.0.1.102")
    poller: ModemPoller = app.state.modem_poller

    await poller.poll_due()
    listed = (await teacher_client.get("/api/labs/modems")).json()
    assert all(item["state"] == "online" and item["config"] for item in listed)
    config_at = listed[0]["config_at"]

    # Сразу второй круг: состояние обновилось, настройки ещё свежие и не перечитывались.
    await poller.poll_due()
    again = (await teacher_client.get(f"/api/labs/modems/{first['id']}")).json()
    assert again["config_at"] == config_at
    assert again["status_at"] > listed[0]["status_at"]

    # Студент выключил передачу — после опроса это видно.
    air.modems[0].config.profile(1).tx_on = False
    async with app.state.sessionmaker() as db:
        modem = await db.get(LabModem, first["id"])
        modem.config_at = datetime.now(UTC) - timedelta(minutes=1)
        await db.commit()
    await poller.poll_due()
    updated = (await teacher_client.get(f"/api/labs/modems/{first['id']}")).json()
    assert updated["status"]["modulator"]["is_up"] is False
    assert updated["config"]["active_profile"]["modulator"]["tx_on"] is False


async def test_delete_modem(teacher_client: AsyncClient):
    modem = await add_modem(teacher_client, "Стол 1", "10.0.1.101")
    assert (await teacher_client.delete(f"/api/labs/modems/{modem['id']}")).status_code == 204
    assert (await teacher_client.get(f"/api/labs/modems/{modem['id']}")).status_code == 404
