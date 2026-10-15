import json
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator

from heimdall_server.disciplines import Discipline

LabKey = Literal["uhp-20x-link-setup", "uhp-200-link-setup", "radio-net-basic"]
CommandAction = Literal["collect_observation", "operate_station"]
RadioMode = Literal["AM", "FM", "USB", "LSB", "CW"]
FrequencyKhz = Annotated[int, Field(ge=1, le=300_000)]
StudentName = Annotated[str, StringConstraints(max_length=302)]


class LabCatalogItem(BaseModel):
    key: LabKey
    discipline: Discipline
    title: str
    description: str
    equipment: str
    integration_status: Literal["simulator", "read_only"]
    team_size: Annotated[int, Field(ge=2, le=8)]
    command_action: CommandAction


class LabStudentOut(BaseModel):
    id: int
    full_name: StudentName


class LabPairIn(BaseModel):
    # Точный размер пары проверяет сервер по каталогу: у разных лабораторных он разный.
    student_ids: Annotated[list[int], Field(min_length=2, max_length=8)]


class LabLaunchCreate(BaseModel):
    lab_key: LabKey
    group_id: int
    pairs: Annotated[list[LabPairIn], Field(min_length=1, max_length=100)]

    @model_validator(mode="after")
    def _students_are_unique(self) -> "LabLaunchCreate":
        student_ids = [student_id for pair in self.pairs for student_id in pair.student_ids]
        if len(student_ids) != len(set(student_ids)):
            raise ValueError("Каждый студент может состоять только в одной паре")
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


class LabPairOut(BaseModel):
    id: int
    position: int
    status: Literal["waiting", "monitoring", "completed"]
    stage: str
    last_report_at: datetime | None
    observation_count: int
    members: list[LabMemberOut]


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
    pairs: list[LabPairOut]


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
