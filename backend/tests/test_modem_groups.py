"""Модемы аудитории (миграция 0029) и сборка их в пары и группы по рабочим местам."""

import asyncio
import importlib.util
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType

import pytest
from alembic import command
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select, text

from heimdall_server.migrate import alembic_config
from heimdall_server.models import LabModem, LabPairModem
from heimdall_server.services.modem_groups import (
    ClassroomPlace,
    ModemEntry,
    classroom_place,
    suggest_groups,
)
from heimdall_server.services.rm2_progress import ROLES as RM2_ROLES
from heimdall_server.services.rm3_progress import ROLES as RM3_ROLES
from heimdall_server.services.rm3_progress import roles_of as rm3_roles_of

MIGRATION = (
    Path(__file__).parents[1] / "heimdall_server/migrations/versions/0029_classroom_modems.py"
)


RENAME_MIGRATION = MIGRATION.with_name("0036_classroom_modem_role_titles.py")


def _load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _migration() -> ModuleType:
    return _load(MIGRATION, "classroom_modems_0029")


CLASSROOM: tuple[tuple[str, str], ...] = _migration().CLASSROOM_MODEMS
# Названия после 0036: роли РМ № 2 и РМ № 3 как в веб-интерфейсе модема.
_RENAMES = {
    (address, old): new
    for address, old, new in _load(RENAME_MIGRATION, "classroom_titles_0036").RENAMES
}
RENAMED: tuple[tuple[str, str], ...] = tuple(
    (_RENAMES.get((address, title), title), address) for title, address in CLASSROOM
)
RM2 = [role.key for role in RM2_ROLES]
RM3 = [role.key for role in RM3_ROLES]


def _classroom() -> list[ModemEntry]:
    """Модемы аудитории в порядке справочника, id — последний октет адреса."""
    return [
        ModemEntry(id=int(address.rsplit(".", 1)[1]), title=title) for title, address in CLASSROOM
    ]


# --- названия ------------------------------------------------------------------------------------


def test_classroom_modems_follow_the_room_layout():
    assert [address for _, address in CLASSROOM] == [
        f"10.10.10.{last}" for last in (101, 102, 103, 104, 105, 110, 106, 107, 108, 109)
    ]
    titles = [title for title, _ in CLASSROOM]
    assert len(set(titles)) == len(titles)
    assert all(len(title) <= 60 for title in titles)
    places = [classroom_place(title) for title in titles]
    assert places == [
        ClassroomPlace(1, "station1"),
        ClassroomPlace(1, "station2"),
        ClassroomPlace(2, "rm2_station1"),
        ClassroomPlace(2, "rm2_station2"),
        ClassroomPlace(2, "rm2_hub"),
        ClassroomPlace(2, "rm2_inroute"),
        ClassroomPlace(3, "rm3_station1"),
        ClassroomPlace(3, "rm3_station2"),
        ClassroomPlace(3, "rm3_station3"),
        ClassroomPlace(3, "rm3_hub"),
    ]


def test_renamed_classroom_modems_keep_their_roles():
    assert RENAMED != CLASSROOM
    assert [title for title, _ in RENAMED if title.startswith("РМ № 2")] == [
        "РМ № 2 · DAMA Station № 1",
        "РМ № 2 · DAMA Station № 2",
        "РМ № 2 · DAMA Hub",
        "РМ № 2 · DAMA Inroute",
    ]
    assert [classroom_place(title) for title, _ in RENAMED] == [
        classroom_place(title) for title, _ in CLASSROOM
    ]


@pytest.mark.parametrize(
    ("title", "place"),
    [
        ("рм2 центр", ClassroomPlace(2, "rm2_hub")),
        ("РМ № 2 — Inroute (запасной)", ClassroomPlace(2, "rm2_inroute")),
        ("РМ №3, hub", ClassroomPlace(3, "rm3_hub")),
        ("РМ № 3 · станция 2", ClassroomPlace(3, "rm3_station2")),
        ("РМ № 3 · станция № 4", ClassroomPlace(3, None)),
        ("РМ № 1 · центр", ClassroomPlace(1, None)),
        ("РМ № 2 · DAMA Station № 2", ClassroomPlace(2, "rm2_station2")),
        ("РМ № 3 · Star Station № 3", ClassroomPlace(3, "rm3_station3")),
        ("РМ № 3 · HUB", ClassroomPlace(3, "rm3_hub")),
        ("РМ № 2", ClassroomPlace(2, None)),
        ("Стол 1", None),
    ],
)
def test_classroom_place_reads_workplace_and_role_from_title(
    title: str, place: ClassroomPlace | None
):
    assert classroom_place(title) == place


