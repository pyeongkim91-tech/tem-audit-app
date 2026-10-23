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

    from PySide6.QtWidgets import QApplication

    from audit_app import __version__
    from audit_app.main_window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName("TEM Object Audit")
    app.setOrganizationName("tem-object-audit")
    app.setApplicationVersion(__version__)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
