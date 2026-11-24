"""Лабораторная SCPC с модемами: запуск по схеме «студенты ↔ модемы», процент и дашборд."""

from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from heimdall_server.services.modem_poller import ModemPoller
from heimdall_server.uhp.emulator import Air, build_air
from heimdall_server.uhp.emulator.state import Route, configure_ready_pair
from tests.test_labs import _make_group, _student_headers
from tests.test_modems import Network


@pytest.fixture
async def air(app: FastAPI) -> AsyncIterator[Air]:
    """Четыре модема: пара 1↔2 уже настроена, 3 и 4 — с заводскими настройками."""
    air = build_air(4, ready_pairs=1)
    poller: ModemPoller = app.state.modem_poller
    poller.transport = Network(air)
    yield air
    poller.transport = None


@pytest.fixture
async def bus_air(app: FastAPI) -> AsyncIterator[Air]:
    """Аудитория: 6 модемов на общей шине ПЧ, пары 1 и 2 настроены на разных частотах."""
    air = build_air(6, medium="bus", ready_pairs=2)
    poller: ModemPoller = app.state.modem_poller
    poller.transport = Network(air)
    yield air
    poller.transport = None


async def register_modems(client: AsyncClient, air: Air) -> list[int]:
    ids = []
    for index, modem in enumerate(air.modems):
        response = await client.post(
            "/api/labs/modems",
            json={"title": f"Стол {index + 1}", "address": modem.management_ip},
        )
        assert response.status_code == 201, response.text
        ids.append(response.json()["id"])
    return ids


async def poll_with_config(poller: ModemPoller, modem_ids: list[int]) -> None:
    """Как кнопка «Проверить» у каждого модема: перечитать и состояние, и настройки."""
    for modem_id in modem_ids:
        await poller.refresh(modem_id, with_config=True)
    await poller.update_progress()


def launch_body(group_id: int, modem_ids: list[int], students: list[dict]) -> dict:
    return {
        "lab_key": "uhp-scpc-link",
        "group_id": group_id,
        "modem_pairs": [
            {
                "modems": [
                    {"modem_id": modem_ids[0], "student_id": students[0]["id"]},
                    {"modem_id": modem_ids[1], "student_id": students[1]["id"]},
                ]
            },
            {
                # Один студент ведёт оба модема.
                "modems": [
                    {"modem_id": modem_ids[2], "student_id": students[2]["id"]},
                    {"modem_id": modem_ids[3], "student_id": None},
                ]
            },
        ],
    }


def add_routes(air: Air) -> None:
    first, second = air.modems[0].config.routes, air.modems[1].config.routes
    first += [
        Route("M", "192.168.2.0 /24", "Station - 2", svlan=22),
        Route("V", "Svlan-1", svlan=1),
    ]
    second += [
        Route("M", "192.168.1.0 /24", "Station - 1", svlan=1),
        Route("V", "Svlan-22", svlan=22),
    ]


