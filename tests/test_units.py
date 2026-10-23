#!/usr/bin/env python3
"""Headless unit tests for the TEM Object Audit GUI support modules.

Run:  .venv/bin/python tests/test_units.py
Covers:
  1. actions_io round-trip, re-read exactly the way the analyzer reads it
     (pandas read_csv + dropna(how="all")), plus a centroid-matching check
     mirroring analyzer.apply_actions() semantics (nearest centroid, <=12px).
  2. ai_audit verdict parsing (pure JSON, fenced JSON, JSON-in-prose,
     decision aliases, garbage -> VerdictError) and the MockAIClient flow.
  3. ai_audit prompt contains the RUNBOOK Stage-4 discriminator substance.
  4. CLI detection returns the expected dict shape.
  5. runner.build_command produces the analyzer CLI from the spec.
"""
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Windows consoles/pipes default to the locale codec (e.g. cp949), which
# cannot encode the em-dash used in result lines; force UTF-8 output.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from audit_app import actions_io, ai_audit
from audit_app.runner import AnalyzerRunner

FAILURES = []


def check(name: str, condition: bool, detail: str = "") -> None:
    status = "PASS" if condition else "FAIL"
    print(f"[{status}] {name}" + (f" — {detail}" if detail and not condition else ""))
    if not condition:
        FAILURES.append(name)


# ---------------------------------------------------------------- 1. ledger
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "01_OBJECT_AUDIT" / "review_actions.csv"
    rows = [
        {
            "action": "force_reject",
            "image_key": "2-5",
            "y": 123.4,
            "x": 456.7,
            "reason": "two bright cores with neck — merged doublet",
            "review_actor": "gui-manual",
        },
        {
            "action": "force_reject",
            "image_key": "1-3",
            "y": 10.0,
            "x": 20.5,
            "reason": "merged doublet suspected (GUI Stage-4 audit)",
            "review_actor": "gui-ai-api",
        },
    ]
    actions_io.write_actions(path, rows)
    # Re-read EXACTLY like vendor/tem_object_audit.py main() does:
    reread = pd.read_csv(path).dropna(how="all")
    check(
        "ledger header order",
        list(reread.columns) == ["action", "image_key", "y", "x", "reason", "review_actor"],
        f"got {list(reread.columns)}",
    )
    check("ledger row count", len(reread) == 2, f"got {len(reread)}")
    check(
        "ledger values",
        str(reread.iloc[0]["image_key"]) == "2-5"
        and float(reread.iloc[0]["y"]) == 123.4
        and float(reread.iloc[0]["x"]) == 456.7
        and str(reread.iloc[0]["action"]) == "force_reject",
    )
    # apply_actions()-style targeting: nearest centroid within 12 px.
    centroids = pd.DataFrame(
        {"centroid_y_px": [120.0, 300.0], "centroid_x_px": [450.0, 100.0]}
    )
    action = reread.iloc[0]
    dist = np.sqrt(
        (centroids["centroid_y_px"] - float(action["y"])) ** 2
        + (centroids["centroid_x_px"] - float(action["x"])) ** 2
    )
    check(
        "ledger centroid targeting (<=12 px rule)",
        int(np.argmin(dist)) == 0 and float(dist.min()) <= 12,
        f"min dist {float(dist.min()):.2f}",
    )
    # Empty ledger round-trip (what the analyzer creates on a first run).
    empty_path = Path(tmp) / "empty.csv"
    actions_io.write_actions(empty_path, [])
    empty = pd.read_csv(empty_path).dropna(how="all")
    check(
        "empty ledger schema",
        list(empty.columns) == actions_io.COLUMNS and len(empty) == 0,
    )
    # actions_io.read_actions agrees.
    via_helper = actions_io.read_actions(path)
    check("read_actions helper", len(via_helper) == 2)

# ------------------------------------------------------------- 2. AI parsing
cases = [
    ('{"decision": "keep", "reason": "uniform bright square, single core"}', "keep"),
    ('{"decision": "force_reject", "reason": "two cores, neck valley"}', "force_reject"),
    ('```json\n{"decision": "reject", "reason": "doublet"}\n```', "force_reject"),
    (
        'After inspecting the crop, my verdict is '
        '{"decision": "keep", "reason": "single core"} as requested.',
        "keep",
    ),
    ('{"decision":"FORCE REJECT","reason":"merged"}', "force_reject"),
]
for i, (raw, expected) in enumerate(cases):
    try:
        verdict = ai_audit.parse_verdict(raw)
        check(f"parse_verdict case {i}", verdict["decision"] == expected,
              f"got {verdict}")
    except Exception as exc:
        check(f"parse_verdict case {i}", False, f"raised {exc}")
