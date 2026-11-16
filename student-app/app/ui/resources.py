import sys
from pathlib import Path

from PySide6.QtCore import QByteArray, Qt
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


_EYE_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#5b6b80" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
    '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>'
    "{slash}</svg>"
)
_EYE_SLASH = '<path d="M4 4l16 16"/>'


def eye_icon(crossed: bool, size: int = 20) -> QIcon:
    """Глаз для кнопки «показать код»: открытый — показать, перечёркнутый — скрыть."""
    svg = _EYE_SVG.format(slash=_EYE_SLASH if crossed else "")
    renderer = QSvgRenderer(QByteArray(svg.encode()))
    screen = QGuiApplication.primaryScreen()
    ratio = screen.devicePixelRatio() if screen is not None else 1.0
    pixels = max(1, round(size * ratio))
    pixmap = QPixmap(pixels, pixels)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter, pixmap.rect())
    painter.end()
    pixmap.setDevicePixelRatio(pixels / size)
    return QIcon(pixmap)
