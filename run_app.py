#!/usr/bin/env python3
"""TEM Object Audit — desktop app entry point.

Run from source with the project venv:
    .venv/bin/python run_app.py        (macOS / Linux)
    .venv\\Scripts\\python run_app.py  (Windows)

Frozen (PyInstaller) builds: the GUI re-invokes this binary with
``--run-analyzer <script> <args...>`` to execute the bundled analyzer with
this same runtime (see audit_app/runner.py). That flag is dispatched
before Qt is imported.
"""
import sys


def _run_analyzer_mode(argv: list[str]) -> int:
    """Execute the bundled analyzer script in-process (frozen builds)."""
    import runpy

    script, rest = argv[0], argv[1:]
    sys.argv = [script, *rest]
    try:
        runpy.run_path(script, run_name="__main__")
    except SystemExit as exc:  # argparse errors etc. keep their exit code
        return int(exc.code or 0)
    return 0


def main() -> int:
    if len(sys.argv) > 2 and sys.argv[1] == "--run-analyzer":
        return _run_analyzer_mode(sys.argv[2:])

    from PySide6.QtCore import QLocale
    from PySide6.QtWidgets import QApplication

    from audit_app import __version__
    from audit_app.ai_audit import load_settings
    from audit_app.i18n import install_locale, resolve_startup_locale
    from audit_app.main_window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName("TEM Object Audit")
    app.setOrganizationName("tem-object-audit")
    app.setApplicationVersion(__version__)
    # spec section 1: the saved locale is applied once, BEFORE the
    # main window is constructed; a change takes effect on restart.
    settings = load_settings()
    log_lines: list[str] = []
    locale = resolve_startup_locale(
        settings.get("locale"), QLocale().name(), log_lines)
    for line in log_lines:
        print(f"[{line}]")
    install_locale(app, locale)
    app._muse_locale = locale  # introspection for tests
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
