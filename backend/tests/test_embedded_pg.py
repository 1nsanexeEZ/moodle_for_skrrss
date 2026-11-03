import json
import sys
from pathlib import Path

from heimdall_server.embedded_pg import DB_NAME, DB_USER, EmbeddedPostgres

EXE = ".exe" if sys.platform == "win32" else ""


def _fake_bin(tmp_path: Path) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name in ("pg_ctl", "initdb"):
        (bin_dir / f"{name}{EXE}").write_text("", encoding="utf-8")
    return bin_dir


def test_url_uses_stored_credentials_of_old_cluster(tmp_path: Path) -> None:
    """Кластер, созданный до переименования (Easy2), продолжает работать."""
    (tmp_path / "postgres.json").write_text(
        json.dumps({"user": "easy2", "password": "secret", "database": "easy2", "port": 25432}),
        encoding="utf-8",
    )
    pg = EmbeddedPostgres(tmp_path / "pgdata", port=1, bin_dir=_fake_bin(tmp_path))
    assert pg.url == "postgresql+asyncpg://easy2:secret@127.0.0.1:25432/easy2?ssl=disable"


def test_new_cluster_defaults(tmp_path: Path) -> None:
    (tmp_path / "postgres.json").write_text(json.dumps({"password": "p"}), encoding="utf-8")
    pg = EmbeddedPostgres(tmp_path / "pgdata", port=25440, bin_dir=_fake_bin(tmp_path))
    assert pg.url == f"postgresql+asyncpg://{DB_USER}:p@127.0.0.1:25440/{DB_NAME}?ssl=disable"
    assert DB_USER == DB_NAME == "heimdall"
