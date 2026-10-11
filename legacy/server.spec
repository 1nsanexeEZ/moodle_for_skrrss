# -*- mode: python ; coding: utf-8 -*-

block_cipher = None

a = Analysis(
    ['easy2_server.py'],  # Убедитесь, что имя файла правильное
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=[
        # Основные импорты Flask и SocketIO
        'flask',
        'flask_socketio',
        'engineio',
        'socketio',
        'engineio.async_drivers.threading',  # ТОЛЬКО threading!
        
        # GUI
        'customtkinter',
        'PIL',
        'PIL._tkinter_finder',
        
        # Дополнительные
        'requests',
        'urllib3',
        'chardet',
        'idna',
        'certifi',
    ],
    hookspath=[],
    hooksconfig={},
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='Easy2Testing',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,  # Оставить консоль видимой для отладки
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon= 'i.ico'
)