import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

application = QApplication.instance() or QApplication([])


@pytest.fixture
def qapp():
    return application
