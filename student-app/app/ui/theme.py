"""Единое оформление приложения: High-DPI, шрифт и светлая палитра.

Без этого вид зависел от машины: на Windows базовый шрифт — Segoe UI 9 pt (12 px), на Linux —
системный 11 pt; тёмная тема ОС давала тёмный фон окна под тёмными заголовками.
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication

# Segoe UI — шрифт Windows, под который свёрстано приложение. Noto Sans на Linux ближе к нему
# по высоте строки, чем подставляемый вместо Segoe UI Liberation Sans (метрики Arial).
FONT_FAMILIES = ["Segoe UI", "Noto Sans", "DejaVu Sans"]
# Размер в пикселях, а не в пунктах: одинаков на любой ОС и масштабируется вместе с окном.
BASE_FONT_PX = 14


def prepare_high_dpi() -> None:
    """Вызывать до создания QApplication.

    При 125 % и 150 % масштаб не округляется до 1 или 2: окно и шрифты растут ровно во столько
    раз, во сколько просит Windows.
    """
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )


def app_font() -> QFont:
    font = QFont()
    font.setFamilies(FONT_FAMILIES)
    font.setPixelSize(BASE_FONT_PX)
    return font


def light_palette() -> QPalette:
    palette = QPalette()
    colors = {
        QPalette.ColorRole.Window: "#f3f6fb",
        QPalette.ColorRole.WindowText: "#142033",
        QPalette.ColorRole.Base: "#ffffff",
        QPalette.ColorRole.AlternateBase: "#f8fafc",
        QPalette.ColorRole.Text: "#15253a",
        QPalette.ColorRole.PlaceholderText: "#8a97a8",
        QPalette.ColorRole.Button: "#edf2f7",
        QPalette.ColorRole.ButtonText: "#31445d",
        QPalette.ColorRole.BrightText: "#ffffff",
        QPalette.ColorRole.Highlight: "#138e87",
        QPalette.ColorRole.HighlightedText: "#ffffff",
        QPalette.ColorRole.Link: "#137f78",
        QPalette.ColorRole.LinkVisited: "#0f6560",
        QPalette.ColorRole.ToolTipBase: "#ffffff",
        QPalette.ColorRole.ToolTipText: "#142033",
        QPalette.ColorRole.Light: "#ffffff",
        QPalette.ColorRole.Midlight: "#e8edf3",
        QPalette.ColorRole.Mid: "#c5cfdb",
        QPalette.ColorRole.Dark: "#9aa7b8",
        QPalette.ColorRole.Shadow: "#5c6b80",
    }
    for role, color in colors.items():
        palette.setColor(role, QColor(color))
    for role in (
        QPalette.ColorRole.WindowText,
        QPalette.ColorRole.Text,
        QPalette.ColorRole.ButtonText,
    ):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor("#a5b0bf"))
    return palette


def apply_theme(app: QApplication) -> None:
    """Стиль, светлая палитра и шрифт: одинаково на Windows и Linux, в светлой и тёмной теме ОС."""
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    app.setPalette(light_palette())
    app.setFont(app_font())