async def test_modem_lab_progress_from_launch_to_hundred_percent(
    app: FastAPI, teacher_client: AsyncClient, air: Air
):
    poller: ModemPoller = app.state.modem_poller
    group_id, students = await _make_group(app)
    modem_ids = await register_modems(teacher_client, air)
    await poller.poll_due()  # справочник знает состояние модемов до старта

    response = await teacher_client.post(
        "/api/labs/launches", json=launch_body(group_id, modem_ids, students)
    )
    assert response.status_code == 201, response.text
    launch = response.json()
    assert launch["setup"] == "modems"
    assert launch["link"] == {"medium": "bus", "translation_khz": 0}
    first, second = launch["pairs"]
    assert [m["title"] for m in first["modems"]] == ["Стол 1", "Стол 2"]
    assert [m["student_name"] for m in first["modems"]] == [
        students[0]["name"],
        students[1]["name"],
    ]
    assert second["modems"][1]["student_id"] is None
    assert [member["student_id"] for member in second["members"]] == [students[2]["id"]]

    # Пара 1 уже со связью, но без SVLAN и без сохранения после старта; пара 2 — с нуля.
    # Процент на старте запоминается: модемы пары 1 не сбросили после прошлой группы.
    assert first["progress_percent"] == 85
    assert first["start_percent"] == 85
    assert first["progress"]["link_up"] is True
    assert first["stage"] == "routing"
    assert first["status"] == "monitoring"
    assert second["progress_percent"] == 0
    assert second["start_percent"] == 0
    assert second["stage"] == "profile"
    profile_stage = first["progress"]["stages"][0]
    assert profile_stage["key"] == "profile" and profile_stage["reached_at"] is not None

    # Студенты настроили SVLAN и сохранили конфиг.
    add_routes(air)
    for modem in air.modems[:2]:
        modem.save_config()
    # Настройки фоновый опрос перечитывает раз в 15 с — здесь читаем их сразу.
    await poll_with_config(poller, modem_ids)
    first = (await teacher_client.get(f"/api/labs/launches/{launch['id']}")).json()["pairs"][0]
    assert first["progress_percent"] == 100
    assert first["best_percent"] == 100
    assert first["stage"] == "done"
    assert first["status"] == "completed"
    completed_at = first["completed_at"]
    assert completed_at is not None

    # Потом кто-то выключил передатчик: текущий процент падает, лучший и время 100 % остаются.
    air.modems[0].config.profile(1).tx_on = False
    await poll_with_config(poller, modem_ids)
    first = (await teacher_client.get(f"/api/labs/launches/{launch['id']}")).json()["pairs"][0]
    assert first["progress_percent"] < 100
    assert first["best_percent"] == 100
    assert first["completed_at"] == completed_at
    assert first["modems"][0]["status"]["modulator"]["is_up"] is False


async def test_modem_lab_conflicts_and_validation(
    app: FastAPI, teacher_client: AsyncClient, air: Air
):
    group_id, students = await _make_group(app, student_count=6)
    modem_ids = await register_modems(teacher_client, air)
    body = launch_body(group_id, modem_ids, students)
    assert (await teacher_client.post("/api/labs/launches", json=body)).status_code == 201

    # Модем занят в идущей лабораторной.
    busy = {
        "lab_key": "uhp-scpc-link",
        "group_id": group_id,
        "modem_pairs": [
            {
                "modems": [
                    {"modem_id": modem_ids[0], "student_id": students[4]["id"]},
                    {"modem_id": modem_ids[1], "student_id": students[5]["id"]},
                ]
            }
        ],
    }
    response = await teacher_client.post("/api/labs/launches", json=busy)
    assert response.status_code == 409
    assert "Стол 1" in response.json()["detail"]

    same_modem = {
        "lab_key": "uhp-scpc-link",
        "group_id": group_id,
        "modem_pairs": [
            {
                "modems": [
                    {"modem_id": modem_ids[0], "student_id": students[4]["id"]},
                    {"modem_id": modem_ids[0], "student_id": None},
                ]
            }
        ],
    }
    assert (await teacher_client.post("/api/labs/launches", json=same_modem)).status_code == 422

    no_students = {
        "lab_key": "uhp-scpc-link",
        "group_id": group_id,
        "modem_pairs": [
            {"modems": [{"modem_id": modem_ids[0]}, {"modem_id": modem_ids[1]}]},
        ],
    }
    assert (await teacher_client.post("/api/labs/launches", json=no_students)).status_code == 422

    # Лабораторной с модемами нужны пары модемов, а не пары студентов.
    student_pairs = {
        "lab_key": "uhp-scpc-link",
        "group_id": group_id,
        "pairs": [{"student_ids": [students[4]["id"], students[5]["id"]]}],
    }
    assert (await teacher_client.post("/api/labs/launches", json=student_pairs)).status_code == 400


