import json
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator

from heimdall_server.disciplines import Discipline
from heimdall_server.schemas.materials import StudentMaterialOut
from heimdall_server.schemas.modems import ModemState
from heimdall_server.schemas.students import GradeValue
from heimdall_server.services.modem_checks import MemberTodo
from heimdall_server.services.r448tn_progress import PairAssignment
from heimdall_server.services.rm2_progress import Rm2Assignment
from heimdall_server.services.rm3_progress import Rm3Assignment
from heimdall_server.services.scpc_progress import LinkMedium, PairProgress
from heimdall_server.uhp.models import UhpStatus

LabKey = Literal[
    "uhp-dama-link",
    "uhp-scpc-link",
    "r448tn-c-band",
    "uhp-20x-link-setup",
    "uhp-200-link-setup",
    "radio-net-basic",
    "rm2",
    "rm3",
]
# Как устроена пара модемов: scpc — два равных модема «точка-точка»; dama — центр (DAMA hub)
# и станция (DAMA station), роли выбирает преподаватель; r448tn — станции № 1 и № 2 Р-448ТН с
# заданными в задании частотами и адресами, номер станции тоже выбирает преподаватель; p2mp — РМ № 2
# «точка-многоточка», группа из 4 модемов (состав — services/rm2_progress.ROLES); star — РМ № 3
# «звезда», центр и три станции (services/rm3_progress.ROLES).
LabTopology = Literal["scpc", "dama", "r448tn", "p2mp", "star"]
ModemRole = Literal[
    "hub",
    "station",
    "station1",
    "station2",
    "rm2_hub",
    "rm2_inroute",
    "rm2_station1",
    "rm2_station2",
    "rm3_hub",
    "rm3_station1",
    "rm3_station2",
    "rm3_station3",
]
# collect_observation — клиент читает устройство и шлёт отчёт; operate_station — эмулятор
# радиостанции; configure_modem — студент настраивает модем сам, сервер опрашивает его.
CommandAction = Literal["collect_observation", "operate_station", "configure_modem"]
# students — пары студентов с клиентом в приложении; modems — студенты работают на модемах из
# справочника, сервер сам опрашивает модемы и считает процент выполнения.
LabSetup = Literal["students", "modems"]
# Сколько подсказок видит обучающийся на запуске РМ (services/hint_modes).
HintMode = Literal["training", "basic", "control"]
RadioMode = Literal["AM", "FM", "USB", "LSB", "CW"]
FrequencyKhz = Annotated[int, Field(ge=1, le=300_000)]
StudentName = Annotated[str, StringConstraints(max_length=302)]


class LabCatalogItem(BaseModel):
    key: LabKey
    discipline: Discipline
    title: str
    description: str
    equipment: str
    # planned — заготовка: карточка есть в каталоге, запустить пока нельзя.
    integration_status: Literal["simulator", "read_only", "server_polling", "planned"]
    team_size: Annotated[int, Field(ge=2, le=8)]
    command_action: CommandAction
    setup: LabSetup = "students"
    topology: LabTopology | None = None


class AdmissionTestOut(BaseModel):
    """Тест-допуск к рабочему месту."""

    id: int
    title: str
    status: Literal["draft", "published", "archived"]


class FrequencyPlanOut(PairAssignment):
    """Частотный план РМ № 1: значения, которые подставляются в задание пары. № 1 — по умолчанию,
    остальные создал преподаватель."""

    number: int


class Rm2PlanOut(Rm2Assignment):
    """Частотный план РМ № 2: значения, которые подставляются в задание группы."""

    number: int


class Rm3PlanOut(Rm3Assignment):
    """Частотный план РМ № 3: значения, которые подставляются в задание группы."""

    number: int


class FrequencyPlanCreate(BaseModel):
    """Новый частотный план РМ. Значения — задание пары или группы этого РМ (PairAssignment,
    Rm2Assignment или Rm3Assignment), сервер проверяет их по топологии РМ."""

    lab_key: LabKey
    assignment: dict[str, Any]


class FrequencyPlanUpdate(BaseModel):
    assignment: dict[str, Any]


class FrequencyPlanCreated(BaseModel):
    number: int


class LabCatalogEntryOut(LabCatalogItem):
    # Тесты-допуски: студент приступает к занятию, только сдав один из них на 3 и выше.
    # Пустой список — допуск не требуется.
    admission_tests: list[AdmissionTestOut]
    # Частотные планы на выбор (РМ № 1): № 1 по умолчанию, затем созданные преподавателем; у
    # остальных занятий пусто.
    frequency_plans: list[FrequencyPlanOut]
    # То же для РМ № 2.
    rm2_plans: list[Rm2PlanOut]
    # То же для РМ № 3.
    rm3_plans: list[Rm3PlanOut]
    # Роли модемов по местам в паре или группе; пусто — модемы равны (SCPC).
    modem_roles: list[ModemRole]


