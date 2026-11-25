from app.main_window import HeimdallStudentWindow


def test_window_starts_with_server_setup_and_project_icon():
    window = HeimdallStudentWindow()
    assert window.windowTitle() == "Heimdall — студент"
    assert not window.windowIcon().isNull()
    assert window.stack.currentWidget() is window.login_screen
    assert window.login_screen.student_form.isHidden()
    assert not window.login_screen.brand_icon.pixmap().isNull()
    window.close()


def test_own_dialog_on_exam_is_not_leaving_the_test(monkeypatch):
    """«Завершить тест?» открывается поверх окна теста: это не попытка списать."""
    from PySide6.QtWidgets import QApplication, QMessageBox, QWidget

    window = HeimdallStudentWindow()
    dialog = QMessageBox(window.exam_screen)
    monkeypatch.setattr(QApplication, "activeWindow", staticmethod(lambda: dialog))
    assert window._own_dialog_active()

    stranger = QWidget()
    monkeypatch.setattr(QApplication, "activeWindow", staticmethod(lambda: stranger))
    assert not window._own_dialog_active()
    monkeypatch.setattr(QApplication, "activeWindow", staticmethod(lambda: None))
    assert not window._own_dialog_active()
    window.close()


def test_window_resizes_from_its_edges():
    from PySide6.QtCore import QPoint, Qt

    window = HeimdallStudentWindow()
    window.resize(800, 700)
    w, h = window.width(), window.height()
    assert window._resize_edges(QPoint(2, 300)) == Qt.Edge.LeftEdge
    assert window._resize_edges(QPoint(w - 2, 300)) == Qt.Edge.RightEdge
    assert window._resize_edges(QPoint(300, h - 1)) == Qt.Edge.BottomEdge
    assert window._resize_edges(QPoint(w - 1, h - 1)) == Qt.Edge.RightEdge | Qt.Edge.BottomEdge
    assert window._resize_edges(QPoint(300, 300)) == Qt.Edge(0)
    window._update_resize_cursor(QPoint(w - 1, h - 1))
    assert window.cursor().shape() == Qt.CursorShape.SizeFDiagCursor
    window._update_resize_cursor(QPoint(2, 300))
    assert window.cursor().shape() == Qt.CursorShape.SizeHorCursor
    window._update_resize_cursor(QPoint(300, 300))
    assert window.cursor().shape() == Qt.CursorShape.ArrowCursor
    assert window.size_grip.parent() is window.footer
    window.close()


def test_window_size_is_kept_between_launches():
    first = HeimdallStudentWindow()
    first.show()
    first.resize(930, 640)
    first.close()  # закрытие запоминает размер

    second = HeimdallStudentWindow()
    assert (second.width(), second.height()) == (930, 640)
    second.close()
