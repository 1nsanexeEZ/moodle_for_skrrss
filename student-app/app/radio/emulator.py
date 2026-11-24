"""Эмулятор радиостанции Р-161А-2М: один HTML-файл, который открывается в браузере обучающегося.

Файл лежит в приложении без правок (assets/r161), чтобы новую версию эмулятора можно было просто
положить на его место. Перед открытием приложение копирует его в папку пользователя и убирает
из окна «Вхождение в связь» шаги «скачайте и запустите мост»: мост работает в самом приложении.
"""

import os
import sys
from pathlib import Path

from PySide6.QtCore import QStandardPaths, QUrl
from PySide6.QtGui import QDesktopServices

EMULATOR_FILE = "r161_emulator.html"

_BRIDGE_LEAD = (
    "Станции связываются через локальную сеть. "
    "На каждом компьютере должна работать маленькая программа – мост «Эфир»."
)
_BUILT_IN_LEAD = (
    "Станции связываются через локальную сеть. Мост «Эфир» встроен в приложение Heimdall: "
    "не закрывайте его, пока работаете в эфире."
)
# Шаги 1–2 окна «Вхождение в связь» — скачать и запустить мост; остаётся «Укажите позывной».
_HIDE_BRIDGE_STEPS = (
    '<style id="heimdall-air">#comm-dlg ol>li:nth-child(1),#comm-dlg ol>li:nth-child(2)'
    "{display:none}</style>\n</head>"
)


def bundled_emulator() -> Path:
    bundle_dir = getattr(sys, "_MEIPASS", None)
    root = Path(bundle_dir) if bundle_dir else Path(__file__).resolve().parents[2]
    return root / "assets" / "r161" / EMULATOR_FILE


def prepare_page(html: str) -> str:
    """Страница для обучающегося: мост скачивать не нужно. Если текст в новой версии эмулятора
    поменялся, страница остаётся как есть — эмулятор работает, просто с лишними шагами."""
    html = html.replace(_BRIDGE_LEAD, _BUILT_IN_LEAD, 1)
    if 'id="heimdall-air"' not in html:
        html = html.replace("</head>", _HIDE_BRIDGE_STEPS, 1)
    return html


def emulator_dir() -> Path:
    # Windows: %LOCALAPPDATA%\Heimdall\r161
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation)
    return Path(base or Path.home()) / "Heimdall" / "r161"


def install_emulator(source: Path | None = None, target_dir: Path | None = None) -> Path:
    """Кладёт страницу эмулятора в папку пользователя и возвращает путь к ней.

    Путь всегда один и тот же: положение органов станции браузер хранит для этой страницы, и
    после перезапуска приложения обучающийся продолжает с того же места.
    """
    page = prepare_page((source or bundled_emulator()).read_text(encoding="utf-8")).encode()
    target_dir = target_dir or emulator_dir()
    target = target_dir / EMULATOR_FILE
    if target.is_file() and target.read_bytes() == page:
        return target
    target_dir.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".tmp")
    partial.write_bytes(page)
    os.replace(partial, target)
    return target


def open_emulator() -> str | None:
    """Открывает эмулятор в браузере; возвращает текст ошибки или None."""
    try:
        page = install_emulator()
    except OSError as error:
        return f"Не удалось подготовить эмулятор: {error}"
    if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(page))):
        return f"Не удалось открыть эмулятор: нет браузера. Файл: {page}"
    return None
