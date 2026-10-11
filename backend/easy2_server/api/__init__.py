from fastapi import APIRouter

from easy2_server.api import auth, system

api_router = APIRouter()
api_router.include_router(system.router)
api_router.include_router(auth.router)