class LabStudentOut(BaseModel):
    id: int
    full_name: StudentName
    # Сдан ли тест-допуск к занятию из запроса (None — занятие не указано или допуск не нужен).
    admitted: bool | None = None


class LabPairIn(BaseModel):
    # Точный размер пары проверяет сервер по каталогу: у разных лабораторных он разный.
    student_ids: Annotated[list[int], Field(min_length=2, max_length=8)]


class LabModemSlotIn(BaseModel):
    """Модем пары и студент, который на нём работает (None — модем ведёт напарник)."""

    modem_id: int
    student_id: int | None = None
    # Для занятий с ролями: центр или станция DAMA, станция Р-448ТН, роль в группе РМ № 2.
    role: ModemRole | None = None


class LabModemPairIn(BaseModel):
    """Подгруппа: два модема «точка-точка» или группа РМ № 2, на модемах хотя бы один студент."""

    # Точный размер проверяет сервер по каталогу (team_size), как и у LabPairIn.
    modems: Annotated[list[LabModemSlotIn], Field(min_length=1, max_length=8)]
    # РМ № 1–3: частотный план пары или группы; None — план № 1. Есть ли такой план, проверяет
    # сервер: планы с № 2 создаёт преподаватель.
    frequency_plan: Annotated[int, Field(ge=1)] | None = None
    # РМ № 1: частоты и адреса пары; None — значения её частотного плана.
    assignment: PairAssignment | None = None
    # РМ № 2: частоты и адреса группы; None — значения её плана.
    rm2_assignment: Rm2Assignment | None = None
    # РМ № 3: то же для группы РМ № 3.
    rm3_assignment: Rm3Assignment | None = None

    @model_validator(mode="after")
    def _valid_pair(self) -> "LabModemPairIn":
        modem_ids = [slot.modem_id for slot in self.modems]
        if len(modem_ids) != len(set(modem_ids)):
            raise ValueError("В паре должны быть разные модемы")
        if all(slot.student_id is None for slot in self.modems):
            raise ValueError("На модемах пары должен работать хотя бы один студент")
        return self

    @property
    def student_ids(self) -> list[int]:
        """Студенты пары без повторов: один студент может вести оба модема."""
        return list(dict.fromkeys(s.student_id for s in self.modems if s.student_id is not None))


class LabLinkSettings(BaseModel):
    """Как соединены модемы по ПЧ.

    bus — общая шина (сумматор/делитель): все слышат всех, у пар должны быть свои частоты;
    cable — кабель внутри пары; satellite — через BUC/LNB и транспондер со сдвигом частоты.
    """

    medium: LinkMedium = "bus"
    translation_khz: Annotated[int, Field(ge=0, le=20_000_000)] = 0

    @model_validator(mode="after")
    def _shift_only_for_satellite(self) -> "LabLinkSettings":
        if self.medium != "satellite":
            self.translation_khz = 0
        return self

    @model_validator(mode="before")
    @classmethod
    def _satellite_by_shift(cls, data: Any) -> Any:
        # Ранние клиенты передавали только сдвиг, а ненулевой сдвиг бывает только у спутника.
        if isinstance(data, dict) and "medium" not in data and data.get("translation_khz"):
            return {**data, "medium": "satellite"}
        return data


class LabLaunchCreate(BaseModel):
    lab_key: LabKey
    group_id: int
    solo: bool = False
    # Для лабораторных с setup="students".
    pairs: Annotated[list[LabPairIn], Field(max_length=100)] = []
    # Для лабораторных с setup="modems".
    modem_pairs: Annotated[list[LabModemPairIn], Field(max_length=100)] = []
    link: LabLinkSettings = LabLinkSettings()
    # Преподаватель осознанно допускает к занятию студентов без сданного теста-допуска.
    allow_without_admission: bool = False
    hint_mode: HintMode = "training"
    # Запуск РМ в составе ПРЗ: обучающиеся — из рассадки текущей смены на этом РМ.
    lesson_id: int | None = None

    @model_validator(mode="after")
    def _students_are_unique(self) -> "LabLaunchCreate":
        if bool(self.pairs) == bool(self.modem_pairs):
            raise ValueError("Сформируйте хотя бы одну пару")
        if self.solo and (
            len(self.modem_pairs) != 1
            or len(self.modem_pairs[0].modems) != 1
            or self.lesson_id is not None
        ):
            raise ValueError("Для одиночной практики назначьте один модем одному обучающемуся")
        student_ids = [student_id for pair in self.pairs for student_id in pair.student_ids]
        student_ids += [student_id for pair in self.modem_pairs for student_id in pair.student_ids]
        if len(student_ids) != len(set(student_ids)):
            raise ValueError("Каждый студент может состоять только в одной паре")
        modem_ids = [slot.modem_id for pair in self.modem_pairs for slot in pair.modems]
        if len(modem_ids) != len(set(modem_ids)):
            raise ValueError("Каждый модем может быть только в одной паре")
        return self


