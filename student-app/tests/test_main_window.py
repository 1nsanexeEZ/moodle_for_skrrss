from app.main_window import HeimdallStudentWindow


def test_window_starts_with_server_setup_and_project_icon():
    window = HeimdallStudentWindow()
    assert window.windowTitle() == "Heimdall — студент"
    assert not window.windowIcon().isNull()
    assert window.stack.currentWidget() is window.login_screen
    assert window.login_screen.student_form.isHidden()
    assert not window.login_screen.brand_icon.pixmap().isNull()
    window.close()