async def test_student_app_gets_its_modem_and_is_seen(
    app: FastAPI, client: AsyncClient, teacher_client: AsyncClient, air: Air
):
    group_id, students = await _make_group(app)
    modem_ids = await register_modems(teacher_client, air)
    launch = (
        await teacher_client.post(
            "/api/labs/launches", json=launch_body(group_id, modem_ids, students)
        )
    ).json()
    headers = await _student_headers(client, students[0])
    response = await client.get("/api/student/labs/command", headers=headers)
    assert response.status_code == 200, response.text
    command = response.json()
    assert command["action"] == "configure_modem"
    assert command["launch_id"] == launch["id"]
    assert command["pair_position"] == 1
    assert command["next_poll_after_seconds"] == 10
    assert command["modems"] == [
        {
            "title": "Стол 1",
            "web_url": "http://10.0.1.101",
            "student_name": students[0]["name"],
            "is_yours": True,
            "role": None,
        },
        {
            "title": "Стол 2",
            "web_url": "http://10.0.1.102",
            "student_name": students[1]["name"],
            "is_yours": False,
            "role": None,
        },
    ]

    # Студент один ведёт оба модема пары 2 — оба модема его.
    headers = await _student_headers(client, students[2])
    command = (await client.get("/api/student/labs/command", headers=headers)).json()
    assert [modem["is_yours"] for modem in command["modems"]] == [True, True]
    assert command["modems"][1]["student_name"] is None

    launch = (await teacher_client.get(f"/api/labs/launches/{launch['id']}")).json()
    member = launch["pairs"][0]["members"][0]
    assert member["last_seen_at"] is not None


async def test_dama_launch_needs_hub_and_station(
    app: FastAPI, client: AsyncClient, teacher_client: AsyncClient, air: Air
):
    """Преподаватель назначает в паре центр и станцию; пара считается по правилам DAMA."""
    group_id, students = await _make_group(app)
    modem_ids = await register_modems(teacher_client, air)
    await app.state.modem_poller.poll_due()

    def body(roles: tuple[str | None, str | None]) -> dict:
        return {
            "lab_key": "uhp-dama-link",
            "group_id": group_id,
            "modem_pairs": [
                {
                    "modems": [
                        {
                            "modem_id": modem_ids[0],
                            "student_id": students[0]["id"],
                            "role": roles[0],
                        },
                        {
                            "modem_id": modem_ids[1],
                            "student_id": students[1]["id"],
                            "role": roles[1],
                        },
                    ]
                }
            ],
        }

    for roles in ((None, None), ("hub", "hub"), ("station", None)):
        response = await teacher_client.post("/api/labs/launches", json=body(roles))
        assert response.status_code == 400, roles
        assert "центр" in response.json()["detail"]

    # Центр — второй модем пары: роль решает, а не порядок.
    response = await teacher_client.post("/api/labs/launches", json=body(("station", "hub")))
    assert response.status_code == 201, response.text
    pair = response.json()["pairs"][0]
    assert [modem["role"] for modem in pair["modems"]] == ["station", "hub"]
    stages = [stage["key"] for stage in pair["progress"]["stages"]]
    assert stages[:4] == ["profile", "rf", "forward", "return"]
    profile = {item["key"]: item for item in pair["progress"]["stages"][0]["items"]}
    # Модемы эмулятора в режиме SCPC: профиль 1 не DAMA ни у центра, ни у станции.
    assert profile["profile_hub"]["ok"] is False and "Стол 2" in profile["profile_hub"]["title"]
    assert profile["profile_station"]["ok"] is False
    assert pair["progress"]["link_up"] is False

    # Схема «как в прошлый раз» помнит роли.
    layout = (
        await teacher_client.get("/api/labs/modem-layout", params={"group_id": group_id})
    ).json()
    assert [slot["role"] for slot in layout["pairs"][0]["modems"]] == ["station", "hub"]

    # Студент видит, что его модем — станция, а у напарника центр.
    headers = await _student_headers(client, students[0])
    command = (await client.get("/api/student/labs/command", headers=headers)).json()
    assert [modem["role"] for modem in command["modems"]] == ["station", "hub"]
    # В задании — только его модем: станция, приём прямого канала центра.
    (section,) = command["task"]["sections"]
    assert section["title"] == "Модем «Стол 1» — станция, DAMA station"
    assert command["progress_percent"] == pair["progress_percent"]
    assert command["stage_title"] == "Профили DAMA hub и DAMA station запущены"

    # Центру — Return channel с серийным номером станции из справочника (SN «Стол 1»).
    headers = await _student_headers(client, students[1])
    command = (await client.get("/api/student/labs/command", headers=headers)).json()
    (section,) = command["task"]["sections"]
    serial = {p["name"]: p["value"] for p in section["params"]}["Serial number станции"]
    modem = (await teacher_client.get(f"/api/labs/modems/{modem_ids[0]}")).json()
    assert serial == modem["serial_number"][-5:]


