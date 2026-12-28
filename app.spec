# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files

a = Analysis(
    ['app.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('database.py', '.'),
        ('modules', 'modules'),
        ('utils', 'utils'),
        ('assets', 'assets'),
    ] + collect_data_files('customtkinter'),
    hiddenimports=[
        'customtkinter',
        'darkdetect',
        'PIL',
        'PIL.Image',
        'PIL.ImageOps',
        'PIL.ImageTk',
        'matplotlib',
        'matplotlib.backends.backend_tkagg',
        'reportlab',
        'reportlab.platypus',
        'utils.branding',
        'utils.printer',
        'utils.sync',
        'utils.pdf_export',
        'utils.tickets',
        'utils.fiscal',
        'utils.network',
        'utils.updater',
        'utils.licensing',
        'utils.theme',
        'utils.ui_components',
        'modules.usuarios',
        'modules.cobro_modal',
        'modules.mesas',
        'modules.pos',
        'modules.caja',
        'modules.inventario',
        'modules.proveedores',
        'modules.reportes',
        'modules.creditos',
        'modules.config',
        'modules.login_view',
        'modules.creator_panel',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

# Modo onedir (exclude_binaries=True + COLLECT):
# - Evita auto-extracción a %TEMP% (principal causa de falsos positivos de Windows Defender)
# - Arranca mucho más rápido en PCs de estancos y resto-bares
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
