import sys

from PySide6.QtWidgets import QApplication

from app.main_window import HeimdallStudentWindow


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = HeimdallStudentWindow()
    window.show()
    sys.exit(app.exec())