async def test_pairs_on_one_bus_must_use_own_frequencies(
    app: FastAPI, teacher_client: AsyncClient, bus_air: Air
):
    poller: ModemPoller = app.state.modem_poller
    group_id, students = await _make_group(app, student_count=6)
    modem_ids = await register_modems(teacher_client, bus_air)
    await poller.poll_due()
    body = {
        "lab_key": "uhp-scpc-link",
        "group_id": group_id,
        "modem_pairs": [
            {
                "modems": [
                    {"modem_id": modem_ids[2 * pair], "student_id": students[2 * pair]["id"]},
                    {
                        "modem_id": modem_ids[2 * pair + 1],
                        "student_id": students[2 * pair + 1]["id"],
                    },
                ]
            }
            for pair in range(3)
        ],
        "link": {"medium": "bus"},
    }
    response = await teacher_client.post("/api/labs/launches", json=body)
    assert response.status_code == 201, response.text
    launch = response.json()
    assert [pair["start_percent"] for pair in launch["pairs"]] == [85, 85, 0]
    assert all(pair["progress"]["link_up"] for pair in launch["pairs"][:2])

    # Пара 3 настроилась на частоты пары 1 из примера пособия: на шине это помеха обеим.
    configure_ready_pair(bus_air.modems[4], bus_air.modems[5], bus_air)
    await poll_with_config(poller, modem_ids)
    launch = (await teacher_client.get(f"/api/labs/launches/{launch['id']}")).json()
    first, second, third = launch["pairs"]

    def plan(pair: dict) -> dict[str, dict]:
        stage = next(s for s in pair["progress"]["stages"] if s["key"] == "plan")
        return {item["key"]: item for item in stage["items"]}

    assert plan(first)["free_ab"]["ok"] is False
    assert "(пара 3)" in plan(first)["free_ab"]["hint"]
    assert plan(third)["free_ab"]["ok"] is False
    assert "(пара 1)" in plan(third)["free_ab"]["hint"]
    assert first["progress"]["link_up"] is False
    # Пара 2 на своих частотах: ей пара 3 не мешает.
    assert all(item["ok"] for item in plan(second).values())
    assert second["progress"]["link_up"] is True


async def test_layout_of_previous_launch(app: FastAPI, teacher_client: AsyncClient, air: Air):
    group_id, students = await _make_group(app)
    empty = (
        await teacher_client.get("/api/labs/modem-layout", params={"group_id": group_id})
    ).json()
    assert empty["pairs"] == [] and empty["source_launch_id"] is None

    modem_ids = await register_modems(teacher_client, air)
    body = launch_body(group_id, modem_ids, students) | {"link": {"translation_khz": 2_325_000}}
    launch = (await teacher_client.post("/api/labs/launches", json=body)).json()
    await teacher_client.post(f"/api/labs/launches/{launch['id']}/close")

    layout = (
        await teacher_client.get("/api/labs/modem-layout", params={"group_id": group_id})
    ).json()
    assert layout["same_group"] is True
    # Клиент передал только сдвиг: ненулевой сдвиг бывает только у спутника.
    assert layout["link"] == {"medium": "satellite", "translation_khz": 2_325_000}
    assert layout["pairs"][0]["modems"] == [
        {"modem_id": modem_ids[0], "student_id": students[0]["id"], "role": None},
        {"modem_id": modem_ids[1], "student_id": students[1]["id"], "role": None},
    ]

    # Для другой группы — только пары модемов, без чужих студентов.
    async with app.state.sessionmaker() as db:
        from heimdall_server.models import Group

        other = Group(name="335")
        db.add(other)
        await db.commit()
        other_id = other.id
    layout = (
        await teacher_client.get("/api/labs/modem-layout", params={"group_id": other_id})
    ).json()
    assert layout["same_group"] is False
    assert all(slot["student_id"] is None for pair in layout["pairs"] for slot in pair["modems"])


