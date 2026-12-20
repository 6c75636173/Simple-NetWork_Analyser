# -*- mode: python ; coding: utf-8 -*-
# Construit un exécutable unique : pyinstaller --clean --noconfirm NetScope.spec
a = Analysis(
    ['app.py'],
    pathex=[],
    binaries=[],
    datas=[('templates', 'templates'), ('static', 'static'), ('data/oui.json', 'data')],
    hiddenimports=[],
    hookspath=[],
    runtime_hooks=[],
    excludes=['tkinter', 'pytest', 'unittest'],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name='NetScope',
    debug=False,
    strip=False,
    upx=False,          # UPX augmente les faux positifs antivirus
    runtime_tmpdir=None,
    console=True,       # fenêtre visible : permet de voir les messages et de fermer le serveur
)
