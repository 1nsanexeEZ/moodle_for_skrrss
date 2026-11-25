from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractItemView

from app.models import Grade, StudentSession
from app.ui.dashboard_screen import DashboardScreen


def test_grade_click_does_not_highlight_or_jump(qapp):
    """Щелчок по оценке не подсвечивает строку зелёным и не прокручивает список рывком."""
    screen = DashboardScreen()
    screen.resize(900, 760)
    screen.show()
    session = StudentSession("t", 1, 1, "Иванов Иван", "333", "")
    grades = [Grade(5, f"Тест № {index}", "Молодец", "test", "") for index in range(5)]
    screen.render(session, [], grades)
    qapp.processEvents()

    grades_list = screen.grades_list
    assert grades_list.verticalScrollMode() == QAbstractItemView.ScrollMode.ScrollPerPixel
    scroll = grades_list.verticalScrollBar()
    for row in range(grades_list.count()):
        rect = grades_list.visualItemRect(grades_list.item(row))
        if not grades_list.viewport().rect().contains(rect.center()):
            continue
        QTest.mouseClick(grades_list.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())
        qapp.processEvents()
        assert scroll.value() == 0
    assert grades_list.selectedItems() == []
    assert grades_list.item(0).toolTip() == "Молодец"
    screen.close()
