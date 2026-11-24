from __future__ import annotations

import subprocess
import sys
from io import BytesIO
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

ROOT = Path(__file__).resolve().parent
SVG_PATH = ROOT / "assets" / "heimdall.svg"
ICON_PATH = ROOT / "assets" / "heimdall.ico"
# Эмулятор Р-161А-2М для СКРС: один HTML, открывается в браузере обучающегося.
EMULATOR_PATH = ROOT / "assets" / "r161" / "r161_emulator.html"


def create_windows_icon() -> None:
    renderer = QSvgRenderer(str(SVG_PATH))
    if not renderer.isValid():
        raise RuntimeError(f"Не удалось прочитать SVG-иконку: {SVG_PATH}")

    image: Image.Image | None = None
    for size in (16, 24, 32, 48, 64, 128, 256):
        image = QImage(size, size, QImage.Format.Format_ARGB32)
        image.fill(0)
        painter = QPainter(image)
        renderer.render(painter)
        painter.end()
        data = QByteArray()
        buffer = QBuffer(data)
        if not buffer.open(QIODevice.OpenModeFlag.WriteOnly):
            raise RuntimeError("Не удалось создать буфер PNG для иконки")
        if not image.save(buffer, "PNG"):
            raise RuntimeError(f"Не удалось отрисовать иконку размером {size}px")
        image = Image.open(BytesIO(data.data())).convert("RGBA")

    ICON_PATH.parent.mkdir(parents=True, exist_ok=True)
    if image is None:
        raise RuntimeError("Не удалось создать ICO-иконку")
    image.save(
        ICON_PATH,
        format="ICO",
        sizes={(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)},
    )


def build_executable() -> None:
    create_windows_icon()
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--onefile",
            "--windowed",
            "--name",
            "HeimdallStudent",
            "--icon",
            str(ICON_PATH),
            "--add-data",
            f"{SVG_PATH};assets",
            "--add-data",
            f"{EMULATOR_PATH};assets/r161",
            "--distpath",
            str(ROOT / "dist"),
            "--workpath",
            str(ROOT / "build"),
            "--specpath",
            str(ROOT / "build-spec"),
            str(ROOT / "main.py"),
        ],
        cwd=ROOT,
        check=True,
    )


if __name__ == "__main__":
    build_executable()
