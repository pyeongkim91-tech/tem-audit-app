# -*- mode: python ; coding: utf-8 -*-
r"""PyInstaller spec — TEM Object Audit, one-folder build named TEMObjectAudit.

Build (from the repository root):
    pip install pyinstaller
    pyinstaller packaging/tem-audit.spec

IMPORTANT — no cross-compilation: PyInstaller produces a build for the OS
it runs on. Run this spec natively on Windows to get the Windows build and
natively on macOS to get the macOS build.

How the pieces fit together at runtime:
* ``run_app.py`` is the entry point. In a frozen build ``sys.executable``
  is this app's binary, so the GUI launches the analyzer by re-invoking
  the binary with ``--run-analyzer <script> ...`` (dispatched in
  run_app.main before Qt loads; see audit_app/runner.py).
* The frozen analyzer (``vendor/``) is bundled as data. The app locates it
  via ``audit_app.APP_DIR / "vendor"``; PyInstaller unpacks data files
  next to the frozen modules, so the relative layout is preserved.
* User settings and crop caches are NOT written next to the binary; they
  go to QStandardPaths per-user locations, so installing under
  ``C:\Program Files`` (read-only) works.
"""

import os

SPEC_DIR = os.path.dirname(os.path.abspath(SPEC))  # noqa: F821 (PyInstaller injects SPEC)
ROOT = os.path.abspath(os.path.join(SPEC_DIR, ".."))

a = Analysis(
    [os.path.join(ROOT, "run_app.py")],
    pathex=[ROOT],
    binaries=[],
    datas=[
        (os.path.join(ROOT, "vendor"), "vendor"),
        # i18n catalogs (spec v132 section 1): the compiled .qm
        # files must sit next to the audit_app package modules,
        # where audit_app.i18n.TRANSLATIONS_DIR looks for them.
        (os.path.join(ROOT, "audit_app", "translations"),
         "audit_app/translations"),
    ],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="TEMObjectAudit",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    # console=False: this is a GUI app. The analyzer subprocess is still
    # captured through QProcess pipes; the CLI-audit backends request
    # CREATE_NO_WINDOW so no console flashes on Windows.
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
    name="TEMObjectAudit",
)
