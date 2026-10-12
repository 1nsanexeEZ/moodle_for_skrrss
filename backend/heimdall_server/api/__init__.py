from fastapi import APIRouter

from heimdall_server.api import auth, dashboard, groups, imports, students, system

api_router = APIRouter()
api_router.include_router(system.router)
api_router.include_router(auth.router)
api_router.include_router(groups.router)
api_router.include_router(students.router)
api_router.include_router(imports.router)
api_router.include_router(dashboard.router)
