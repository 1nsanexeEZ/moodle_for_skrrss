from fastapi import APIRouter
from pydantic import BaseModel

from easy2_server import AUTHORS, __version__

router = APIRouter(tags=["Система"])


class HealthOut(BaseModel):
    status: str
    app: str
    version: str
    authors: list[str]


@router.get("/health", response_model=HealthOut)
async def health() -> HealthOut:
    return HealthOut(status="ok", app="Easy2", version=__version__, authors=list(AUTHORS))