async def test_grades_go_to_journal_and_are_replaced_on_regrade(
    app: FastAPI, teacher_client: AsyncClient, air: Air
):
    poller: ModemPoller = app.state.modem_poller
    group_id, students = await _make_group(app, student_count=4)
    modem_ids = await register_modems(teacher_client, air)
    await poller.poll_due()
    launch = (
        await teacher_client.post(
            "/api/labs/launches", json=launch_body(group_id, modem_ids, students)
        )
    ).json()
    first, second = launch["pairs"]
    # Пара 1 со связью, но без SVLAN и сохранения — 85 %, пара 2 с нуля.
    assert first["suggested_grade"] == 4
    assert second["suggested_grade"] == 2
    assert all(member["grade"] is None for member in first["members"])
    # У каждого студента свой процент — по проверкам его модема. В паре 1 оба сделали одно и
    # то же; в паре 2 один студент ведёт оба модема — его процент равен проценту пары.
    assert [m["progress_percent"] for m in first["members"]] == [85, 85]
    assert [m["suggested_grade"] for m in first["members"]] == [4, 4]
    assert [m["progress_percent"] for m in second["members"]] == [second["progress_percent"]]

    url = f"/api/labs/launches/{launch['id']}/grades"
    body = {
        "grades": [
            {"student_id": students[0]["id"], "value": 4},
            {"student_id": students[1]["id"], "value": 5},
        ]
    }
    response = await teacher_client.post(url, json=body)
    assert response.status_code == 200, response.text
    assert [m["grade"] for m in response.json()["pairs"][0]["members"]] == [4, 5]

    grades = (await teacher_client.get(f"/api/students/{students[0]['id']}/grades")).json()
    assert len(grades) == 1
    assert grades[0]["value"] == 4
    assert grades[0]["source_type"] == "lab"
    assert grades[0]["source_id"] == launch["id"]
    assert grades[0]["title"] == "Связь SCPC «точка-точка» между модемами UHP-20X"
    assert grades[0]["comment"] == "Пара 1: выполнено 85 %, лично — 85 %"

    # Повторная оценка заменяет прежнюю, а не добавляет вторую.
    regrade = {"grades": [{"student_id": students[0]["id"], "value": 3}]}
    assert (await teacher_client.post(url, json=regrade)).status_code == 200
    grades = (await teacher_client.get(f"/api/students/{students[0]['id']}/grades")).json()
    assert [grade["value"] for grade in grades] == [3]

    # Студент не из этого запуска, повтор студента, оценка вне 2–5.
    stranger = {"grades": [{"student_id": students[3]["id"], "value": 5}]}
    assert (await teacher_client.post(url, json=stranger)).status_code == 400
    twice = {"grades": [{"student_id": students[0]["id"], "value": 5}] * 2}
    assert (await teacher_client.post(url, json=twice)).status_code == 422
    out_of_range = {"grades": [{"student_id": students[0]["id"], "value": 6}]}
    assert (await teacher_client.post(url, json=out_of_range)).status_code == 422
    assert (
        await teacher_client.post("/api/labs/launches/999999/grades", json=regrade)
    ).status_code == 404


