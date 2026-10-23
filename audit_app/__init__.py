"""TEM Object Audit — PySide6 desktop GUI wrapping the frozen tem_object_audit analyzer.

The GUI never modifies vendor/tem_object_audit.py and never edits measurement
thresholds; it only collects dataset identity, runs the analyzer as a
subprocess, displays its outputs, and writes the Stage-4 audit ledger
(review_actions.csv) in the analyzer's exact schema.
"""
from pathlib import Path

from PySide6.QtCore import QStandardPaths

APP_DIR = Path(__file__).resolve().parent.parent
VENDOR_DIR = APP_DIR / "vendor"
ANALYZER_PATH = VENDOR_DIR / "tem_object_audit.py"
TEMPLATE_CONFIG_PATH = VENDOR_DIR / "config_TEMPLATE.json"

__version__ = "1.0.0"

# ---------------------------------------------------------------------------
# Settings location (cross-platform)
#
# Primary location: the per-user application data directory reported by
# QStandardPaths (AppLocalDataLocation) —
#   Windows : %LOCALAPPDATA%\<org>\<app>
#   macOS   : ~/Library/Application Support/<org>/<app>
#   Linux   : ~/.local/share/<org>/<app>
# This keeps settings writable even when the app itself is installed into a
# read-only location (e.g. a PyInstaller build under Program Files).
#
# Fallbacks for portable / from-source runs:
# * if QStandardPaths yields no location, use the legacy next-to-the-app
#   ``app_settings.json``;
# * if that legacy file already exists (pre-1.0 installs), it is still READ
#   until the first save migrates the settings to the primary location.
# ---------------------------------------------------------------------------

LEGACY_SETTINGS_PATH = APP_DIR / "app_settings.json"


def _settings_dir() -> Path | None:
    base = QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation)
    return Path(base) if base else None


def settings_write_path() -> Path:
    """Where new settings are saved (primary location when available)."""
    directory = _settings_dir()
    if directory is not None:
        return directory / "settings.json"
    return LEGACY_SETTINGS_PATH


def settings_read_path() -> Path:
    """Where existing settings are loaded from.

    Prefers the primary location; falls back to the legacy next-to-the-app
    file so existing users keep their stored API key after upgrading.
    """
    primary = settings_write_path()
    if primary.exists():
        return primary
    if LEGACY_SETTINGS_PATH.exists() and LEGACY_SETTINGS_PATH != primary:
        return LEGACY_SETTINGS_PATH
    return primary
