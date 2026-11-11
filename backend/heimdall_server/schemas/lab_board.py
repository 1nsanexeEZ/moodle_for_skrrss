"""Борда идущих практических занятий: сжатый срез всех активных запусков разом.

Полное состояние запуска (проверки по пунктам, задания, снимки модемов) — в LabLaunchOut на
странице занятия. Здесь только то, что преподаватель смотрит на общем экране.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from heimdall_server.disciplines import Discipline
from heimdall_server.schemas.labs import LabKey, LabSetup, ModemRole
from heimdall_server.schemas.modems import ModemState
from heimdall_server.services.modem_checks import LinkState


class LabBoardStageOut(BaseModel):
    key: str
    title: str
    passed: int
    total: int


class LabBoardMemberOut(BaseModel):
    student_id: int
    short_name: str  # «Иванов И.И.»
    is_online: bool
    progress_percent: int = 0


class LabBoardModemOut(BaseModel):
    position: int
    title: str
    role: ModemRole | None = None
    state: ModemState
    student_name: str | None  # «Иванов И.И.»; None — модем ведёт напарник
    device_name: str | None = None
    # Почему модем не на связи: текст последней ошибки опроса или «удалён из справочника».
    error: str | None = None


class LabBoardPairOut(BaseModel):
    id: int
    position: int
    status: Literal["waiting", "monitoring", "completed"]
    stage: str
    # Подпись этапа у занятий с модемами; у занятий с клиентом подпись берёт кабинет по stage.
    stage_title: str | None = None
    stages: list[LabBoardStageOut] = []
    percent: int = 0
    best_percent: int = 0
    start_percent: int = 0
    completed_at: datetime | None = None
    link_state: LinkState | None = None
    jammed: bool = False  # частоту приёма занимает чужая несущая
    frequency_plan: int | None = None
    members: list[LabBoardMemberOut]
    modems: list[LabBoardModemOut] = []


class LabBoardLaunchOut(BaseModel):
    id: int
    lab_key: LabKey
    lab_title: str
    discipline: Discipline
    group_name: str
    started_at: datetime
    setup: LabSetup
    pairs: list[LabBoardPairOut]


class LabBoardOut(BaseModel):
    # Время сервера: «сколько идёт занятие» считается от него, а не от часов браузера.
    now: datetime
    launches: list[LabBoardLaunchOut]
