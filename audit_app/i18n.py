"""Internationalization foundation (spec FEATURE_SPEC v132, section 1).

Mechanism: Qt Linguist. Source language is English; catalogs for
ko / zh_CN / ja live in ``audit_app/translations/`` as ``.ts``
sources compiled to ``.qm`` (pyside6-lupdate / pyside6-lrelease).
At startup ``run_app`` resolves the saved ``locale`` setting and
installs the matching translators; switching applies on restart.

Type discipline (spec 1.4): display sinks receive ``TranslatedText``
— a ``str`` subclass that only the tr() factories create — and raw
sinks (logs, data cells, paths) receive ``RawText``. Templates use
%1..%n placeholders; substitution happens through
``TranslatedText.format`` and a placeholder without an argument is
a hard error in every build.
"""
from __future__ import annotations

import re
from pathlib import Path

SUPPORTED_LOCALES = ("en", "ko", "zh_CN", "ja")
DEFAULT_LOCALE = "en"
TRANSLATIONS_DIR = Path(__file__).resolve().parent / "translations"

_PLACEHOLDER = re.compile(r"%(\d+)")


class TranslatedText(str):
    """A display string produced by a tr() factory.

    Only factories in this module (and the ``TrMixin.trt`` wrapper
    around ``QObject.tr``) create instances. ``format`` is the only
    sanctioned combination operation: it substitutes %1..%n with
    the given arguments (inserted literally, never rescanned) and
    raises when a placeholder has no matching argument.
    """

    __slots__ = ()

    def format(self, *args: object) -> "TranslatedText":
        template = str(self)

        def _sub(match: re.Match) -> str:
            idx = int(match.group(1))
            if idx < 1 or idx > len(args):
                raise ValueError(
                    f"i18n template placeholder %{idx} has no argument "
                    f"({len(args)} given): {template!r}")
            return str(args[idx - 1])

        return TranslatedText(_PLACEHOLDER.sub(_sub, template))


class RawText(str):
    """A string for raw sinks: file contents, subprocess output,
    paths, user data. Never a catalog key."""

    __slots__ = ()


def raw(value: object) -> RawText:
    return RawText("" if value is None else str(value))


def escape_mnemonic_data(value: object) -> str:
    """Escape a DATA argument for mnemonic sinks (buttons, menus,
    tabs): a literal & in data must not become a mnemonic marker.
    Template mnemonics are the author's/translator's business; this
    is applied to data arguments only, before substitution."""
    return str(value).replace("&", "&&")


def normalize_locale(name: str | None) -> str | None:
    """Map a QLocale-style name to a supported catalog name by
    LANGUAGE part (spec 1.2): ko_* -> ko, ja_* -> ja, zh_* -> zh_CN,
    en_* -> en. Returns None when the language is unsupported."""
    if not name:
        return None
    lang = re.split(r"[_-]", str(name).strip())[0].lower()
    if lang == "ko":
        return "ko"
    if lang == "ja":
        return "ja"
    if lang == "zh":
        return "zh_CN"
    if lang == "en":
        return "en"
    return None


def resolve_startup_locale(saved: str | None, system_name: str | None,
                           log: list[str] | None = None) -> str:
    """Startup locale (spec 1.2): the saved setting when valid,
    else the normalized system locale, else English. An unknown
    SAVED value falls back to English and leaves a log line."""
    if saved is not None and str(saved).strip() != "":
        normalized = normalize_locale(saved)
        if normalized is not None:
            return normalized
        if log is not None:
            log.append(
                f"i18n: unknown saved locale {saved!r}; falling back "
                f"to {DEFAULT_LOCALE}")
        return DEFAULT_LOCALE
    return normalize_locale(system_name) or DEFAULT_LOCALE


def catalog_paths(locale: str) -> list[Path]:
    """Catalog files to install for a locale, app catalog first.
    English (the source) needs no catalog. The Qt base catalog is
    included when the PySide6 distribution ships one for the
    locale (spec 1.1)."""
    if locale == DEFAULT_LOCALE:
        return []
    paths = []
    app_qm = TRANSLATIONS_DIR / f"app_{locale}.qm"
    if app_qm.exists():
        paths.append(app_qm)
    try:
        from PySide6.QtCore import QLibraryInfo

        qt_dir = Path(QLibraryInfo.path(
            QLibraryInfo.LibraryPath.TranslationsPath))
        qt_qm = qt_dir / f"qtbase_{locale}.qm"
        if qt_qm.exists():
            paths.append(qt_qm)
    except Exception:
        pass
    return paths


def install_locale(app, locale: str) -> list[str]:
    """Install translators for ``locale`` on the QApplication.
    Returns the list of catalog files actually loaded (for logs and
    tests). Translator objects are kept alive on the app instance.
    Native file dialogs stay OS-locale surfaces (spec 1.1)."""
    from PySide6.QtCore import QTranslator

    loaded: list[str] = []
    keep: list = getattr(app, "_i18n_translators", [])
    for path in catalog_paths(locale):
        translator = QTranslator(app)
        if translator.load(str(path)):
            app.installTranslator(translator)
            keep.append(translator)
            loaded.append(str(path))
    app._i18n_translators = keep
    return loaded


class TrMixin:
    """QObject-side factory: ``self.trt("...")`` wraps the class's
    own ``tr()`` (so lupdate context == runtime context, spec 1.4)
    and returns TranslatedText. With arguments, placeholders are
    substituted under the format() contract."""

    def trt(self, text: str, *args: object) -> TranslatedText:
        translated = TranslatedText(self.tr(text))  # type: ignore[attr-defined]
        if args:
            return translated.format(*args)
        return translated

    # Data-bearing message boxes are INSTANCES with PlainText
    # format (spec 1.4: static QMessageBox methods cannot set
    # textFormat, so they are reserved for data-free messages).
    def _box(self, icon, title: TranslatedText, body: TranslatedText):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QMessageBox

        box = QMessageBox(icon, str(title), str(body),
                          QMessageBox.StandardButton.Ok, self)  # type: ignore[arg-type]
        box.setTextFormat(Qt.TextFormat.PlainText)
        return box.exec()

    def warn_box(self, title: TranslatedText, body: TranslatedText):
        from PySide6.QtWidgets import QMessageBox

        return self._box(QMessageBox.Icon.Warning, title, body)

    def info_box(self, title: TranslatedText, body: TranslatedText):
        from PySide6.QtWidgets import QMessageBox

        return self._box(QMessageBox.Icon.Information, title, body)

    def critical_box(self, title: TranslatedText, body: TranslatedText):
        from PySide6.QtWidgets import QMessageBox

        return self._box(QMessageBox.Icon.Critical, title, body)