class UhpDeviceStatus(BaseModel):
    protocol: Literal["uhp20x"]
    device_model: Literal["UHP-20X"]
    software_version: Annotated[str, StringConstraints(min_length=1, max_length=40)]
    mode: Annotated[str, StringConstraints(min_length=1, max_length=40)]
    unit_state: Annotated[str, StringConstraints(min_length=1, max_length=40)]
    profile_state: Annotated[str | None, StringConstraints(min_length=1, max_length=40)] = None
    inroute: Annotated[str | None, StringConstraints(min_length=1, max_length=40)] = None
    observed_at: datetime


class RadioStationStatus(BaseModel):
    """Состояние эмулятора радиостанции у студента."""

    protocol: Literal["radio-emulator"]
    powered: bool
    frequency_khz: FrequencyKhz
    mode: RadioMode
    ptt: bool
    observed_at: datetime


class RadioTransmission(BaseModel):
    """Одна передача станции в эфир (событие radio_tx)."""

    frequency_khz: FrequencyKhz
    mode: RadioMode
    duration_ms: Annotated[int, Field(ge=1, le=60_000)]


# Разные протоколы устройств различаются полем protocol: так сервер и кабинет понимают тип.
DeviceStatus = Annotated[UhpDeviceStatus | RadioStationStatus, Field(discriminator="protocol")]


class LabMemberOut(BaseModel):
    student_id: int
    full_name: StudentName
    last_seen_at: datetime | None
    is_online: bool
    device_status: DeviceStatus | None = None
    # Оценка за этот запуск в журнале, если уже выставлена.
    grade: GradeValue | None = None
    # Лабораторные с модемами: процент по проверкам модемов этого студента и оценка по нему.
    progress_percent: int = 0
    best_percent: int = 0
    suggested_grade: GradeValue | None = None
    # Лабораторные с модемами: что студент ещё не сделал — непройденные проверки его модемов.
    todo: list[MemberTodo] = []


class LabPairModemOut(BaseModel):
    """Модем пары на дашборде: кто на нём работает и его текущее состояние."""

    position: int  # 1 — модем A, 2 — модем B; в группе РМ № 2 — места 1–4
    modem_id: int | None  # None — модем удалён из справочника
    title: str
    address: str | None
    web_url: str | None
    state: ModemState
    student_id: int | None
    student_name: StudentName | None
    role: ModemRole | None = None
    status: UhpStatus | None
    # РМ № 3: компьютер, с которого настраивают этот модем, если он определён.
    device_name: str | None = None


class LabPairOut(BaseModel):
    id: int
    position: int
    status: Literal["waiting", "monitoring", "completed"]
    stage: str
    last_report_at: datetime | None
    observation_count: int
    members: list[LabMemberOut]
    # РМ № 1–3: частотный план пары или группы, её частоты и адреса; plan_edited — преподаватель
    # менял значения.
    frequency_plan: int | None = None
    assignment: PairAssignment | None = None
    rm2_assignment: Rm2Assignment | None = None
    rm3_assignment: Rm3Assignment | None = None
    plan_edited: bool = False
    # Только для лабораторных с модемами.
    modems: list[LabPairModemOut] = []
    progress_percent: int = 0
    best_percent: int = 0
    # Процент сразу после запуска: больше 0 — модемы не сбросили после прошлой группы.
    start_percent: int = 0
    completed_at: datetime | None = None
    progress: PairProgress | None = None
    # Оценка по лучшему проценту за запуск — подсказка преподавателю, в журнал сама не пишется.
    suggested_grade: GradeValue | None = None


class LabLaunchOut(BaseModel):
    id: int
    lab_key: LabKey
    lab_title: str
    discipline: Discipline
    group_id: int
    group_name: str
    status: Literal["active", "completed", "cancelled"]
    started_at: datetime
    ended_at: datetime | None
    setup: LabSetup = "students"
    solo: bool = False
    link: LabLinkSettings | None = None
    hint_mode: HintMode = "training"
    lesson_id: int | None = None
    lesson_round: int | None = None
    pairs: list[LabPairOut]


class LabHintModeIn(BaseModel):
    hint_mode: HintMode


