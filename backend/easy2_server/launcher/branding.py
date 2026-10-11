from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

# Тот же знак, что и у веб-кабинета (teacher-web/public/favicon.svg)
LOGO_SVG = b"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">
  <defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="#5b5bf0"/><stop offset="1" stop-color="#8b5cf6"/>
  </linearGradient></defs>
  <rect width="32" height="32" rx="9" fill="url(#g)"/>
  <rect x="8" y="8" width="3.4" height="16" rx="1.7" fill="#fff"/>
  <rect x="8" y="8" width="15" height="3.4" rx="1.7" fill="#fff"/>
  <rect x="8" y="14.3" width="10" height="3.4" rx="1.7" fill="#fff"/>
  <rect x="8" y="20.6" width="15" height="3.4" rx="1.7" fill="#fff"/>
  <circle cx="22.6" cy="16" r="2" fill="#c7d2fe"/>
</svg>"""

AUTHORS_LINE = "Piminov M.A. 333gr & Parshikov R.E. 333gr"


def logo_pixmap(size: int, device_pixel_ratio: float = 1.0) -> QPixmap:
    pixels = round(size * device_pixel_ratio)
    pixmap = QPixmap(pixels, pixels)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(QByteArray(LOGO_SVG)).render(painter, QRectF(0, 0, pixels, pixels))
    painter.end()
    pixmap.setDevicePixelRatio(device_pixel_ratio)
    return pixmap


def logo_icon() -> QIcon:
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(logo_pixmap(size))
    return icon
