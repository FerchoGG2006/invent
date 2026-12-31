# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

a = Analysis(
    ['app.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('database.py', '.'),
        ('api_bridge.py', '.'),
        ('utils', 'utils'),
        ('assets', 'assets'),
        ('ui', 'ui'),
    ] + collect_data_files('webview'),
    hiddenimports=[
        'webview',
        'webview.platforms.edgechromium',
        'webview.platforms.winforms',
        'clr',
        'pythonnet',
        'bottle',
        'proxy_tools',
        'PIL',
        'PIL.Image',
        'PIL.ImageGrab',
        'reportlab',
        'reportlab.platypus',
        'api_bridge',
        'utils.branding',
        'utils.printer',
        'utils.sync',
        'utils.panel',
        'reportlab.graphics.renderSVG',
        'reportlab.graphics.barcode.qr',
        'utils.pdf',
        'utils.pdf_export',
        'utils.tickets',
        'utils.fiscal',
        'utils.network',
        'utils.updater',
        'utils.ui_hotupdate',
        'utils.py_hotupdate',
        'utils.licensing',
        'openpyxl',
    ] + collect_submodules('webview') + collect_submodules('openpyxl'),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['customtkinter', 'matplotlib', 'tkinter'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

# Modo onedir (exclude_binaries=True + COLLECT):
# - Evita auto-extracción a %TEMP% (falsos positivos de Windows Defender)
# - Arranque instantáneo + WebView2 nativo de Windows 10/11
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Ronda',
    icon='assets/logo.ico',
    version='version_info.txt',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='Ronda',
)