try:
    ai_audit.parse_verdict("I cannot decide, sorry.")
    check("parse_verdict garbage raises", False, "no exception")
except ai_audit.VerdictError:
    check("parse_verdict garbage raises", True)

mock = ai_audit.MockAIClient(
    [
        '{"decision": "force_reject", "reason": "two cores"}',
        '{"decision": "keep", "reason": "cuboid"}',
    ]
)
v1 = mock.audit("crop1.png", {"image_key": "1-1"})
v2 = mock.audit("crop2.png", {"image_key": "1-2"})
v3 = mock.audit("crop3.png", {"image_key": "1-3"})  # reuses last response
check(
    "MockAIClient flow",
    v1["decision"] == "force_reject"
    and v2["decision"] == "keep"
    and v3["decision"] == "keep"
    and len(mock.calls) == 3,
)

# ------------------------------------------------------------ 3. prompt text
prompt = ai_audit.build_prompt(
    {"image_key": "2-5", "equivalent_diameter_nm": 9.4, "feret_aspect_ratio": 1.83}
)
for needle in [
    "cuboidal",
    "Low circularity alone is NOT a reason to reject",
    "two distinct bright cores",
    "neck",
    "1.6",
    "1.4x the condition median",
    '{"decision": "keep" or "force_reject"',
    "JSON ONLY",
    "2-5",
]:
    check(f"prompt contains {needle!r}", needle in prompt)

# ------------------------------------------------------------- 4. CLI detect
found = ai_audit.available_clis()
check(
    "available_clis shape",
    set(found.keys()) == {"claude", "codex"}
    and all(v is None or isinstance(v, str) for v in found.values()),
    f"got {found}",
)

# ------------------------------------------------------------ 5. runner cmd
cmd = AnalyzerRunner.build_command(
    "cfg.json", "/data/root", "/data/out",
    actions="/data/out/01_OBJECT_AUDIT/review_actions.csv",
    bootstrap=200, seed=42, python="/venv/bin/python",
)
check(
    "build_command shape",
    cmd[0] == "/venv/bin/python"
    and cmd[1].replace("\\", "/").endswith("vendor/tem_object_audit.py")
    and cmd[2:] == [
        "--config", "cfg.json",
        "--dataset-root", "/data/root",
        "--out", "/data/out",
        "--actions", "/data/out/01_OBJECT_AUDIT/review_actions.csv",
        "--bootstrap", "200",
        "--seed", "42",
    ],
    f"got {cmd}",
)

# --------------------------------------- 6. cross-platform pass (2026-10-23)
from audit_app import settings_read_path, settings_write_path

read_p = settings_read_path()
write_p = settings_write_path()
check(
    "settings paths resolve",
    isinstance(read_p, Path) and isinstance(write_p, Path) and write_p.name == "settings.json",
    f"read={read_p} write={write_p}",
)
pos_cmd = ["C:\\Users\\kim\\AppData\\Roaming\\npm\\claude.cmd", "-p", "prompt"]
check(
    "windows .cmd shim wrapped",
    ai_audit.wrap_windows_shim(pos_cmd, platform="win32") == ["cmd", "/c", *pos_cmd],
)
check(
    "windows .exe not wrapped",
    ai_audit.wrap_windows_shim(["C:\\tools\\codex.exe", "exec"], platform="win32")
    == ["C:\\tools\\codex.exe", "exec"],
)
check(
    "posix never wraps shims",
    ai_audit.wrap_windows_shim(["/usr/bin/claude.cmd", "-p"], platform="linux")
    == ["/usr/bin/claude.cmd", "-p"]
    and ai_audit.wrap_windows_shim(["/usr/bin/claude.cmd", "-p"], platform="darwin")
    == ["/usr/bin/claude.cmd", "-p"],
)
# Settings round-trip lands in the (writable) primary location.
saved = ai_audit.save_settings({"provider": "anthropic", "model": "m-test"})
check(
    "settings save/load round-trip",
    saved == write_p
    and ai_audit.load_settings()["provider"] == "anthropic"
    and ai_audit.load_settings()["model"] == "m-test",
    f"saved={saved}",
)

print()
if FAILURES:
    print(f"FAILED: {len(FAILURES)} check(s): {FAILURES}")
    sys.exit(1)
print("ALL UNIT TESTS PASSED")
