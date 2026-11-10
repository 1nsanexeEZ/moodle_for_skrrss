"""Сборка Heimdall Server в один exe: окно сервера, кабинет преподавателя и PostgreSQL.

    cd backend
    uv run --group build python packaging/build_server.py

Запускать на Windows или под Wine: PyInstaller не собирает exe на других ОС, pefile ставится только
на Windows. Нужны собранный или собираемый кабинет (Node.js 22.12+) и установленный PostgreSQL: из
него берутся только postgres, initdb, pg_ctl, DLL из его папки bin и файлы share — без PostGIS и
прочих расширений. Библиотеки VC++, которых в bin нет, скрипт не добавляет.
Папка PostgreSQL ищется так же, как при запуске сервера (HEIMDALL_PG_BIN_DIR, Program Files, PATH).
Готовый exe кладётся в release/ в корне репозитория.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pefile

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

from heimdall_server.embedded_pg import find_pg_bin_dir  # noqa: E402

BUILD_DIR = BACKEND_DIR / "build" / "server"
PGSQL_DIR = BUILD_DIR / "pgsql"
RELEASE_DIR = REPO_DIR / "release"
WEB_DIR = REPO_DIR / "teacher-web" / "dist"
ICON = REPO_DIR / "student-app" / "assets" / "heimdall.ico"
NAME = "HeimdallServer"

PG_PROGRAMS = ("postgres.exe", "initdb.exe", "pg_ctl.exe")
# Модули из lib, которые грузит сам сервер: PL/pgSQL, словари полнотекстового поиска (initdb
# создаёт их в каждой базе) и перекодировки между кодировками клиента и базы.
PG_MODULES = ("plpgsql.dll", "dict_snowball.dll")
PG_MODULE_PATTERNS = ("*_and_*.dll",)
# Из share не нужны документация, переводы сообщений и расширения, кроме PL/pgSQL.
SHARE_SKIP = {"contrib", "doc", "locale", "extension"}
SHARE_EXTENSION = ("plpgsql.control", "plpgsql--1.0.sql")


def run(*args: str | Path, cwd: Path | None = None) -> None:
    print("$", " ".join(str(arg) for arg in args), flush=True)
    subprocess.run([str(arg) for arg in args], cwd=cwd, check=True, shell=False)


def build_web() -> None:
    npm = shutil.which("npm")
    if npm is None:
        if not (WEB_DIR / "index.html").is_file():
            raise SystemExit("Нет npm и нет собранного кабинета в teacher-web/dist")
        print("npm не найден — беру готовый teacher-web/dist")
        return
    run(npm, "run", "build", cwd=REPO_DIR / "teacher-web")


def dll_imports(path: Path) -> list[str]:
    pe = pefile.PE(str(path), fast_load=True)
    pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]])
    names = [entry.dll.decode() for entry in getattr(pe, "DIRECTORY_ENTRY_IMPORT", [])]
    pe.close()
    return names


def dll_closure(roots: list[Path], bin_dir: Path) -> set[str]:
    """DLL из папки bin PostgreSQL, которые нужны `roots` (системные Windows берёт сама)."""
    available = {path.name.lower(): path for path in bin_dir.glob("*.dll")}
    needed: set[str] = set()
    queue = list(roots)
    while queue:
        for name in dll_imports(queue.pop()):
            key = name.lower()
            if key in available and key not in needed:
                needed.add(key)
                queue.append(available[key])
    return {available[key].name for key in needed}


def collect_pgsql() -> str:
    bin_dir = find_pg_bin_dir()
    root = bin_dir.parent
    version = subprocess.run(
        [str(bin_dir / "postgres.exe"), "--version"], capture_output=True, text=True, check=True
    ).stdout.strip()
    print(f"PostgreSQL: {version} из {root}")

    shutil.rmtree(PGSQL_DIR, ignore_errors=True)
    (PGSQL_DIR / "bin").mkdir(parents=True)
    (PGSQL_DIR / "lib").mkdir()

    modules = [root / "lib" / name for name in PG_MODULES]
    for pattern in PG_MODULE_PATTERNS:
        modules.extend(sorted((root / "lib").glob(pattern)))
    programs = [bin_dir / name for name in PG_PROGRAMS]
    for path in [*programs, *(bin_dir / name for name in dll_closure(programs + modules, bin_dir))]:
        shutil.copy2(path, PGSQL_DIR / "bin" / path.name)
    for path in modules:
        shutil.copy2(path, PGSQL_DIR / "lib" / path.name)

    share = root / "share"
    for item in share.iterdir():
        if item.name in SHARE_SKIP:
            continue
        if item.is_dir():
            shutil.copytree(item, PGSQL_DIR / "share" / item.name)
        else:
            (PGSQL_DIR / "share").mkdir(exist_ok=True)
            shutil.copy2(item, PGSQL_DIR / "share" / item.name)
    (PGSQL_DIR / "share" / "extension").mkdir()
    for name in SHARE_EXTENSION:
        shutil.copy2(share / "extension" / name, PGSQL_DIR / "share" / "extension" / name)

    # По этой строке программа понимает, что PostgreSQL в %LOCALAPPDATA% пора обновить.
    (PGSQL_DIR / "VERSION").write_text(version, encoding="utf-8")
    size = sum(path.stat().st_size for path in PGSQL_DIR.rglob("*") if path.is_file())
    print(f"PostgreSQL для сборки: {size / 2**20:.0f} МиБ")
    return version


def pack_pgsql() -> Path:
    """PostgreSQL кладётся в exe архивом: папку с DLL PyInstaller разобрал бы и задвоил."""
    archive = BUILD_DIR / "pgsql.zip"
    archive.unlink(missing_ok=True)
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as bundled:
        for path in sorted(PGSQL_DIR.rglob("*")):
            if path.is_file():
                bundled.write(path, path.relative_to(PGSQL_DIR).as_posix())
    return archive


# Программный OpenGL Qt (около 20 МиБ) окну сервера не нужен.
SKIP_BINARIES = ("opengl32sw.dll",)

SPEC = """\
# Сгенерировано packaging/build_server.py — правьте скрипт, а не этот файл.
a = Analysis(
    [{entry!r}],
    pathex=[{backend!r}],
    datas={datas!r},
    hiddenimports=collect_submodules("heimdall_server")
    + collect_submodules("uvicorn")
    + collect_submodules("alembic", filter=lambda name: ".testing" not in name)
    + collect_submodules("asyncpg")
    + ["sqlalchemy.dialects.postgresql.asyncpg"],
    excludes=["pytest"],
)
a.binaries = [b for b in a.binaries if b[0].rsplit("\\\\", 1)[-1].lower() not in {skip!r}]
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name={name!r},
    console=False,
    icon=[{icon!r}],
)
"""


def build_exe(pgsql_archive: Path) -> Path:
    datas = [
        (str(WEB_DIR), "web"),
        (str(pgsql_archive), "."),
        (str(BACKEND_DIR / "heimdall_server" / "migrations"), "heimdall_server/migrations"),
    ]
    spec = BUILD_DIR / f"{NAME}.spec"
    spec.write_text(
        "from PyInstaller.utils.hooks import collect_submodules\n\n"
        + SPEC.format(
            entry=str(BACKEND_DIR / "heimdall_server" / "launcher" / "__main__.py"),
            backend=str(BACKEND_DIR),
            datas=datas,
            skip=set(SKIP_BINARIES),
            name=NAME,
            icon=str(ICON),
        ),
        encoding="utf-8",
    )
    run(
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--distpath",
        BUILD_DIR / "dist",
        "--workpath",
        BUILD_DIR / "work",
        spec,
        cwd=BACKEND_DIR,
    )
    return BUILD_DIR / "dist" / f"{NAME}.exe"


def main() -> None:
    build_web()
    collect_pgsql()
    exe = build_exe(pack_pgsql())
    RELEASE_DIR.mkdir(exist_ok=True)
    shutil.copy2(exe, RELEASE_DIR / exe.name)
    print(f"Готово: {RELEASE_DIR / exe.name} ({exe.stat().st_size / 2**20:.0f} МиБ)")


if __name__ == "__main__":
    main()
