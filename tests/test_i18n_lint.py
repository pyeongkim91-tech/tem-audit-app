"""i18n sink lint (spec v132 section 1.4) — static, Qt-free.

Rules enforced over the GUI modules:
1. A display-capable string literal (contains Hangul, or a space
   with length >= 4) may appear ONLY inside a trt()/tr() factory
   call, unless it is on the per-file exception list with a reason.
   Docstrings are not display strings and are skipped by position.
2. Factory arguments are string literals only (v59): no names,
   no concatenation, no f-strings — lupdate-style extraction must
   be able to see every key.
3. No f-string may be passed directly to a display sink call.
4. QMessageBox static calls take only factory output (a trt/tr
   call or a .format(...) result) — never a literal or f-string.
5. GrainView's error-frame map covers grain_core.ERROR_CODES
   exactly (registry -> template direction of the section 1.4
   gate); the reverse direction (raise sites use registered
   codes) is asserted by GrainError's own constructor.
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

GUI_MODULES = ["main_window", "config_editor", "results_view",
               "audit_view", "grain_view", "runner"]

# (module, literal) -> reason. Only literals that can never reach
# a display sink as themselves (schema names, file data, internal
# error details shown solely as %1 arguments, stylesheets...).
EXCEPTIONS = {
    ("main_window", "config JSON:"): "schema field label",
    ("main_window", "actions CSV:"): "schema field label",
    ("main_window", "JSON (*.json)"): "file-dialog filter pattern",
    ("main_window", "CSV (*.csv)"): "file-dialog filter pattern",
    ("main_window", "TEM Object Audit"): "frozen product name (window title)",
    ("config_editor", "config JSON:"): "schema field label",
    ("config_editor", "bmp_shape [rows, cols]:"): "schema field label",
    ("config_editor", "condition code"): "schema column header",
    ("config_editor", "한국어"): "language self-name (I18N_NOTES #3)",
    ("config_editor", "简体中文"): "language self-name (I18N_NOTES #3)",
    ("config_editor", "日本語"): "language self-name (I18N_NOTES #3)",
    ("config_editor", "JSON (*.json)"): "file-dialog filter pattern",
    ("audit_view", "API key:"): "schema field label",
    ("audit_view", "color: #1a5fb4;"): "stylesheet",
    ("audit_view", "background-color: #2e7d32; color: white;"): "stylesheet",
    ("audit_view", "background-color: #b03030; color: white;"): "stylesheet",
    ("audit_view", "merged doublet suspected (GUI Stage-4 audit)"):
        "ledger file data (default reason written to CSV)",
    ("grain_view", "bad boolean token: "): "internal exception detail",
    ("grain_view", "calibration range"): "internal exception detail",
    ("grain_view", "ROI crop does not match the labels shape"):
        "internal exception detail (shown as %1 data)",
    ("grain_view", "commit in progress"): "marker file data",
    ("grain_view", "i18n fail-closed: unknown grain error code "):
        "diagnostic log fragment (stderr)",
    ("grain_view", " reached GrainView; core message: "):
        "diagnostic log fragment (stderr)",
    ("grain_view", "audit save refused: this run is quarantined (audit_pair_inconsistent.json present) -- reconcile the audit pair manually before saving again"):
        "internal error detail (shown as %1 data)",
    ("grain_view", "the audit pair state changed, but the quarantine marker could not be removed ("):
        "internal error detail fragment (shown as %1 data)",
    ("grain_view", "); the run stays quarantined until audit_pair_inconsistent.json is removed manually"):
        "internal error detail fragment (shown as %1 data)",
    ("grain_view", "audit save refused: could not establish the quarantine marker ("):
        "internal error detail fragment (shown as %1 data)",
    ("grain_view", "audit pair inconsistent: restore failed ("):
        "internal error detail fragment (shown as %1 data)",
    ("grain_view", "); see audit_pair_inconsistent.json"):
        "internal error detail fragment (shown as %1 data)",
    ("grain_view", "discarded-ledger preservation failed ("):
        "internal error detail fragment (shown as %1 data)",
    ("grain_view", "discarded-ledger preservation is not byte-identical"):
        "internal error detail (shown as %1 data)",
    ("runner", "An analysis is already running."):
        "process error detail (shown as %1 data)",
}

SINK_METHODS = {
    "setText", "setTitle", "setWindowTitle", "setPlaceholderText",
    "setHorizontalHeaderLabels", "addTab", "addItem", "setItemText",
    "showMessage",
}
SINK_CTORS = {"QLabel", "QPushButton", "QCheckBox", "QRadioButton",
              "QGroupBox", "QAction", "QMenu"}


def _docstring_nodes(tree: ast.AST) -> set[int]:
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef,
                             ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.body and isinstance(node.body[0], ast.Expr) \
                    and isinstance(node.body[0].value, ast.Constant) \
                    and isinstance(node.body[0].value.value, str):
                ids.add(id(node.body[0].value))
    return ids


def _displayish(value: str) -> bool:
    if any("\uac00" <= c <= "\ud7a3" for c in value):
        return True
    return " " in value and len(value) >= 4


class _Lint(ast.NodeVisitor):
    def __init__(self, module: str, doc_ids: set[int]):
        self.module = module
        self.doc_ids = doc_ids
        self.factory_depth = 0
        self.problems: list[str] = []

    def visit_Call(self, node: ast.Call):
        func = node.func
        is_factory = isinstance(func, ast.Attribute) \
            and func.attr in ("trt", "tr")
        if is_factory:
            if not node.args or not isinstance(node.args[0], ast.Constant) \
                    or not isinstance(node.args[0].value, str):
                self.problems.append(
                    f"{self.module}:{node.lineno}: factory argument "
                    f"is not a string literal")
            self.factory_depth += 1
            self.generic_visit(node)
            self.factory_depth -= 1
            return
        # f-string straight into a sink
        sink = None
        if isinstance(func, ast.Attribute) and func.attr in SINK_METHODS:
            sink = func.attr
        elif isinstance(func, ast.Name) and func.id in SINK_CTORS:
            sink = func.id
        elif isinstance(func, ast.Attribute) and func.attr in SINK_CTORS:
            sink = func.attr
        if sink:
            for arg in node.args:
                if isinstance(arg, ast.JoinedStr):
                    self.problems.append(
                        f"{self.module}:{node.lineno}: f-string "
                        f"passed directly to sink {sink}")
        # QMessageBox statics: factory output only
        if isinstance(func, ast.Attribute) \
                and isinstance(func.value, ast.Name) \
                and func.value.id == "QMessageBox":
            for arg in node.args[1:3]:
                if isinstance(arg, (ast.Constant, ast.JoinedStr)):
                    self.problems.append(
                        f"{self.module}:{node.lineno}: QMessageBox "
                        f"static argument is not factory output")
        self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant):
        if not isinstance(node.value, str):
            return
        if id(node) in self.doc_ids or self.factory_depth:
            return
        if _displayish(node.value):
            if (self.module, node.value) not in EXCEPTIONS:
                self.problems.append(
                    f"{self.module}:{node.lineno}: display literal "
                    f"outside a factory: {node.value[:60]!r}")


def lint_module(module: str) -> list[str]:
    path = Path(__file__).resolve().parent.parent / "audit_app" / f"{module}.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    lint = _Lint(module, _docstring_nodes(tree))
    lint.visit(tree)
    return lint.problems


def error_frame_coverage() -> list[str]:
    from audit_app import grain_core

    path = Path(__file__).resolve().parent.parent / "audit_app" / "grain_view.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    keys = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "_error_frames":
            for sub in ast.walk(node):
                if isinstance(sub, ast.Dict):
                    keys = {k.value for k in sub.keys
                            if isinstance(k, ast.Constant)}
    if keys is None:
        return ["grain_view._error_frames dict not found"]
    problems = []
    missing = set(grain_core.ERROR_CODES) - keys
    extra = keys - set(grain_core.ERROR_CODES)
    if missing:
        problems.append(f"error codes without frames: {sorted(missing)}")
    if extra:
        problems.append(f"frames without registered codes: {sorted(extra)}")
    return problems


def main() -> int:
    problems: list[str] = []
    for module in GUI_MODULES:
        problems.extend(lint_module(module))
    problems.extend(error_frame_coverage())
    for p in problems:
        print("LINT:", p)
    print(f"i18n lint: {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