# --- группы --------------------------------------------------------------------------------------


def test_groups_of_four_skip_point_to_point_and_put_modems_on_their_roles():
    modems = _classroom()
    # РМ № 2: центр .105, inroute .110 (по адресу последний, но роль inroute), станции .103, .104.
    assert suggest_groups(modems, 4, RM2) == [[105, 110, 103, 104], [109, 106, 107, 108]]
    # РМ № 3: центр .109 и станции .106–.108; группа РМ № 2 — центр первым, остальные по порядку.
    groups = suggest_groups(modems, 4, RM3)
    assert groups == [[105, 103, 104, 110], [109, 106, 107, 108]]
    assert [role.key for role in rm3_roles_of(RM3)] == RM3


def test_pairs_keep_point_to_point_together():
    modems = _classroom()
    assert suggest_groups(modems, 2, ["station1", "station2"]) == [
        [101, 102],
        [103, 104],
        [105, 110],
        [106, 107],
        [108, 109],
    ]
    # Станции Р-448ТН встают на свои места, даже если в справочнике идут наоборот.
    swapped = [ModemEntry(2, "РМ № 1 · станция № 2"), ModemEntry(1, "РМ № 1 · станция № 1")]
    assert suggest_groups(swapped, 2, ["station1", "station2"]) == [[1, 2]]
    assert suggest_groups(swapped, 2, ["hub", "station"]) == [[2, 1]]


def test_roles_are_matched_regardless_of_catalog_order():
    shuffled = [
        ModemEntry(1, "РМ № 2 · inroute"),
        ModemEntry(2, "РМ № 2 · станция № 2"),
        ModemEntry(3, "РМ № 2 · центр"),
        ModemEntry(4, "РМ № 2 · станция № 1"),
    ]
    assert suggest_groups(shuffled, 4, RM2) == [[3, 1, 4, 2]]


def test_unknown_titles_are_grouped_in_catalog_order_and_incomplete_groups_dropped():
    modems = [
        ModemEntry(1, "Стол 1"),
        ModemEntry(2, "РМ № 1 · станция № 1"),
        ModemEntry(3, "Стол 2"),
        ModemEntry(4, "Стол 3"),
        ModemEntry(5, "РМ № 2 · центр"),
    ]
    assert suggest_groups(modems, 2, ["station1", "station2"]) == [[1, 3]]
    assert suggest_groups(modems, 4, RM2) == []


async def test_modem_groups_endpoint(teacher_client: AsyncClient):
    ids = {}
    for title, address in CLASSROOM:
        response = await teacher_client.post(
            "/api/labs/modems", json={"title": title, "address": address}
        )
        assert response.status_code == 201, response.text
        ids[address.rsplit(".", 1)[1]] = response.json()["id"]

    def by_address(groups: list[list[int]]) -> list[list[str]]:
        names = {modem_id: last for last, modem_id in ids.items()}
        return [[names[modem_id] for modem_id in group] for group in groups]

    rm2 = await teacher_client.get("/api/labs/modem-groups", params={"lab_key": "rm2"})
    assert rm2.status_code == 200
    assert by_address(rm2.json()) == [["105", "110", "103", "104"], ["109", "106", "107", "108"]]
    rm1 = await teacher_client.get("/api/labs/modem-groups", params={"lab_key": "r448tn-c-band"})
    assert by_address(rm1.json())[0] == ["101", "102"]
    missing = await teacher_client.get("/api/labs/modem-groups", params={"lab_key": "нет"})
    assert missing.status_code == 404


async def test_modem_groups_require_teacher(client: AsyncClient):
    response = await client.get("/api/labs/modem-groups", params={"lab_key": "rm2"})
    assert response.status_code == 401


# --- миграция 0029 -------------------------------------------------------------------------------


async def _migrate(database_url: str, action: str, revision: str) -> None:
    await asyncio.to_thread(getattr(command, action), alembic_config(database_url), revision)


