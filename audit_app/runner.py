"""Subprocess runner for the frozen analyzer (QProcess wrapper).

The GUI never imports the analyzer; it executes
``<this app's python> vendor/tem_object_audit.py --config ... --dataset-root
... --out ... [--actions ...] [--bootstrap N] [--seed S]`` and streams the
child's combined stdout/stderr into the run log.

In a PyInstaller (frozen) build, ``sys.executable`` is the GUI binary
itself, not a Python interpreter; the command then becomes
``<app exe> --run-analyzer <analyzer> ...`` and run_app.py dispatches that
flag to the bundled analyzer before Qt starts. List-form arguments are
used everywhere — no shell strings — so paths with spaces or non-ASCII
(Korean) characters survive on Windows, macOS and Linux alike.
"""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, Signal

from . import ANALYZER_PATH, APP_DIR


class AnalyzerRunner(QObject):
    """Runs vendor/tem_object_audit.py via QProcess and streams its output."""

    log_line = Signal(str)
    started = Signal()
    finished = Signal(int)  # exit code, -1 when killed / failed to start

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._proc: QProcess | None = None
        self._buffer = ""
        self._kill_timer = QTimer(self)
        self._kill_timer.setSingleShot(True)
        self._kill_timer.timeout.connect(self._hard_kill)

    # -- command construction (pure; reused by headless tests) -------------

    @staticmethod
    def build_command(
        config: str | Path,
        dataset_root: str | Path,
        out: str | Path,
        actions: str | Path | None = None,
        bootstrap: int | None = None,
        seed: int | None = None,
        python: str | None = None,
    ) -> list[str]:
        if python is not None:
            launcher = [python]
        elif getattr(sys, "frozen", False):
            # PyInstaller build: re-invoke this app with the analyzer flag
            # (dispatched in run_app.main before the GUI starts).
            launcher = [sys.executable, "--run-analyzer"]
        else:
            launcher = [sys.executable]
        cmd = [
            *launcher,
            str(ANALYZER_PATH),
            "--config",
            str(config),
            "--dataset-root",
            str(dataset_root),
            "--out",
            str(out),
        ]
        if actions:
            cmd += ["--actions", str(actions)]
        if bootstrap is not None:
            cmd += ["--bootstrap", str(int(bootstrap))]
        if seed is not None:
            cmd += ["--seed", str(int(seed))]
        return cmd

    # -- lifecycle ----------------------------------------------------------

    @property
    def is_running(self) -> bool:
        return self._proc is not None and self._proc.state() != QProcess.NotRunning

    def start(
        self,
        config: str | Path,
        dataset_root: str | Path,
        out: str | Path,
        actions: str | Path | None = None,
        bootstrap: int | None = None,
        seed: int | None = None,
    ) -> None:
        if self.is_running:
            raise RuntimeError("An analysis is already running.")
        cmd = self.build_command(config, dataset_root, out, actions, bootstrap, seed)
        self.log_line.emit("$ " + " ".join(f'"{c}"' if " " in c else c for c in cmd))
        proc = QProcess(self)
        proc.setProcessChannelMode(QProcess.MergedChannels)
        # The GUI decodes child output as UTF-8; on locale-codec systems
        # (e.g. cp949 Windows) the child Python would otherwise emit
        # locale bytes. Pin the child's stdio to UTF-8.
        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONIOENCODING", "utf-8")
        env.insert("PYTHONUTF8", "1")
        proc.setProcessEnvironment(env)
        proc.setWorkingDirectory(str(APP_DIR))
        proc.readyRead.connect(self._on_ready_read)
        proc.finished.connect(self._on_finished)
        proc.errorOccurred.connect(self._on_error)
        self._proc = proc
        self._buffer = ""
        proc.start(cmd[0], cmd[1:])
        self.started.emit()

    def cancel(self) -> None:
        """Ask the child to terminate; force-kill after a short grace period."""
        if self.is_running:
            self.log_line.emit(self.tr("[GUI] Cancel requested — terminating the process..."))
            self._proc.terminate()
            self._kill_timer.start(3000)

    def _hard_kill(self) -> None:
        if self.is_running:
            self._proc.kill()

    # -- QProcess plumbing ---------------------------------------------------

    def _on_ready_read(self) -> None:
        data = bytes(self._proc.readAll()).decode("utf-8", errors="replace")
        self._buffer += data
        while "\n" in self._buffer:
            line, self._buffer = self._buffer.split("\n", 1)
            self.log_line.emit(line.rstrip("\r"))

    def _on_finished(self, exit_code: int, _status) -> None:
        if self._buffer.strip():
            self.log_line.emit(self._buffer.strip())
            self._buffer = ""
        self._kill_timer.stop()
        self.finished.emit(int(exit_code))

    def _on_error(self, error) -> None:
        if error == QProcess.FailedToStart:
            self.log_line.emit(self.tr("[GUI] The process failed to start."))
            self.finished.emit(-1)
