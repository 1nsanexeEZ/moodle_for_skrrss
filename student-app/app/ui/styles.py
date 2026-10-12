APP_STYLES = """
* { font-family: "Segoe UI"; }
QWidget { background: #f3f6fb; color: #142033; }
QFrame#hero { background: #10253b; border-radius: 20px; }
QFrame#formCard, QFrame#summaryCard, QFrame#gradeCard {
    background: #ffffff; border: 1px solid #e3e9f1; border-radius: 18px;
}
QLabel { color: #17253a; background: transparent; }
QLabel#brandTitle { color: white; font-size: 23px; font-weight: 700; }
QLabel#heroTitle { color: white; font-size: 25px; font-weight: 700; }
QLabel#heroSubtitle { color: #a9bbcf; font-size: 14px; }
QLabel#pageTitle { color: #15253a; font-size: 25px; font-weight: 700; }
QLabel#subtitle, QLabel#fieldHint { color: #728198; font-size: 13px; }
QLabel#sectionTitle { color: #20324b; font-size: 15px; font-weight: 700; }
QLabel#status { color: #66758c; font-size: 13px; }
QLabel#status[error="true"] { color: #b54748; }
QLabel#eyebrow { color: #97abc1; font-size: 10px; font-weight: 700; letter-spacing: 2px; }
QLabel#gradeValue { color: #127e76; font-size: 19px; font-weight: 800; }
QLabel#emptyState { color: #77869a; padding: 30px; }
QLineEdit {
    background: #f8fafc; color: #15253a; border: 1px solid #dbe3ed;
    border-radius: 10px; padding: 0 12px; min-height: 42px; selection-background-color: #138e87;
}
QLineEdit:focus { background: white; border: 1px solid #168f88; }
QLineEdit:disabled { color: #a5b0bf; background: #f1f4f8; }
QPushButton {
    background: #138d85; color: white; border: none; border-radius: 10px;
    padding: 0 18px; min-height: 44px; font-size: 14px; font-weight: 700;
}
QPushButton:hover { background: #087970; }
QPushButton:disabled { background: #a6c9c6; color: #f3f8f7; }
QPushButton#secondary {
    background: #edf2f7; color: #31445d; border: 1px solid #dce4ed;
}
QPushButton#secondary:hover { background: #e3ebf3; }
QPushButton#linkButton {
    color: #137f78; background: transparent; border: none; min-height: 30px; padding: 0 6px;
}
QPushButton#linkButton:hover { color: #075e59; }
QScrollArea { border: none; background: transparent; }
QListWidget { border: none; background: transparent; outline: none; }
QListWidget::item {
    background: #f8fafc; border: 1px solid #e9eef4; border-radius: 10px;
    padding: 13px; margin: 3px 0;
}
QListWidget::item:selected { border: 1px solid #85c9c1; background: #eef9f7; }
QFrame#divider { background: #e8edf3; max-height: 1px; }
"""