async def test_r448tn_launch_needs_station1_and_station2(
    app: FastAPI, client: AsyncClient, teacher_client: AsyncClient, air: Air
):
    """Р-448ТН: преподаватель назначает в паре станции № 1 и № 2, по ним — задание и проверки."""
    group_id, students = await _make_group(app)
    modem_ids = await register_modems(teacher_client, air)
    await app.state.modem_poller.poll_due()

    def body(roles: tuple[str | None, str | None], lab_key: str = "r448tn-c-band") -> dict:
        return {
            "lab_key": lab_key,
            "group_id": group_id,
            "modem_pairs": [
                {
                    "modems": [
                        {
                            "modem_id": modem_ids[index],
                            "student_id": students[index]["id"],
                            "role": role,
                        }
                        for index, role in enumerate(roles)
                    ]
                }
            ],
        }

    catalog = (
        await teacher_client.get("/api/labs/catalog", params={"discipline": "skrrss"})
    ).json()
    lab = next(item for item in catalog if item["key"] == "r448tn-c-band")
    assert lab["topology"] == "r448tn" and lab["setup"] == "modems"

    for roles in ((None, None), ("station1", "station1"), ("hub", "station"), ("station1", None)):
        response = await teacher_client.post("/api/labs/launches", json=body(roles))
        assert response.status_code == 400, roles
        assert "станция № 1" in response.json()["detail"]
    # Роли станций Р-448ТН не подходят DAMA.
    response = await teacher_client.post(
        "/api/labs/launches", json=body(("station1", "station2"), "uhp-dama-link")
    )
    assert response.status_code == 400
    response = await teacher_client.post("/api/labs/launches", json=body(("station1", "nobody")))
    assert response.status_code == 422

    # Станция № 1 — второй модем пары: роль решает, а не порядок.
    response = await teacher_client.post("/api/labs/launches", json=body(("station2", "station1")))
    assert response.status_code == 201, response.text
    pair = response.json()["pairs"][0]
    assert [modem["role"] for modem in pair["modems"]] == ["station2", "station1"]
    # Частотный план по умолчанию — № 1.
    assert pair["frequency_plan"] == 1
    stages = pair["progress"]["stages"]
    assert [stage["key"] for stage in stages] == ["site", "profile", "link", "level", "routing"]
    site = {item["key"]: item for item in stages[0]["items"]}
    # Проверки станции № 1 (роль a) — о модеме «Стол 2».
    assert "Стол 2" in site["tx_lo_a"]["title"] and site["tx_lo_a"]["owners"] == ["a"]
    assert "Стол 1" in site["tx_lo_b"]["title"]
    # Модемы эмулятора — не по заданию Р-448ТН: Transmit LO другой.
    assert site["tx_lo_a"]["ok"] is False
    assert pair["progress_percent"] < 100

    # Схема «как в прошлый раз» помнит роли.
    layout = (
        await teacher_client.get("/api/labs/modem-layout", params={"group_id": group_id})
    ).json()
    assert [slot["role"] for slot in layout["pairs"][0]["modems"]] == ["station2", "station1"]
    assert layout["pairs"][0]["frequency_plan"] == 1

    # Студент на первом модеме — станция № 2: в задании только она, с её частотами и адресами.
    headers = await _student_headers(client, students[0])
    command = (await client.get("/api/student/labs/command", headers=headers)).json()
    assert [modem["role"] for modem in command["modems"]] == ["station2", "station1"]
    (section,) = command["task"]["sections"]
    assert section["title"] == "Модем «Стол 1» — станция № 2"
    values = {p["name"]: p["value"] for p in section["params"]}
    assert values["Частота приёма (RX)"] == "3 788 238 кГц"
    assert values["IP address модема"] == "192.168.34.1 /24"
    assert command["stage_title"] == "Site setup: тракты С-диапазона"


PLAN_2 = {
    "station1": {
        "rx_khz": 3_786_366,
        "tx_khz": 6_114_762,
        "ip_address": "192.168.7.1",
        "svlan": 7,
        "pc_address": "192.168.7.207",
    },
    "station2": {
        "rx_khz": 3_785_238,
        "tx_khz": 6_113_634,
        "ip_address": "192.168.8.1",
        "svlan": 8,
        "pc_address": "192.168.8.208",
    },
}


