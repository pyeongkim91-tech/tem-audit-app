"""i18n unit + catalog gates (spec v132 sections 1 and 6).

Qt-free: locale normalization/resolution, the TranslatedText
format contract, settings coexistence round-trips, and the
catalog completeness gate (every extracted message present and
finished in every locale, placeholder parity, .qm built).
The GUI render smoke across locales runs with the Mac suites
(offscreen Qt), not here.
"""
from __future__ import annotations

import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from audit_app import ai_audit  # noqa: E402
from audit_app.i18n import (  # noqa: E402
    SUPPORTED_LOCALES,
    TranslatedText,
    normalize_locale,
    resolve_startup_locale,
)

ROOT = Path(__file__).resolve().parent.parent
TS_DIR = ROOT / "audit_app" / "translations"
FAILURES: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    if not cond:
        FAILURES.append(f"{name}: {detail}")


def test_normalize() -> None:
    cases = {
        "ko_KR": "ko", "ko": "ko", "ja_JP": "ja", "zh": "zh_CN",
        "zh_TW": "zh_CN", "zh-Hans-CN": "zh_CN", "en_US": "en",
        "en": "en", "fr_FR": None, "": None, None: None,
    }
    for given, want in cases.items():
        check("normalize", normalize_locale(given) == want,
              f"{given!r} -> {normalize_locale(given)!r} != {want!r}")


def test_resolve() -> None:
    log: list[str] = []
    check("resolve saved", resolve_startup_locale("ja", "ko_KR") == "ja")
    check("resolve system", resolve_startup_locale("", "ko_KR") == "ko")
    check("resolve system zh", resolve_startup_locale(None, "zh_TW") == "zh_CN")
    check("resolve default", resolve_startup_locale(None, "fr_FR") == "en")
    got = resolve_startup_locale("xx_YY", "ko_KR", log)
    check("resolve unknown saved -> en", got == "en")
    check("resolve unknown saved logs", len(log) == 1 and "xx_YY" in log[0])


def test_format_contract() -> None:
    t = TranslatedText("a %2 b %1 c %1")
    check("format reorder+repeat", t.format("X", "Y") == "a Y b X c X")
    check("format keeps type", isinstance(t.format("X", "Y"), TranslatedText))
    # an argument that looks like a placeholder is inserted literally
    check("format no rescan", TranslatedText("%1").format("%2") == "%2")
    try:
        TranslatedText("a %2").format("X")
        check("format missing arg raises", False, "no exception")
    except ValueError:
        pass
    # extra arguments are allowed (a translation may drop a slot)
    check("format extra args", TranslatedText("a").format("X") == "a")


def test_settings_coexistence(tmp: Path) -> None:
    target = tmp / "settings.json"
    ai_audit.settings_write_path = lambda: target  # type: ignore
    ai_audit.settings_read_path = lambda: target  # type: ignore
    # order 1: locale saved, then AI settings saved
    s = ai_audit.load_settings()
    check("locale key present", "locale" in s)
    s["locale"] = "ko"
    ai_audit.save_settings(s)
    s2 = ai_audit.load_settings()
    s2.update({"provider": "anthropic", "model": "m", "api_key": "k"})
    ai_audit.save_settings(s2)
    back = ai_audit.load_settings()
    check("order1 locale kept", back["locale"] == "ko")
    check("order1 ai kept", back["provider"] == "anthropic"
          and back["api_key"] == "k")
    # order 2: a stale writer dict (no AI keys) must not erase them
    ai_audit.save_settings({"locale": "ja"})
    back = ai_audit.load_settings()
    check("order2 locale kept", back["locale"] == "ja")
    check("order2 ai kept", back["provider"] == "anthropic"
          and back["api_key"] == "k" and back["model"] == "m")


def _ts_messages(path: Path):
    tree = ET.parse(path)
    out = {}
    unfinished = 0
    for ctx in tree.getroot().iter("context"):
        name = ctx.findtext("name") or ""
        for msg in ctx.iter("message"):
            src = msg.findtext("source") or ""
            tr = msg.find("translation")
            text = (tr.text or "") if tr is not None else ""
            if tr is None or tr.get("type") == "unfinished" or not text:
                unfinished += 1
            out[(name, src)] = text
    return out, unfinished


def test_catalogs() -> None:
    sys.path.insert(0, str(ROOT / "tools"))
    from extract_i18n import inventory

    inv = inventory()
    check("inventory nonempty", len(inv) > 200, str(len(inv)))
    for locale in SUPPORTED_LOCALES:
        if locale == "en":
            continue
        ts = TS_DIR / f"app_{locale}.ts"
        qm = TS_DIR / f"app_{locale}.qm"
        check(f"{locale} ts exists", ts.exists())
        check(f"{locale} qm exists", qm.exists() and qm.stat().st_size > 0)
        messages, unfinished = _ts_messages(ts)
        check(f"{locale} zero unfinished", unfinished == 0, str(unfinished))
        missing = set(inv) - set(messages)
        check(f"{locale} covers inventory", not missing,
              f"{len(missing)} missing, e.g. {sorted(missing)[:2]}")
        for (ctx, src), text in messages.items():
            want = set(re.findall(r"%\d+", src))
            got = set(re.findall(r"%\d+", text))
            check(f"{locale} placeholders {ctx}", want == got,
                  f"{src[:40]!r}: {want} vs {got}")


def main() -> int:
    import tempfile

    test_normalize()
    test_resolve()
    test_format_contract()
    with tempfile.TemporaryDirectory() as td:
        test_settings_coexistence(Path(td))
    test_catalogs()
    for f in FAILURES:
        print("FAIL:", f)
    print(f"i18n units: {len(FAILURES)} failures")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