async def _modems(app: FastAPI) -> list[tuple[int, str, str]]:
    async with app.state.sessionmaker() as db:
        rows = await db.execute(
            select(LabModem.id, LabModem.title, LabModem.address).order_by(LabModem.id)
        )
        return [tuple(row) for row in rows]  # type: ignore[misc]


async def test_migration_replaces_old_modems_and_keeps_history(
    app: FastAPI, teacher_client: AsyncClient, database_url: str
):
    await _migrate(database_url, "downgrade", "0028")
    now = datetime.now(UTC)
    async with app.state.engine.begin() as conn:
        modem = await conn.scalar(
            text(
                "INSERT INTO lab_modems (title, address, wrong_device) "
                "VALUES ('Стол 1', '10.215.17.101', false) RETURNING id"
            )
        )
        group = await conn.scalar(text("INSERT INTO groups (name) VALUES ('332') RETURNING id"))
        launch = await conn.scalar(
            text(
                "INSERT INTO lab_launches (lab_key, group_id, status, started_at) "
                "VALUES ('r448tn-c-band', :group, 'active', :now) RETURNING id"
            ),
            {"group": group, "now": now},
        )
        pair = await conn.scalar(
            text(
                "INSERT INTO lab_pairs (launch_id, position, status, stage) "
                "VALUES (:launch, 1, 'waiting', 'waiting_for_client') RETURNING id"
            ),
            {"launch": launch},
        )
        await conn.execute(
            text(
                "INSERT INTO lab_pair_modems (pair_id, position, modem_id, modem_title, role) "
                "VALUES (:pair, 1, :modem, 'Стол 1', 'station1')"
            ),
            {"pair": pair, "modem": modem},
        )

    await _migrate(database_url, "upgrade", "head")
    modems = await _modems(app)
    assert [(title, address) for _, title, address in modems] == list(RENAMED)
    async with app.state.sessionmaker() as db:
        slot = await db.scalar(select(LabPairModem))
        assert slot is not None and slot.modem_id is None and slot.modem_title == "Стол 1"
    # Занятие со старым модемом открывается: модем без адреса, но с прежним названием.
    response = await teacher_client.get(f"/api/labs/launches/{launch}")
    assert response.status_code == 200, response.text
    assert "Стол 1" in response.text

    # Повторный прогон 0029 ничего не меняет: те же записи и те же id. Проверяется до 0036, которая
    # переименовывает модемы РМ № 2 и РМ № 3.
    await _migrate(database_url, "downgrade", "0035")
    before = await _modems(app)
    assert [(title, address) for _, title, address in before] == list(CLASSROOM)
    assert [modem_id for modem_id, _, _ in before] == [modem_id for modem_id, _, _ in modems]
    async with app.state.engine.begin() as conn:
        await conn.run_sync(_migration()._replace_modems)
    assert await _modems(app) == before
    await _migrate(database_url, "upgrade", "head")
    assert await _modems(app) == modems

    # Откат убирает только свои модемы.
    async with app.state.engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO lab_modems (title, address, wrong_device) VALUES ('Свой', 'x', false)"
            )
        )
    await _migrate(database_url, "downgrade", "0028")
    assert [(title, address) for _, title, address in await _modems(app)] == [("Свой", "x")]
    await _migrate(database_url, "upgrade", "head")
    assert [(title, address) for _, title, address in await _modems(app)] == list(RENAMED)


async def test_rename_migration_skips_modems_renamed_by_teacher(app: FastAPI, database_url: str):
    # Тесты чистят таблицы: модемы аудитории заводит заново 0029.
    await _migrate(database_url, "downgrade", "0028")
    await _migrate(database_url, "upgrade", "0035")
    async with app.state.engine.begin() as conn:
        await conn.execute(
            text("UPDATE lab_modems SET title = 'Мой центр' WHERE address = '10.10.10.109'")
        )
    await _migrate(database_url, "upgrade", "head")
    titles = {address: title for _, title, address in await _modems(app)}
    assert titles["10.10.10.105"] == "РМ № 2 · DAMA Hub"
    assert titles["10.10.10.109"] == "Мой центр"
    assert titles["10.10.10.101"] == "РМ № 1 · станция № 1"

    await _migrate(database_url, "downgrade", "0035")
    titles = {address: title for _, title, address in await _modems(app)}
    assert titles["10.10.10.105"] == "РМ № 2 · центр"
    await _migrate(database_url, "upgrade", "head")
