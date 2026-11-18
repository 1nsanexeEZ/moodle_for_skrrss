from app.radio.emulator import EMULATOR_FILE, bundled_emulator, install_emulator, prepare_page


def test_emulator_is_bundled_with_the_app():
    html = bundled_emulator().read_text(encoding="utf-8")

    assert "<title>Эмулятор Р-161А-2М</title>" in html
    assert 'id="comm-dlg"' in html


def test_page_tells_bridge_is_built_in_and_hides_download_steps():
    page = prepare_page(bundled_emulator().read_text(encoding="utf-8"))

    assert "Мост «Эфир» встроен в приложение Heimdall" in page
    assert "На каждом компьютере должна работать маленькая программа" not in page
    assert page.count('id="heimdall-air"') == 1
    assert page.index('id="heimdall-air"') < page.index("</head>")


def test_unknown_emulator_version_is_left_working():
    html = "<html><head><title>x</title></head><body></body></html>"

    page = prepare_page(html)

    assert page.startswith("<html><head><title>x</title><style")
    assert prepare_page(page) == page


def test_install_writes_page_once_and_keeps_the_same_path(tmp_path):
    source = tmp_path / "src.html"
    source.write_text("<html><head></head><body>Р-161</body></html>", encoding="utf-8")
    target_dir = tmp_path / "Heimdall" / "r161"

    page = install_emulator(source, target_dir)
    modified = page.stat().st_mtime_ns
    again = install_emulator(source, target_dir)

    assert page == again == target_dir / EMULATOR_FILE
    assert again.stat().st_mtime_ns == modified
    assert "Р-161" in page.read_text(encoding="utf-8")
    assert not list(target_dir.glob("*.tmp"))
