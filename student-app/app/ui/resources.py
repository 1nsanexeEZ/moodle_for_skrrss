import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QIcon, QPainter, QPixmap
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


def app_pixmap(size: int, device_pixel_ratio: float | None = None) -> QPixmap:
    """Иконка size×size логических пикселей, отрисованная в разрешении экрана.

    Без учёта масштаба Windows 125–150 % картинка 52×52 растягивалась и мылилась.
    """
    renderer = QSvgRenderer(str(icon_path()))
    if not renderer.isValid():
        raise RuntimeError(f"Не удалось загрузить иконку Heimdall: {icon_path()}")
    if device_pixel_ratio is None:
        screen = QGuiApplication.primaryScreen()
        device_pixel_ratio = screen.devicePixelRatio() if screen is not None else 1.0
    pixels = max(1, round(size * device_pixel_ratio))
    pixmap = QPixmap(pixels, pixels)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter, pixmap.rect())
    painter.end()
    pixmap.setDevicePixelRatio(pixels / size)
    return pixmap