class LabObservationIn(BaseModel):
    event_type: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)
    ]
    payload: dict[str, object] = Field(max_length=50)

    @field_validator("payload")
    @classmethod
    def _payload_is_bounded_json(cls, payload: dict[str, object]) -> dict[str, object]:
        try:
            serialized = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode()
        except (TypeError, ValueError) as error:
            raise ValueError("Отчёт должен содержать только корректные JSON-значения") from error
        if len(serialized) > 16_384:
            raise ValueError("Отчёт превышает 16 КиБ")
        return payload

    @model_validator(mode="after")
    def _validate_typed_event(self) -> "LabObservationIn":
        if self.event_type == "uhp_status":
            UhpDeviceStatus.model_validate(self.payload)
        elif self.event_type == "radio_state":
            RadioStationStatus.model_validate(self.payload)
        elif self.event_type == "radio_tx":
            RadioTransmission.model_validate(self.payload)
        return self


class LabCommandModemOut(BaseModel):
    """Модем пары в задании студенту: куда заходить в веб-интерфейс."""

    title: str
    web_url: str | None  # None — модем удалили из справочника
    student_name: StudentName | None
    is_yours: bool  # за этим модемом сидит сам студент (или модем ведёт он один)
    role: ModemRole | None = None  # роль модема, если у занятия они есть


class LabSeatOut(BaseModel):
    """Место обучающегося, которое можно занять с этого компьютера (РМ № 3)."""

    position: int  # место модема в группе: его значение отправляется в /student/labs/seat
    pc_number: int  # номер ПК, он же номер станции
    title: str
    web_url: str | None
    role: ModemRole | None = None
    is_current: bool  # на этом месте сидит этот компьютер
    device_name: str | None = None  # какой компьютер занял место


class LabComputerOut(BaseModel):
    """Что делать именно на этом компьютере (РМ № 3, обучающийся со станциями)."""

    # Нет номера и модема — компьютеров больше, чем станций; тогда есть message.
    pc_number: int | None
    modem_position: int | None
    modem_title: str | None
    web_url: str | None
    message: str | None = None
    seats: list[LabSeatOut]


class LabSeatIn(BaseModel):
    """Какое место занять с этого компьютера."""

    position: int


class LabTaskParam(BaseModel):
    name: str
    value: str


class LabTaskSection(BaseModel):
    """Что настроить на одном модеме: главные значения и порядок действий."""

    title: str
    params: list[LabTaskParam]
    steps: list[str]


class LabTaskOut(BaseModel):
    """Задание студенту в лабораторной с модемами (services/lab_tasks)."""

    goal: str
    sections: list[LabTaskSection]  # только модемы самого студента


class LabCommandOut(BaseModel):
    launch_id: int
    lab_key: LabKey
    lab_title: str
    discipline: Discipline
    pair_id: int
    pair_position: int
    pair_status: Literal["waiting", "monitoring", "completed"]
    action: CommandAction = "collect_observation"
    next_poll_after_seconds: int = 3
    # Для configure_modem: модемы пары, свой отмечен is_yours.
    modems: list[LabCommandModemOut] = []
    task: LabTaskOut | None = None
    # Сколько пара уже выполнила и что дальше — без подсказок, они у преподавателя.
    progress_percent: int = 0
    # Процент самого студента — по проверкам его модемов.
    my_progress_percent: int = 0
    stage_title: str | None = None
    # РМ № 3, обучающийся со станциями и известный компьютер; иначе None, и всё как раньше.
    computer: LabComputerOut | None = None
    # Режим подсказок: в контроле процента и этапа нет, в задании только цель и значения.
    hint_mode: HintMode = "training"
    # Методички, которые преподаватель привязал к этому рабочему месту.
    materials: list[StudentMaterialOut] = []


class LabGradeIn(BaseModel):
    student_id: int
    value: GradeValue


class LabGradesIn(BaseModel):
    """Оценки участникам запуска. Повторная оценка тому же студенту заменяет прежнюю."""

    grades: Annotated[list[LabGradeIn], Field(min_length=1, max_length=200)]

    @model_validator(mode="after")
    def _students_are_unique(self) -> "LabGradesIn":
        student_ids = [grade.student_id for grade in self.grades]
        if len(student_ids) != len(set(student_ids)):
            raise ValueError("Каждому студенту — одна оценка")
        return self


class LabLayoutPairOut(BaseModel):
    # Без проверки «хотя бы один студент»: для другой группы студентов в раскладке нет.
    modems: list[LabModemSlotIn]
    frequency_plan: int | None = None
    assignment: PairAssignment | None = None
    rm2_assignment: Rm2Assignment | None = None
    rm3_assignment: Rm3Assignment | None = None


class LabModemLayoutOut(BaseModel):
    """Раскладка прошлого запуска с модемами — чтобы не собирать схему заново."""

    source_launch_id: int | None
    same_group: bool  # студенты взяты из запуска этой же группы
    link: LabLinkSettings
    pairs: list[LabLayoutPairOut]
