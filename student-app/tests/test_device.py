from PySide6.QtCore import QByteArray, QSettings

from app import device


def test_id_is_stable_and_depends_on_computer_name(monkeypatch):
    monkeypatch.setattr(device.QSysInfo, "machineUniqueId", lambda: QByteArray(b"guid-1"))
    monkeypatch.setattr(device.QSysInfo, "machineHostName", lambda: "КЛАСС-1")
    first = device.device_identity()
    assert first == device.device_identity()
    assert first[1] == "КЛАСС-1"
    # Компьютеры, разлитые с одного образа: идентификатор один, имена разные.
    monkeypatch.setattr(device.QSysInfo, "machineHostName", lambda: "КЛАСС-2")
    assert device.device_identity()[0] != first[0]


def test_fallback_is_a_uuid_kept_in_settings(monkeypatch, tmp_path):
    QSettings.setPath(QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path))
    monkeypatch.setattr(device.QSysInfo, "machineUniqueId", lambda: QByteArray())
    monkeypatch.setattr(device.QSysInfo, "machineHostName", lambda: "pc")
    first, name = device.device_identity()
    assert first and name == "pc"
    assert device.device_identity()[0] == first
