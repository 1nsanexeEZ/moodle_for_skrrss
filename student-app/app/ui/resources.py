import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer


def icon_path() -> Path:
    bundle_dir = getattr(sys, "_MEIPASS", None)
    if bundle_dir:
        return Path(bundle_dir) / "assets" / "heimdall.svg"
    return Path(__file__).resolve().parents[2] / "assets" / "heimdall.svg"


def app_icon() -> QIcon:
    renderer = QSvgRenderer(str(icon_path()))
    if not renderer.isValid():
        raise RuntimeError(f"Не удалось загрузить иконку Heimdall: {icon_path()}")
    pixmap = QPixmap(256, 256)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter)
    painter.end()
    icon = QIcon()
    icon.addPixmap(pixmap)
    return icon


def app_pixmap(size: int) -> QPixmap:
    renderer = QSvgRenderer(str(icon_path()))
    if not renderer.isValid():
        raise RuntimeError(f"Не удалось загрузить иконку Heimdall: {icon_path()}")
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter, pixmap.rect())
    painter.end()
    return pixmap
