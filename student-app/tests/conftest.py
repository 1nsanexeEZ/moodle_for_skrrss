import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

application = QApplication.instance() or QApplication([])


@pytest.fixture
def qapp():
    return application


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path):
    """Настройки приложения (размер окна, ID компьютера) — во временной папке теста."""
    from PySide6.QtCore import QSettings

    QSettings.setPath(QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path))
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path))