async def test_frequency_plans_crud(teacher_client: AsyncClient):
    """По умолчанию у РМ один план — № 1; планы с № 2 создаёт, меняет и удаляет преподаватель."""

    async def numbers(key: str, field: str) -> list[int]:
        catalog = (await teacher_client.get("/api/labs/catalog")).json()
        return [plan["number"] for plan in next(i for i in catalog if i["key"] == key)[field]]

    assert await numbers("r448tn-c-band", "frequency_plans") == [1]
    assert await numbers("rm2", "rm2_plans") == [1]
    assert await numbers("rm3", "rm3_plans") == [1]

    create = {"lab_key": "r448tn-c-band", "assignment": PLAN_2}
    response = await teacher_client.post("/api/labs/frequency-plans", json=create)
    assert response.status_code == 201, response.text
    assert response.json() == {"number": 2}
    response = await teacher_client.post("/api/labs/frequency-plans", json=create)
    assert response.json() == {"number": 3}
    assert await numbers("r448tn-c-band", "frequency_plans") == [1, 2, 3]
    # Планы у каждого РМ свои.
    assert await numbers("rm2", "rm2_plans") == [1]

    # Значения проверяются по РМ: ПК не в сети своего модема.
    bad = {**PLAN_2, "station1": {**PLAN_2["station1"], "pc_address": "192.168.99.5"}}
    response = await teacher_client.post(
        "/api/labs/frequency-plans", json={"lab_key": "r448tn-c-band", "assignment": bad}
    )
    assert response.status_code == 400 and "не в сети модема" in response.json()["detail"]
    # Задание РМ № 1 не подходит РМ № 2.
    response = await teacher_client.post(
        "/api/labs/frequency-plans", json={"lab_key": "rm2", "assignment": PLAN_2}
    )
    assert response.status_code == 400

    changed = {**PLAN_2, "station1": {**PLAN_2["station1"], "tx_khz": 6_115_000}}
    response = await teacher_client.put(
        "/api/labs/frequency-plans/r448tn-c-band/3", json={"assignment": changed}
    )
    assert response.status_code == 204, response.text
    catalog = (await teacher_client.get("/api/labs/catalog")).json()
    plans = next(i for i in catalog if i["key"] == "r448tn-c-band")["frequency_plans"]
    assert plans[2]["station1"]["tx_khz"] == 6_115_000

    # План № 1 по умолчанию не меняется и не удаляется.
    response = await teacher_client.put(
        "/api/labs/frequency-plans/r448tn-c-band/1", json={"assignment": changed}
    )
    assert response.status_code == 400
    assert (
        await teacher_client.delete("/api/labs/frequency-plans/r448tn-c-band/1")
    ).status_code == 400
    assert (
        await teacher_client.delete("/api/labs/frequency-plans/r448tn-c-band/2")
    ).status_code == 204
    assert (
        await teacher_client.delete("/api/labs/frequency-plans/r448tn-c-band/2")
    ).status_code == 404
    assert await numbers("r448tn-c-band", "frequency_plans") == [1, 3]
    # Следующий номер — после последнего.
    response = await teacher_client.post("/api/labs/frequency-plans", json=create)
    assert response.json() == {"number": 4}


