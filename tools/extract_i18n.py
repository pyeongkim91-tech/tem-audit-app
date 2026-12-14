#!/usr/bin/env python3
"""Extract trt()/tr() literal sources into Qt .ts catalogs.

pyside6-lupdate only recognizes tr()/translate() call names, while
this codebase's factory is TrMixin.trt (spec v132 section 1.4:
factory arguments are string literals only, so a static AST scan
recovers the complete inventory). Context = the enclosing class
name, matching QObject.tr's runtime context.

Existing translations are preserved for unchanged (context,
source) pairs; messages no longer in the code are dropped.
"""
from __future__ import annotations

import ast
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCES = sorted((ROOT / "audit_app").glob("*.py")) + [ROOT / "run_app.py"]
TS_DIR = ROOT / "audit_app" / "translations"
LOCALES = {"ko": "ko", "zh_CN": "zh_CN", "ja": "ja"}


class _Scan(ast.NodeVisitor):
    def __init__(self, filename: str):
        self.filename = filename
        self.class_stack: list[str] = []
        self.found: dict[tuple[str, str], list[int]] = {}

    def visit_ClassDef(self, node: ast.ClassDef):
        self.class_stack.append(node.name)
        self.generic_visit(node)
        self.class_stack.pop()

    def visit_Call(self, node: ast.Call):
        func = node.func
        if isinstance(func, ast.Attribute) and func.attr in ("trt", "tr"):
            if node.args and isinstance(node.args[0], ast.Constant) \
                    and isinstance(node.args[0].value, str):
                context = self.class_stack[-1] if self.class_stack else ""
                key = (context, node.args[0].value)
                self.found.setdefault(key, []).append(node.lineno)
        self.generic_visit(node)


def inventory() -> dict[tuple[str, str], list[tuple[str, int]]]:
    inv: dict[tuple[str, str], list[tuple[str, int]]] = {}
    for path in SOURCES:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        scan = _Scan(path.name)
        scan.visit(tree)
        for (context, source), lines in scan.found.items():
            import os

            rel = os.path.relpath(path, TS_DIR)
            inv.setdefault((context, source), []).extend(
                (rel, ln) for ln in lines)
    return inv


def _load_existing(ts_path: Path) -> dict[tuple[str, str], str]:
    if not ts_path.exists():
        return {}
    out = {}
    tree = ET.parse(ts_path)
    for ctx in tree.getroot().iter("context"):
        name = ctx.findtext("name") or ""
        for msg in ctx.iter("message"):
            src = msg.findtext("source") or ""
            tr = msg.find("translation")
            if tr is not None and tr.get("type") != "unfinished" \
                    and (tr.text or ""):
                out[(name, src)] = tr.text
    return out


def write_ts(locale: str, inv, existing) -> Path:
    ts = ET.Element("TS", {"version": "2.1", "language": LOCALES[locale]})
    by_context: dict[str, list] = {}
    for (context, source), locs in sorted(inv.items()):
        by_context.setdefault(context, []).append((source, locs))
    for context, messages in by_context.items():
        ctx_el = ET.SubElement(ts, "context")
        ET.SubElement(ctx_el, "name").text = context
        for source, locs in messages:
            msg = ET.SubElement(ctx_el, "message")
            for fname, line in locs:
                ET.SubElement(msg, "location",
                              {"filename": fname, "line": str(line)})
            ET.SubElement(msg, "source").text = source
            tr = ET.SubElement(msg, "translation")
            prev = existing.get((context, source))
            if prev:
                tr.text = prev
            else:
                tr.set("type", "unfinished")
    path = TS_DIR / f"app_{locale}.ts"
    ET.indent(ts, space="    ")
    body = ET.tostring(ts, encoding="unicode")
    path.write_text('<?xml version="1.0" encoding="utf-8"?>\n'
                    '<!DOCTYPE TS>\n' + body + "\n", encoding="utf-8")
    return path


def main() -> int:
    inv = inventory()
    print(f"inventory: {len(inv)} messages, "
          f"{len({c for c, _ in inv})} contexts")
    for locale in LOCALES:
        existing = _load_existing(TS_DIR / f"app_{locale}.ts")
        path = write_ts(locale, inv, existing)
        kept = sum(1 for k in inv if k in existing)
        print(f"{path.name}: kept {kept} translations, "
              f"{len(inv) - kept} unfinished")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
