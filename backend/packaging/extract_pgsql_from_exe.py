"""Достаёт pgsql.zip из HeimdallServer.exe (PyInstaller onefile) для пересборки."""

from __future__ import annotations

import io
import struct
import sys
import zipfile
import zlib
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
EXE = REPO / "release" / "HeimdallServer.exe"
OUT = Path(__file__).resolve().parent.parent / "build" / "extracted-pgsql"
COOKIE = b"MEI\x0c\x0b\x0a\x0b\x0e"


def _toc_entries(blob: bytes) -> list[tuple[str, int, int, int]]:
    pos = 0
    entries: list[tuple[str, int, int, int]] = []
    while pos + 4 <= len(blob):
        (size,) = struct.unpack_from("!I", blob, pos)
        if size < 18 or pos + size > len(blob):
            break
        rec = blob[pos + 4 : pos + size]
        pos += size
        data_pos, data_len, _uncomp = struct.unpack_from("!III", rec, 0)
        flag = rec[12]
        name = rec[14:].split(b"\0")[0].decode()
        entries.append((name.replace("\\", "/"), data_pos, data_len, flag))
    return entries


def extract(exe: Path = EXE, dest: Path = OUT) -> Path:
    data = exe.read_bytes()
    cookie = data.rfind(COOKIE)
    if cookie < 0:
        raise SystemExit(f"Нет cookie PyInstaller в {exe}")
    _magic, pkg_len, toc_off, toc_len, _py, _lib = struct.unpack(
        ">8sIIII64s", data[cookie : cookie + 88]
    )
    pkg_start = len(data) - pkg_len
    entries = _toc_entries(data[pkg_start + toc_off : pkg_start + toc_off + toc_len])
    item = next((e for e in entries if e[0].rsplit("/", 1)[-1] == "pgsql.zip"), None)
    if item is None:
        raise SystemExit("В exe нет pgsql.zip")
    _name, data_pos, data_len, flag = item
    blob = data[pkg_start + data_pos : pkg_start + data_pos + data_len]
    if flag:
        blob = zlib.decompress(blob)
    dest.mkdir(parents=True, exist_ok=True)
    zipfile.ZipFile(io.BytesIO(blob)).extractall(dest)
    bin_dir = dest / "bin"
    if not (bin_dir / "postgres.exe").is_file():
        raise SystemExit(f"После распаковки нет postgres.exe в {bin_dir}")
    print(f"PostgreSQL: {bin_dir}")
    return bin_dir


if __name__ == "__main__":
    extract(Path(sys.argv[1]) if len(sys.argv) > 1 else EXE)