async def test_r448tn_frequency_plan_per_pair(
    app: FastAPI, client: AsyncClient, teacher_client: AsyncClient, air: Air
):
    """Несколько РМ № 1 на одном сумматоре: у пары свой частотный план, его видит студент."""
    group_id, students = await _make_group(app)
    modem_ids = await register_modems(teacher_client, air)
    await app.state.modem_poller.poll_due()

    for _ in range(2):
        response = await teacher_client.post(
            "/api/labs/frequency-plans", json={"lab_key": "r448tn-c-band", "assignment": PLAN_2}
        )
        assert response.status_code == 201, response.text
    catalog = (
        await teacher_client.get("/api/labs/catalog", params={"discipline": "skrrss"})
    ).json()
    plans = next(item for item in catalog if item["key"] == "r448tn-c-band")["frequency_plans"]
    assert [plan["number"] for plan in plans] == [1, 2, 3]
    assert plans[0] == {
        "number": 1,
        "station1": {
            "rx_khz": 3_789_366,
            "tx_khz": 6_111_762,
            "ip_address": "192.168.29.1",
            "svlan": 29,
            "pc_address": "192.168.29.229",
        },
        "station2": {
            "rx_khz": 3_788_238,
            "tx_khz": 6_110_634,
            "ip_address": "192.168.34.1",
            "svlan": 34,
            "pc_address": "192.168.34.234",
        },
    }
    assert plans[1] == {"number": 2, **PLAN_2}

    def body(plans: tuple[int | None, int | None], assignment: dict | None = None) -> dict:
        return {
            "lab_key": "r448tn-c-band",
            "group_id": group_id,
            "modem_pairs": [
                {
                    "frequency_plan": plan,
                    # Правки преподавателя — у первой пары.
                    "assignment": assignment if i == 0 else None,
                    "modems": [
                        {
                            "modem_id": modem_ids[2 * i],
                            "student_id": students[2 * i]["id"],
                            "role": "station1",
                        },
                        {
                            "modem_id": modem_ids[2 * i + 1],
                            "student_id": students[2 * i + 1]["id"],
                            "role": "station2",
                        },
                    ],
                }
                for i, plan in enumerate(plans)
            ],
        }

    # Плана № 7 нет.
    assert (
        await teacher_client.post("/api/labs/launches", json=body((7, None)))
    ).status_code == 400
    # Ручной ввод проверяется: ПК не в сети своего модема.
    bad = {key: value for key, value in plans[0].items() if key != "number"}
    bad = {**bad, "station1": {**bad["station1"], "pc_address": "192.168.99.5"}}
    assert (
        await teacher_client.post("/api/labs/launches", json=body((3, None), bad))
    ).status_code == 422

    edited = {key: value for key, value in plans[2].items() if key != "number"}
    edited = {
        **edited,
        "station1": {
            **edited["station1"],
            "tx_khz": 6_111_178,
            "ip_address": "192.168.9.1",
            "svlan": 9,
            "pc_address": "192.168.9.209",
        },
    }
    response = await teacher_client.post("/api/labs/launches", json=body((3, 2), edited))
    assert response.status_code == 201, response.text
    pairs = response.json()["pairs"]
    assert [pair["frequency_plan"] for pair in pairs] == [3, 2]
    # Значения первой пары — как ввёл преподаватель, у второй подставлены из её плана.
    assert pairs[0]["assignment"]["station1"]["ip_address"] == "192.168.9.1"
    assert pairs[0]["plan_edited"] is True
    assert pairs[1]["assignment"]["station1"]["ip_address"] == "192.168.7.1"
    assert pairs[1]["plan_edited"] is False
    layout = (
        await teacher_client.get("/api/labs/modem-layout", params={"group_id": group_id})
    ).json()
    assert layout["pairs"][0]["assignment"]["station1"]["tx_khz"] == 6_111_178

    # Студент видит значения, заданные его паре, и проверка идёт по ним.
    headers = await _student_headers(client, students[0])
    command = (await client.get("/api/student/labs/command", headers=headers)).json()
    assert "частотный план" not in command["task"]["goal"]
    (section,) = command["task"]["sections"]
    values = {p["name"]: p["value"] for p in section["params"]}
    assert values["Частота передачи (TX)"] == "6 111 178 кГц"
    assert values["IP address модема"] == "192.168.9.1 /24"
    assert values["ПК обучающегося"] == "192.168.9.209 /24, шлюз 192.168.9.1"
    routing = next(s for s in pairs[0]["progress"]["stages"] if s["key"] == "routing")
    titles = {item["key"]: item["title"] for item in routing["items"]}
    assert "192.168.9.1" in titles["ip_a"]
    assert "192.168.9.0" in titles["txmap_b"]

    headers = await _student_headers(client, students[3])
    command = (await client.get("/api/student/labs/command", headers=headers)).json()
    assert "частотный план № 2" in command["task"]["goal"]
    (section,) = command["task"]["sections"]
    values = {p["name"]: p["value"] for p in section["params"]}
    assert values["Частота приёма (RX)"] == "3 785 238 кГц"
    assert values["Частота передачи (TX)"] == "6 113 634 кГц"

    # Правка и удаление плана не меняют уже запущенные пары: задание хранится в паре.
    await teacher_client.delete("/api/labs/frequency-plans/r448tn-c-band/2")
    command = (await client.get("/api/student/labs/command", headers=headers)).json()
    values = {p["name"]: p["value"] for p in command["task"]["sections"][0]["params"]}
    assert values["Частота передачи (TX)"] == "6 113 634 кГц"
