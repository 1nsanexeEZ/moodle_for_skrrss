APP_STYLES = """
QWidget {
    background-color: #0f172a;
    color: #e2e8f0;
    font-family: 'Segoe UI';
}

QLabel {
    color: #e2e8f0;
}

QLineEdit, QComboBox, QSpinBox {
    background-color: #111827;
    border: 1px solid #334155;
    border-radius: 10px;
    padding: 8px 10px;
    min-height: 36px;
    color: #f8fafc;
}

QLineEdit:focus, QComboBox:focus, QSpinBox:focus {
    border: 1px solid #38bdf8;
}

QPushButton {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #38bdf8, stop:1 #0ea5e9);
    color: #082f49;
    border: none;
    border-radius: 10px;
    padding: 10px 18px;
    font-weight: 700;
}

QPushButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #7dd3fc, stop:1 #38bdf8);
}

QPushButton:disabled {
    background: #475569;
    color: #cbd5e1;
}

QFrame.card {
    background-color: #111827;
    border: 1px solid #1f2937;
    border-radius: 14px;
}

QListWidget {
    background-color: #0f172a;
    border: 1px solid #1f2937;
    border-radius: 12px;
    padding: 8px;
}

QListWidget::item {
    padding: 10px 12px;
    border-radius: 8px;
    margin: 2px 0px;
}

QListWidget::item:selected {
    background: #0f766e;
    color: #ecfeff;
}

QLabel#title {
    font-size: 28px;
    font-weight: 700;
    color: #f8fafc;
}

QLabel#subtitle {
    color: #94a3b8;
    font-size: 13px;
}

QLabel#infoBadge {
    background-color: #082f49;
    color: #bae6fd;
    border-radius: 8px;
    padding: 8px 10px;
    font-weight: 600;
}
"""
