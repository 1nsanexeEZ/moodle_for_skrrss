from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

# Руна ᚺ с антенной и радиоволнами — тот же знак, что у кабинета (teacher-web/public/favicon.svg)
LOGO_SVG = b"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">
  <defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="#0f8a80"/><stop offset="0.5" stop-color="#1b5d96"/>
    <stop offset="1" stop-color="#4b2a91"/>
  </linearGradient></defs>
  <rect width="32" height="32" rx="9" fill="url(#g)"/>
  <g fill="none" stroke-linecap="round">
    <path d="M22.14 4.37A8 8 0 0 1 22.14 16.63" stroke="#7af0de" stroke-width="2" opacity="0.6"/>
    <path d="M19.89 7.05A4.5 4.5 0 0 1 19.89 13.95" stroke="#7af0de" stroke-width="2"/>
    <path d="M8 10.5V25.5M17 10.5V25.5M8 16L17 20" stroke="#fff" stroke-width="3"/>
  </g>
  <circle cx="17" cy="10.5" r="2.1" fill="#fff"/>
</svg>"""

AUTHORS_LINE = "Piminov M.A. 333gr, Parshikov R.E. 333gr, Ostrikov V.A. 333gr"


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
