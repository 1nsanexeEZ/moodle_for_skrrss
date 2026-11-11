import sys

from PySide6.QtWidgets import QApplication

from app.main_window import HeimdallStudentWindow
from app.ui.theme import apply_theme, prepare_high_dpi


def prepare_application(argv: list[str]) -> QApplication:
    prepare_high_dpi()
    app = QApplication(argv)
    apply_theme(app)
    return app


if __name__ == "__main__":
    app = prepare_application(sys.argv)
    window = HeimdallStudentWindow()
    window.show()
    sys.exit(app.exec())
