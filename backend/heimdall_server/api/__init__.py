from fastapi import APIRouter

from heimdall_server.api import (
    admin,
    auth,
    backup,
    dashboard,
    groups,
    imports,
    lab_board,
    labs,
    lessons,
    materials,
    modems,
    netinfo,
    student_app,
    student_labs,
    student_materials,
    student_tests,
    students,
    system,
    tests,
)

api_router = APIRouter()
api_router.include_router(system.router)
api_router.include_router(student_app.router)
api_router.include_router(student_tests.router)
api_router.include_router(student_labs.router)
api_router.include_router(student_materials.router)
api_router.include_router(netinfo.student_router)
api_router.include_router(auth.router)
api_router.include_router(groups.router)
api_router.include_router(students.router)
api_router.include_router(imports.router)
api_router.include_router(dashboard.router)
api_router.include_router(tests.router)
api_router.include_router(modems.router)
api_router.include_router(netinfo.router)
api_router.include_router(labs.router)
api_router.include_router(lab_board.router)
api_router.include_router(lessons.router)
api_router.include_router(materials.router)
api_router.include_router(backup.router)
api_router.include_router(admin.router)
