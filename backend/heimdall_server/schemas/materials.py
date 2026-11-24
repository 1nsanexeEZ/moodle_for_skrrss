from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from heimdall_server.disciplines import Discipline

MaterialTitle = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]
MaterialDescription = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


class MaterialUpdate(BaseModel):
    title: MaterialTitle | None = None
    discipline: Discipline | None = None
    # null или пустая строка убирают описание; если поля нет — остаётся прежнее.
    description: MaterialDescription | None = None
    # null отвязывает методичку от рабочего места; если поля нет — остаётся прежнее.
    lab_key: str | None = None


class StudentMaterialOut(BaseModel):
    """Что видит обучающийся. Содержимого файла здесь нет: его отдаёт отдельная ручка скачивания."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    discipline: Discipline
    description: str | None
    filename: str
    content_type: str
    size_bytes: int
    created_at: datetime
    # Рабочее место, к которому относится методичка; None — общая по дисциплине.
    lab_key: str | None = None


class MaterialOut(StudentMaterialOut):
    uploaded_by_name: str | None
