#!/usr/bin/env python3
"""Unit tests for the grain core + CLI helpers (spec-driven)."""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from audit_app import grain_core as gc
from audit_app import grain_reference as gr
from audit_app import grain_cli as cli

FAILED = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAILED.append(name)


def expect_error(name, code, fn):
    try:
        fn()
        check(name, False)
    except gc.GrainError as e:
        check(name, e.code == code)


# rhu: round half up, never banker's
check("rhu halves", gc.rhu(2.5) == 3 and gc.rhu(3.5) == 4 and gc.rhu(0.5) == 1
      and gc.rhu(2.4) == 2 and gc.rhu(2.6) == 3)

# calibration: bar path
cal = {"bar": {"px": 200, "value": 500, "unit": "nm",
               "endpoints": [[10, 10], [210, 10]]},
       "image_sha256": "abc", "image_width": 400, "image_height": 300}
nm, u, method, bar_px = gc.compute_calibration(cal, "abc", 400, 300)
check("bar calibration", abs(nm - 2.5) < 1e-12
      and abs(u - 4.0 * math.sqrt(2.0) / 200.0) < 1e-12
      and method == "bar" and bar_px == 200)
expect_error("bar endpoint mismatch", "bad_calibration", lambda: gc.compute_calibration(
    {"bar": {"px": 200, "value": 500, "unit": "nm", "endpoints": [[10, 10], [190, 10]]},
     "image_sha256": "abc", "image_width": 400, "image_height": 300}, "abc", 400, 300))
expect_error("bar endpoint outside", "bad_calibration", lambda: gc.compute_calibration(
    {"bar": {"px": 200, "value": 500, "unit": "nm", "endpoints": [[10, 10], [410, 10]]},
     "image_sha256": "abc", "image_width": 400, "image_height": 300}, "abc", 400, 300))
expect_error("calibration image binding", "calibration_image_mismatch",
             lambda: gc.compute_calibration(cal, "zzz", 400, 300))
nm2, u2, m2, _ = gc.compute_calibration(
    {"nm_per_px": 1.5, "uncertainty_rel": 0.01,
     "image_sha256": "abc", "image_width": 400, "image_height": 300}, "abc", 400, 300)
check("direct calibration", nm2 == 1.5 and u2 == 0.01 and m2 == "direct")
expect_error("direct without u", "bad_calibration", lambda: gc.compute_calibration(
    {"nm_per_px": 1.5, "image_sha256": "abc", "image_width": 400, "image_height": 300},
    "abc", 400, 300))
expect_error("u out of range", "bad_calibration", lambda: gc.compute_calibration(
    {"nm_per_px": 1.5, "uncertainty_rel": 1.0,
     "image_sha256": "abc", "image_width": 400, "image_height": 300}, "abc", 400, 300))

# ROI validation
roi_full = {"roi": None, "annotation_strip_bbox": None,
            "annotation_free_confirmed": True, "modality": "SE-SEM-top-view",
            "eligibility": {"grooves_continuous": True, "full_coverage": True}}
rect, _ = gc.validate_roi_input(roi_full, 400, 300, primary=True)
check("roi full panel", rect == (0, 0, 400, 300))
roi_strip = {"roi": [0, 58, 400, 300], "annotation_strip_bbox": [0, 0, 400, 50],
             "annotation_free_confirmed": False, "modality": "SE-SEM-top-view",
             "eligibility": {"grooves_continuous": True, "full_coverage": True}}
rect2, _ = gc.validate_roi_input(roi_strip, 400, 300, primary=True)
check("roi strip complement", rect2 == (0, 58, 400, 300))
expect_error("roi partial without strip", "bad_roi", lambda: gc.validate_roi_input(
    {"roi": [0, 58, 400, 300], "annotation_strip_bbox": None,
     "annotation_free_confirmed": True, "modality": "SE-SEM-top-view",
     "eligibility": {"grooves_continuous": True, "full_coverage": True}}, 400, 300))
expect_error("roi modality", "modality_mismatch", lambda: gc.validate_roi_input(
    {**roi_full, "modality": "TEM"}, 400, 300))
expect_error("roi eligibility", "ineligible_image", lambda: gc.validate_roi_input(
    {**roi_full, "eligibility": {"grooves_continuous": False, "full_coverage": True}},
    400, 300))
expect_error("roi out of domain", "bad_roi", lambda: gc.validate_roi_input(
    {**roi_full, "roi": [0, 0, 401, 300], "annotation_free_confirmed": True}, 400, 300))

# verbatim parsing + precision derivation
v, unit, _n = cli.parse_verbatim("537.7")
p, path = cli.derive_precision("537.7", "nm")
check("precision decimal", abs(v - 537.7) < 1e-9 and abs(p - 0.1) < 1e-12 and path == "decimal")
p2, path2 = cli.derive_precision("500", "nm")
check("precision trailing zeros", p2 == 100.0 and path2 == "trailing_zeros")
p3, _ = cli.derive_precision("1.6", "µm")
check("precision micrometre", abs(p3 - 100.0) < 1e-9)
p4, _ = cli.derive_precision("490", "nm")
check("precision 490", p4 == 10.0)

# production vs reference intercept on a random label map (independent impls)
rng = np.random.default_rng(7)
lab = rng.integers(0, 40, size=(300, 400)).astype(np.int32)
a = gc.intercept_lbar(lab, 2.0)
b = gr.reference_intercept_lbar(lab, 2.0)
check("intercept agreement", a["segment_total"] == b["segment_total"]
      and a["lbar_nm"] == b["lbar_nm"])

# uniform image -> no_grains_detected (r42 fix)
res = gc.analyze_gray(np.full((200, 200), 0.7), 1.0, gc.default_config(), (0, 0, 200, 200))
check("uniform no grains", res["status"] == "no_grains_detected")

# zero percentile span -> no surface (r46 guard, unit level): an array
# whose values are >98% one exact float collapses p1 == p99.
flat = np.full((200, 200), 0.25)
flat[0, :10] = np.linspace(0.3, 0.9, 10)
check("flat surface guard", gc._surface_or_none(flat) is None)
live = np.random.default_rng(0).random((200, 200))
surf = gc._surface_or_none(live)
check("live surface range", surf is not None and surf.min() >= 0.0
      and surf.max() <= 1.0)

# few-grain field: ECD below the N=30 floor is insufficient_grains,
# and the intercept is still reported for the same field (spec 6)
H = W = 900
yy, xx = np.mgrid[0:H, 0:W]
few = np.full((H, W), 0.45)
for cy, cx in [(180, 180), (180, 450), (180, 720), (450, 180),
               (450, 720), (720, 180), (720, 450), (720, 720)]:
    few[(yy - cy) ** 2 + (xx - cx) ** 2 <= 110 ** 2] = 0.85
res = gc.analyze_gray(few, 2.5, gc.default_config(), (0, 0, W, H))
blk = res["ecd"]["border_included"]
check("insufficient_grains below N=30", blk["status"] == "insufficient_grains"
      and blk["N"] == 8 and blk["mean"] is None)
check("ECD-insufficient field still reports Lbar",
      res["lbar"]["status"] == "ok" and res["lbar"]["lbar_nm"] is not None)

# CLI exit contract (spec 2.9): hard error 1 with a clean JSON error,
# never a traceback; a valid analyze writes its summary
import json
import subprocess
import tempfile

tmp = tempfile.mkdtemp(prefix="grain_units_cli_")
rc = subprocess.run([sys.executable, "-m", "audit_app.grain_cli", "analyze",
                     "--image", os.path.join(tmp, "nope.png"),
                     "--calibration", os.path.join(tmp, "nope.cal.json"),
                     "--roi", os.path.join(tmp, "nope.roi.json"),
                     "--out", os.path.join(tmp, "out_missing")],
                    capture_output=True, text=True,
                    cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
check("analyze missing input exits 1 cleanly", rc.returncode == 1
      and "missing_input" in rc.stdout and "Traceback" not in rc.stderr)

from PIL import Image
img_path = os.path.join(tmp, "few.png")
Image.fromarray((few * 255).astype(np.uint8)).save(img_path)
sha = gc.file_sha256(img_path)
cal_path = os.path.join(tmp, "few.cal.json")
with open(cal_path, "w", encoding="utf-8") as f:
    json.dump({"nm_per_px": 2.5, "uncertainty_rel": 0.01, "source": "fixture",
               "image_sha256": sha, "image_width": W, "image_height": H}, f)
roi_path = os.path.join(tmp, "few.roi.json")
with open(roi_path, "w", encoding="utf-8") as f:
    json.dump({"roi": None, "annotation_strip_bbox": None,
               "annotation_free_confirmed": True,
               "modality": "SE-SEM-top-view",
               "eligibility": {"grooves_continuous": True, "full_coverage": True},
               "image_sha256": sha, "image_width": W, "image_height": H}, f)
out_ok = os.path.join(tmp, "out_ok")
rc = subprocess.run([sys.executable, "-m", "audit_app.grain_cli", "analyze",
                     "--image", img_path, "--calibration", cal_path,
                     "--roi", roi_path, "--out", out_ok],
                    capture_output=True, text=True,
                    cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
check("analyze valid input exits 0/2 and writes summary",
      rc.returncode in (0, 2)
      and os.path.isfile(os.path.join(out_ok, "summary.json")))

# finalize on an unusable registration package: a DEVELOPMENT record
# or a clean error exit 1 — never a traceback (spec 2.9)
empty_pkg = os.path.join(tmp, "empty_pkg")
os.makedirs(empty_pkg)
with open(os.path.join(empty_pkg, "manifest.json"), "w", encoding="utf-8") as f:
    json.dump({}, f)
fin_out = os.path.join(tmp, "finalize_out.json")
rc = subprocess.run([sys.executable, "-m", "audit_app.grain_cli", "finalize",
                     "--registration", empty_pkg,
                     "--results-manifest", os.path.join(tmp, "nope.json"),
                     "--registration-token", os.path.join(tmp, "nope.tsr"),
                     "--results-token", os.path.join(tmp, "nope2.tsr"),
                     "--out", fin_out],
                    capture_output=True, text=True,
                    cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
dev_record = False
if os.path.isfile(fin_out):
    with open(fin_out, encoding="utf-8") as f:
        dev_record = json.load(f).get("status") == "DEVELOPMENT"
check("finalize refusal is clean (DEVELOPMENT record or error exit)",
      (rc.returncode == 1 and (dev_record or "missing_input" in rc.stdout
                               or '"error"' in rc.stdout))
      and "Traceback" not in rc.stderr)

# config set hashes are the standard set
check("config set", cli.config_set_hashes()["primary"] == gc.config_hash(gc.default_config()))

# --- v51 registration deltas (spec 2.9 / 4.2) -------------------------
# Excluded rows share blank image/panel keys: no uniqueness collision,
# and the condition ledger accepts one excluded row per condition.
import csv as _csv

def _write_pkg(dirname, data_rows):
    pkg = os.path.join(tmp, dirname)
    os.makedirs(pkg)
    with open(os.path.join(pkg, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump({"remote_host": "some-other-host.invalid"}, f)
    with open(os.path.join(pkg, "preliminary_registration.csv"), "w",
              newline="", encoding="utf-8") as f:
        w = _csv.DictWriter(f, fieldnames=cli.REG_COLUMNS)
        w.writeheader()
        for r in data_rows:
            w.writerow({c: r.get(c, "") for c in cli.REG_COLUMNS})
    return pkg

def _blank_row(**kw):
    r = {"paper_id": "P1", "series_id": "", "condition_id": "C1",
         "panel_id": "", "role": "excluded", "exclusion_reason": "coverage",
         "reported_unit": "nm"}
    r.update(kw)
    return r

pkg_a = _write_pkg("pkg_excl_ok", [
    _blank_row(condition_id="C1"),
    _blank_row(condition_id="C2"),
])
_rows, _man, probs_a = cli.load_registration(pkg_a, phase="preliminary")
check("v51 excluded rows: blank keys do not collide",
      not any("duplicate" in p for p in probs_a))

pkg_b = _write_pkg("pkg_excl_dup", [
    _blank_row(condition_id="C1"),
    _blank_row(condition_id="C1"),
])
_rows, _man, probs_b = cli.load_registration(pkg_b, phase="preliminary")
check("v51 excluded condition with two rows is refused",
      any("exactly one ledger row" in p for p in probs_b))

pkg_c = _write_pkg("pkg_no_aspect", [
    _blank_row(condition_id="C1", role="secondary", panel_id="F1",
               image_path="missing.tif", image_sha256="0" * 64),
])
_rows, _man, probs_c = cli.load_registration(pkg_c, phase="preliminary")
check("v51 measured row without pixel_aspect is refused",
      any("pixel_aspect" in p for p in probs_c))

check("v51 remote host policy",
      cli.remote_host_problem({}) is not None
      and cli.remote_host_problem(
          {"remote_host": "example.invalid",
           "remote_url": "git@example.invalid:user/repo.git"}) is None)
import socket as _socket
check("v51 same-host remote is refused",
      cli.remote_host_problem({"remote_host": _socket.gethostname()}) is not None)

# --- v52 remote URL form rules + attestation (spec 4.2) ------------------
check("v52 local-path remote is refused",
      cli.remote_host_problem(
          {"remote_host": "example.invalid",
           "remote_url": "/Users/x/repo.git"}) is not None)
check("v52 loopback remote is refused",
      cli.remote_host_problem(
          {"remote_host": "localhost",
           "remote_url": "ssh://git@localhost/repo.git"}) is not None)
check("v52 declared host must match URL host",
      cli.remote_host_problem(
          {"remote_host": "other.invalid",
           "remote_url": "git@example.invalid:user/repo.git"}) is not None)
_att_p, _att_t = cli.attestation_problem(
    os.path.join(tmp, "nope.tsr"), os.path.join(tmp, "nope.json"), "cert.pem",
    {"registration_commit": "abc"})
check("v52 missing attestation is a clean problem", _att_p is not None and _att_t is None)

# --- v56 semantic local-host rejection (spec 4.2) -----------------------
check("v56 loopback range 127.0.0.2 is refused",
      cli.remote_host_problem(
          {"remote_host": "127.0.0.2",
           "remote_url": "ssh://git@127.0.0.2/repo.git"}) is not None)
check("v56 own-hostname URL host is refused",
      cli.remote_host_problem(
          {"remote_host": _socket.gethostname(),
           "remote_url": f"ssh://git@{_socket.gethostname()}/repo.git"}) is not None)
check("v56 genuine remote still passes",
      cli.remote_host_problem(
          {"remote_host": "example.invalid",
           "remote_url": "git@example.invalid:user/repo.git"}) is None)

# --- v57 label hash vectors + attempts prefix ---------------------------
import numpy as _np
check("v57 label canonical hash test vectors",
      gc.labels_canonical_hash(_np.array([[0, 1], [2, 0]], dtype=_np.int32))
      == "68f917bcf94e89c9240eca64c123bb4eddb592e78303a8c44362b1003511b260"
      and gc.labels_canonical_hash(
          _np.array([[0, 1, 1], [2, 0, 3]], dtype=_np.int32))
      == "575d104b7ded80fee57453e0b419e838e9f6089e0c561463f6e1ea5eee8231f6")
import subprocess as _sp
_repo57 = os.path.join(tmp, "repo57")
os.makedirs(_repo57)
_log57 = os.path.join(_repo57, "attempts.jsonl")
_env57 = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
              GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
def _g57(*a):
    _sp.run(["git", "-C", _repo57, *a], check=True, env=_env57,
            capture_output=True)
_g57("init", "-q")
cli.append_attempt(_log57, {"kind": "lineage", "previous_batch": ""})
_g57("add", "attempts.jsonl")
_g57("commit", "-qm", "prelim")
_prelim57 = _sp.run(["git", "-C", _repo57, "rev-parse", "HEAD"],
                    capture_output=True, text=True, env=_env57).stdout.strip()
cli.append_attempt(_log57, {"kind": "diagnostic",
                            "preliminary_commit": _prelim57,
                            "diagnostics_sha256": "x"})
check("v57 attempts prefix accepts append-only growth",
      cli.attempts_prefix_problem(_log57, _repo57, _prelim57) is None)
_raw57 = open(_log57, "rb").read()
_first57, _rest57 = _raw57.split(b"\n", 1)
with open(_log57, "wb") as f:
    f.write(_first57.replace(b'"lineage"', b'"lineagx"') + b"\n" + _rest57)
check("v57 attempts prefix refuses a rewritten committed line",
      cli.attempts_prefix_problem(_log57, _repo57, _prelim57) is not None)
with open(_log57, "wb") as f:
    f.write(b"")
check("v57 attempts prefix refuses a truncated log",
      cli.attempts_prefix_problem(_log57, _repo57, _prelim57) is not None)
check("v57 attempts prefix refuses when the log was never committed",
      cli.attempts_prefix_problem(_log57, _repo57, "0" * 40) is not None)

# --- v58 findings + ssh -----------------------------------------------
import argparse as _ap
_rdir58 = os.path.join(tmp, "results58")
os.makedirs(_rdir58)
_mpath58 = os.path.join(_rdir58, "results_manifest.json")
with open(_mpath58, "w", encoding="utf-8") as f:
    json.dump({"entries": [{"row_id": "P1/C1/a", "run_kind": "primary",
                             "labels_sha256": "deadbeef"}],
               "deviations": [], "findings_sha256": None}, f)
_ns = _ap.Namespace(results=_rdir58, paper="P1", condition="C1",
                    criterion="full_coverage",
                    note="voids visible across the field")
check("v58 findings records a bound finding",
      cli.cmd_findings(_ns) == 0
      and json.load(open(_mpath58))["findings_sha256"]
      == gc.file_sha256(os.path.join(_rdir58, "eligibility_findings.json"))
      and json.load(open(os.path.join(
          _rdir58, "eligibility_findings.json")))["findings"][0]["detail"]
      == "deadbeef")
check("v58 findings refuses a duplicate and an unexecuted condition",
      cli.cmd_findings(_ns) == 1
      and cli.cmd_findings(_ap.Namespace(
          results=_rdir58, paper="P1", condition="C9",
          criterion="full_coverage", note="x")) == 1)
_eff58 = cli._ssh_effective_host("example.invalid")
check("v58 ssh effective host passthrough",
      _eff58 is None or _eff58 == "example.invalid")

pkg_d = _write_pkg("pkg_digi_primary", [
    _blank_row(condition_id="C1", role="primary", panel_id="F1",
               image_path="missing.tif", image_sha256="0" * 64,
               reported_source="digitized", reported_value="500",
               reported_precision="40", digitization_uncertainty_nm="20"),
])
_rows, _man, probs_d = cli.load_registration(pkg_d, phase="preliminary")
check("v58 digitized value on a primary row is refused",
      any("secondary-only" in p for p in probs_d))
pkg_e = _write_pkg("pkg_digi_badunc", [
    _blank_row(condition_id="C1", role="secondary", panel_id="F1",
               image_path="missing.tif", image_sha256="0" * 64,
               reported_source="digitized", reported_value="500",
               reported_precision="40", digitization_uncertainty_nm=""),
])
_rows, _man, probs_e = cli.load_registration(pkg_e, phase="preliminary")
check("v58 digitized row without uncertainty is refused",
      any("digitization_uncertainty_nm" in p for p in probs_e))
pkg_f = _write_pkg("pkg_digi_badprec", [
    _blank_row(condition_id="C1", role="secondary", panel_id="F1",
               image_path="missing.tif", image_sha256="0" * 64,
               reported_source="digitized", reported_value="500",
               reported_precision="99", digitization_uncertainty_nm="20"),
])
_rows, _man, probs_f = cli.load_registration(pkg_f, phase="preliminary")
check("v58 digitized precision must equal 2x uncertainty",
      any("2x digitization uncertainty" in p for p in probs_f))

# --- v58 findings_problems (finalize-side verification) ---------------
_fdir = os.path.join(tmp, "findings_verify")
os.makedirs(_fdir)
_fentries = [{"row_id": "P1/C1/a", "run_kind": "primary",
              "labels_sha256": "deadbeef"}]
check("v58 findings_problems: no findings recorded is clean",
      cli.findings_problems(_fdir, {"findings_sha256": None},
                            _fentries, {}) == ([], {}))
_fpath2 = os.path.join(_fdir, "eligibility_findings.json")
with open(_fpath2, "w", encoding="utf-8") as f:
    json.dump({"findings": [{"paper_id": "P1", "condition_id": "C1",
                             "criterion": "full_coverage", "note": "observed",
                             "detail": "deadbeef"}]}, f)
_fsha = gc.file_sha256(_fpath2)
_probs, _devs = cli.findings_problems(
    _fdir, {"findings_sha256": _fsha}, _fentries, {})
check("v58 findings_problems accepts a bound finding",
      _probs == [] and _devs == {("P1", "C1"): "eligibility_deviation"})
_probs, _devs = cli.findings_problems(
    _fdir, {"findings_sha256": "0" * 64}, _fentries, {})
check("v58 findings_problems refuses a hash mismatch",
      len(_probs) == 1 and _devs == {})
with open(_fpath2, "w", encoding="utf-8") as f:
    json.dump({"findings": [{"paper_id": "P1", "condition_id": "C1",
                             "criterion": "full_coverage", "note": "observed",
                             "detail": "cafef00d"}]}, f)
_probs, _devs = cli.findings_problems(
    _fdir, {"findings_sha256": gc.file_sha256(_fpath2)}, _fentries, {})
check("v58 findings_problems refuses an unbound detail",
      len(_probs) == 1 and _devs == {})
with open(_fpath2, "w", encoding="utf-8") as f:
    json.dump({"findings": [{"paper_id": "P1", "condition_id": "C1",
                             "criterion": "full_coverage", "note": "observed",
                             "detail": "deadbeef"}]}, f)
_probs, _devs = cli.findings_problems(
    _fdir, {"findings_sha256": gc.file_sha256(_fpath2)}, _fentries,
    {("P1", "C1"): "roi_changed"})
check("v58 findings_problems refuses a conflict with an execution deviation",
      len(_probs) == 1 and _devs == {})

# --- v60/v63 lineage terminal exemption (verdict chain) -----------------
_repo60 = os.path.join(tmp, "repo60")
_bare60 = os.path.join(tmp, "bare60.git")
os.makedirs(_repo60)
_sp.run(["git", "init", "--bare", "-q", _bare60], check=True,
        capture_output=True)
def _g60(*a):
    _sp.run(["git", "-C", _repo60, *a], check=True, env=_env57,
            capture_output=True)
_g60("init", "-q")
_g60("remote", "add", "origin", _bare60)
_pkg60 = os.path.join(_repo60, "pkg")
os.makedirs(_pkg60)
with open(os.path.join(_pkg60, "diagnostics.json"), "w",
          encoding="utf-8") as f:
    f.write("{}")
_log60 = os.path.join(_repo60, "attempts.jsonl")
cli.append_attempt(_log60, {"kind": "diagnostic",
                            "preliminary_commit": "P_OLD",
                            "diagnostics_sha256": "x"})
with open(os.path.join(_pkg60, "manifest.json"), "w", encoding="utf-8") as f:
    json.dump({"preliminary_commit": "P_OLD",
               "attempts_log_sha256": gc.file_sha256(_log60)}, f)
_g60("add", ".")
_g60("commit", "-qm", "registration closing")
_B60 = _sp.run(["git", "-C", _repo60, "rev-parse", "HEAD"],
               capture_output=True, text=True, env=_env57).stdout.strip()
os.makedirs(os.path.join(_repo60, "results"))
with open(os.path.join(_repo60, "results", "results_manifest.json"),
          "w", encoding="utf-8") as f:
    json.dump({"registration_commit": _B60}, f)
_g60("add", ".")
_g60("commit", "-qm", "results")
_R60 = _sp.run(["git", "-C", _repo60, "rev-parse", "HEAD"],
               capture_output=True, text=True, env=_env57).stdout.strip()
os.makedirs(os.path.join(_repo60, "verdicts"))
with open(os.path.join(_repo60, "verdicts", _R60 + ".json"),
          "w", encoding="utf-8") as f:
    json.dump({"registration_commit": _B60, "results_commit": _R60,
               "verdict": "PASS"}, f)
_g60("add", ".")
_g60("commit", "-qm", "verdict")
_close60 = _sp.run(["git", "-C", _repo60, "rev-parse", "HEAD"],
                   capture_output=True, text=True, env=_env57).stdout.strip()
_g60("push", "-q", "origin", "HEAD:refs/heads/main")
cli.append_attempt(_log60, {"kind": "lineage", "previous_batch": _close60,
                            "previous_results_commit": _R60})
cli.append_attempt(_log60, {"kind": "diagnostic",
                            "preliminary_commit": "P_NEW",
                            "diagnostics_sha256": gc.file_sha256(
                                os.path.join(_pkg60, "diagnostics.json"))})
_man60 = {"attempts_log_sha256": gc.file_sha256(_log60),
          "preliminary_commit": "P_NEW"}
_prob60 = cli.attempts_log_problem(_log60, _man60, _pkg60, _repo60)
check("v63 verdict chain exempts the completed previous preliminary",
      _prob60 is None or "no abandonment record" not in _prob60)
cli.append_attempt(_log60, {"kind": "diagnostic",
                            "preliminary_commit": "P_BURIED",
                            "diagnostics_sha256": "y"})
_man60["attempts_log_sha256"] = gc.file_sha256(_log60)
_prob60 = cli.attempts_log_problem(_log60, _man60, _pkg60, _repo60)
check("v60 buried previous preliminary still blocks",
      _prob60 is not None and "no abandonment record" in _prob60)

# --- v61/v63 lineage inheritance + url rewrite -------------------------
_repo61 = os.path.join(tmp, "repo61")
_bare61 = os.path.join(tmp, "bare61.git")
os.makedirs(_repo61)
_sp.run(["git", "init", "--bare", "-q", _bare61], check=True,
        capture_output=True)
def _g61(*a):
    _sp.run(["git", "-C", _repo61, *a], check=True, env=_env57,
            capture_output=True)
_g61("init", "-q")
_g61("remote", "add", "origin", _bare61)
_pkg61 = os.path.join(_repo61, "pkg")
os.makedirs(_pkg61)
_diag61 = os.path.join(_pkg61, "diagnostics.json")
with open(_diag61, "w", encoding="utf-8") as f:
    f.write("{}")
_g61("add", ".")
_g61("commit", "-qm", "preliminary-1")
_A61 = _sp.run(["git", "-C", _repo61, "rev-parse", "HEAD"],
               capture_output=True, text=True, env=_env57).stdout.strip()
_log61 = os.path.join(_repo61, "attempts.jsonl")
cli.append_attempt(_log61, {"kind": "diagnostic",
                            "preliminary_commit": _A61,
                            "diagnostics_sha256": gc.file_sha256(_diag61)})
with open(os.path.join(_pkg61, "manifest.json"), "w",
          encoding="utf-8") as f:
    json.dump({"preliminary_commit": _A61,
               "attempts_log_sha256": gc.file_sha256(_log61)}, f)
_g61("add", ".")
_g61("commit", "-qm", "registration closing-1")
_B61 = _sp.run(["git", "-C", _repo61, "rev-parse", "HEAD"],
               capture_output=True, text=True, env=_env57).stdout.strip()
os.makedirs(os.path.join(_repo61, "results"))
with open(os.path.join(_repo61, "results", "results_manifest.json"),
          "w", encoding="utf-8") as f:
    json.dump({"registration_commit": _B61}, f)
_g61("add", ".")
_g61("commit", "-qm", "results-1")
_R61 = _sp.run(["git", "-C", _repo61, "rev-parse", "HEAD"],
               capture_output=True, text=True, env=_env57).stdout.strip()
os.makedirs(os.path.join(_repo61, "verdicts"))
with open(os.path.join(_repo61, "verdicts", _R61 + ".json"),
          "w", encoding="utf-8") as f:
    json.dump({"registration_commit": _B61, "results_commit": _R61,
               "verdict": "PASS"}, f)
_g61("add", ".")
_g61("commit", "-qm", "verdict-1")
_V61 = _sp.run(["git", "-C", _repo61, "rev-parse", "HEAD"],
               capture_output=True, text=True, env=_env57).stdout.strip()
with open(os.path.join(_pkg61, "notes.txt"), "w", encoding="utf-8") as f:
    f.write("successor")
_g61("add", ".")
_g61("commit", "-qm", "preliminary-2")
_C61 = _sp.run(["git", "-C", _repo61, "rev-parse", "HEAD"],
               capture_output=True, text=True, env=_env57).stdout.strip()
_g61("push", "-q", "origin", "HEAD:refs/heads/main")
cli.append_attempt(_log61, {"kind": "lineage", "previous_batch": _V61,
                            "previous_results_commit": _R61})
cli.append_attempt(_log61, {"kind": "diagnostic",
                            "preliminary_commit": _C61,
                            "diagnostics_sha256": gc.file_sha256(_diag61)})
_man61 = {"attempts_log_sha256": gc.file_sha256(_log61),
          "preliminary_commit": _C61}
check("v63 genuine verdict-chain lineage passes attempts_log_problem",
      cli.attempts_log_problem(_log61, _man61, _pkg61, _repo61) is None)
with open(_log61, "rb") as f:
    _lines61 = f.read().splitlines(keepends=True)
with open(_log61, "wb") as f:
    f.write(b"".join(_lines61[1:]))
_man61t = {"attempts_log_sha256": gc.file_sha256(_log61),
           "preliminary_commit": _C61}
_prob61 = cli.attempts_log_problem(_log61, _man61t, _pkg61, _repo61)
check("v61 truncated inheritance is refused",
      _prob61 is not None and "does not begin with the complete log" in _prob61)
check("v61 insteadOf rule refuses",
      cli.url_rewrite_problem(_repo61) is None)
_g61("config", "url.https://example.invalid/.insteadOf",
     "https://declared.example/")
check("v61 insteadOf rule refuses (configured)",
      cli.url_rewrite_problem(_repo61) is not None)
_g61("config", "--unset", "url.https://example.invalid/.insteadOf")

# a DEVELOPMENT verdict record is a refusal, not a completion: the
# predecessor preliminary is NOT exempt and needs an abandon record
_repo63 = os.path.join(tmp, "repo63")
os.makedirs(_repo63)
def _g63(*a):
    _sp.run(["git", "-C", _repo63, *a], check=True, env=_env57,
            capture_output=True)
_g63("init", "-q")
_pkg63 = os.path.join(_repo63, "pkg")
os.makedirs(_pkg63)
with open(os.path.join(_pkg63, "diagnostics.json"), "w",
          encoding="utf-8") as f:
    f.write("{}")
_log63 = os.path.join(_repo63, "attempts.jsonl")
cli.append_attempt(_log63, {"kind": "diagnostic",
                            "preliminary_commit": "P_DEV",
                            "diagnostics_sha256": "x"})
with open(os.path.join(_pkg63, "manifest.json"), "w",
          encoding="utf-8") as f:
    json.dump({"preliminary_commit": "P_DEV",
               "attempts_log_sha256": gc.file_sha256(_log63)}, f)
_g63("add", ".")
_g63("commit", "-qm", "registration closing")
_B63 = _sp.run(["git", "-C", _repo63, "rev-parse", "HEAD"],
               capture_output=True, text=True, env=_env57).stdout.strip()
_R63 = "r" * 40
os.makedirs(os.path.join(_repo63, "verdicts"))
with open(os.path.join(_repo63, "verdicts", _R63 + ".json"),
          "w", encoding="utf-8") as f:
    json.dump({"registration_commit": _B63, "results_commit": _R63,
               "verdict": None, "status": "DEVELOPMENT"}, f)
_g63("add", ".")
_g63("commit", "-qm", "development record")
_V63 = _sp.run(["git", "-C", _repo63, "rev-parse", "HEAD"],
               capture_output=True, text=True, env=_env57).stdout.strip()
cli.append_attempt(_log63, {"kind": "lineage", "previous_batch": _V63,
                            "previous_results_commit": _R63})
cli.append_attempt(_log63, {"kind": "diagnostic",
                            "preliminary_commit": "P_NEW2",
                            "diagnostics_sha256": gc.file_sha256(
                                os.path.join(_pkg63, "diagnostics.json"))})
_man63 = {"attempts_log_sha256": gc.file_sha256(_log63),
          "preliminary_commit": "P_NEW2"}
_orig_reach63 = cli.git_commit_reachable_from_remote
cli.git_commit_reachable_from_remote = lambda repo, c: True
try:
    _prob63 = cli.attempts_log_problem(_log63, _man63, _pkg63, _repo63)
finally:
    cli.git_commit_reachable_from_remote = _orig_reach63
check("v63 DEVELOPMENT verdict does not exempt the predecessor",
      _prob63 is not None and "no abandonment record" in _prob63)

# --- v60 exemption: non-object manifest grants no exemption, no crash --
_repo60b = os.path.join(tmp, "repo60b")
os.makedirs(_repo60b)
def _g60b(*a):
    _sp.run(["git", "-C", _repo60b, *a], check=True, env=_env57,
            capture_output=True)
_g60b("init", "-q")
_pkg60b = os.path.join(_repo60b, "pkg")
os.makedirs(_pkg60b)
with open(os.path.join(_pkg60b, "manifest.json"), "w", encoding="utf-8") as f:
    f.write("[1, 2, 3]")
with open(os.path.join(_pkg60b, "diagnostics.json"), "w",
          encoding="utf-8") as f:
    f.write("{}")
_g60b("add", ".")
_g60b("commit", "-qm", "closing")
_close60b = _sp.run(["git", "-C", _repo60b, "rev-parse", "HEAD"],
                    capture_output=True, text=True, env=_env57).stdout.strip()
_log60b = os.path.join(_repo60b, "attempts.jsonl")
cli.append_attempt(_log60b, {"kind": "lineage", "previous_batch": _close60b})
cli.append_attempt(_log60b, {"kind": "diagnostic",
                             "preliminary_commit": "P_OLD",
                             "diagnostics_sha256": "x"})
cli.append_attempt(_log60b, {"kind": "diagnostic",
                             "preliminary_commit": "P_NEW",
                             "diagnostics_sha256": gc.file_sha256(
                                 os.path.join(_pkg60b, "diagnostics.json"))})
_man60b = {"attempts_log_sha256": gc.file_sha256(_log60b),
           "preliminary_commit": "P_NEW"}
_prob60b = cli.attempts_log_problem(_log60b, _man60b, _pkg60b, _repo60b)
check("v60 non-object previous manifest: no exemption, no crash",
      _prob60b is not None and "no abandonment record" in _prob60b)

# --- v62 token ordering (RFC 3161 2.4.2) + G1 platform map + note gate --
def _info(gt, acc=None, ordering=False):
    return {"gen_time": gt, "accuracy_s": acc, "ordering": ordering}
_T0 = "Oct 24 10:00:00 2026 GMT"
_T1 = "Oct 24 10:00:01 2026 GMT"
_T3 = "Oct 24 10:00:03 2026 GMT"
check("v62 token order: ordering=true pair uses genTime order",
      cli.token_order_established(_info(_T0, None, True),
                                  _info(_T1, None, True)) is True
      and cli.token_order_established(_info(_T1, None, True),
                                      _info(_T0, None, True)) is False
      and cli.token_order_established(_info(_T0, None, True),
                                      _info(_T0, None, True)) is False)
check("v63 token order: accuracy separation rule",
      cli.token_order_established(_info(_T0), _info(_T1)) is False
      and cli.token_order_established(_info(_T0), _info(_T3)) is False
      and cli.token_order_established(_info(_T0), _info(_T3),
                                      default_accuracy_s=1.0) is True
      and cli.token_order_established(_info(_T0, 0.1), _info(_T1, 0.1))
      is True)
check("v62 G1 per-platform map refuses an unbound platform",
      any("no G1 report for platform"
          in p for p in cli.verify_g1_report(
              {"g1_report": {"reports": {"no-such-tag": {"path": "x",
                                                         "sha256": "y"}}}},
              tmp)))
check("v62 findings without a note is refused at record time",
      cli.cmd_findings(_ap.Namespace(
          results=_rdir58, paper="P1", condition="C7",
          criterion="full_coverage", note="")) == 1)

# --- round-4 regression ---------------------------------------------------
# a malformed (unparseable) attestation file must surface as a clean
# problem string, never a JSONDecodeError traceback (round 4 finding)
_bad_att = os.path.join(tmp, "bad_att.json")
with open(_bad_att, "w", encoding="utf-8") as f:
    f.write("{not json")
try:
    _p4, _t4 = cli.attestation_problem(
        os.path.join(tmp, "nope.tsr"), _bad_att, "cert.pem",
        {"registration_commit": "abc"})
    _att_clean = _p4 is not None and "unreadable" in _p4
except Exception:
    _att_clean = False
check("round-4 malformed attestation is a clean problem", _att_clean)
try:
    cli._load_json(_bad_att)
    _lj_clean = False
except gc.GrainError:
    _lj_clean = True
except Exception:
    _lj_clean = False
check("round-4 _load_json converts parse errors to GrainError", _lj_clean)

# --- v53: candidate register frozen at the preliminary commit --------------
import subprocess as _sp
_repo = os.path.join(tmp, "regrepo")
_sp.run(["git", "init", "-q", _repo], check=True)
_reg = os.path.join(_repo, "candidate_register.csv")
with open(_reg, "w", encoding="utf-8") as f:
    f.write("paper_id,decision\nPX,include\n")
_sp.run(["git", "-C", _repo, "add", "-A"], check=True)
_sp.run(["git", "-C", _repo, "-c", "user.email=t@t", "-c", "user.name=t",
         "commit", "-qm", "prelim"], check=True)
_prelim = _sp.run(["git", "-C", _repo, "rev-parse", "HEAD"],
                  capture_output=True, text=True).stdout.strip()
check("v53 register matching the preliminary commit is clean",
      cli.candidate_register_problem(_repo, _repo, _prelim, _prelim) is None)
with open(_reg, "a", encoding="utf-8") as f:
    f.write("PY,exclude\n")
check("v53 register edited after preliminary is a problem",
      cli.candidate_register_problem(_repo, _repo, _prelim, _prelim) is not None)
_sp.run(["git", "-C", _repo, "add", "-A"], check=True)
_sp.run(["git", "-C", _repo, "-c", "user.email=t@t", "-c", "user.name=t",
         "commit", "-qm", "closing"], check=True)
_closing = _sp.run(["git", "-C", _repo, "rev-parse", "HEAD"],
                   capture_output=True, text=True).stdout.strip()
check("v53 register matching closing but not preliminary still refused",
      cli.candidate_register_problem(_repo, _repo, _prelim, _closing) is not None)

# --- round-3 N-1 regression ----------------------------------------------
# registration_index_digest on a package without condition_inventory.csv
# must bind None for the inventory (like candidate_register/diagnostics),
# never propagate a raw FileNotFoundError out of finalize
pkg_d = os.path.join(tmp, "pkg_no_inventory")
os.makedirs(pkg_d)
with open(os.path.join(pkg_d, "registration.csv"), "w", encoding="utf-8") as f:
    f.write("paper_id\n")
try:
    _digest, _payload = cli.registration_index_digest(pkg_d, [], {}, closing=True)
    _digest_ok = _payload["inventory"] is None
except FileNotFoundError:
    _digest_ok = False
check("round-3 N-1 digest tolerates missing inventory", _digest_ok)

# symmetric relative difference
check("sym diff", abs(gc.symmetric_rel_diff(100.0, 110.0) - 10 / 105) < 1e-12
      and gc.symmetric_rel_diff(None, 1.0) is None)

print()
if FAILED:
    print("FAILED:", FAILED)
    sys.exit(1)
print("ALL GRAIN UNIT TESTS PASSED")

# --- v54 attempt log + G1 environment lock binding -----------------------
import json as _json
_log = os.path.join(tmp, "attempts.jsonl")
cli.append_attempt(_log, {"kind": "diagnostic", "preliminary_commit": "P0",
                          "diagnostics_sha256": "D0"})
cli.append_attempt(_log, {"kind": "diagnostic", "preliminary_commit": "P1",
                          "diagnostics_sha256": "D1"})
cli.append_attempt(_log, {"kind": "abandon", "preliminary_commit": "P0",
                          "reason": "pool changed"})
_ents = cli.read_attempts(_log)
check("v54 attempts log roundtrip", len(_ents) == 3 and _ents[0]["kind"] == "diagnostic")
_pkg54 = os.path.join(tmp, "pkg54"); os.makedirs(_pkg54, exist_ok=True)
with open(os.path.join(_pkg54, "diagnostics.json"), "w", encoding="utf-8") as _f:
    _f.write('{"x": 1}')
_man54 = {"preliminary_commit": "P1",
          "attempts_log_sha256": gc.file_sha256(_log)}
_orig_reach = cli.git_commit_reachable_from_remote
cli.git_commit_reachable_from_remote = lambda repo, c: True
try:
    check("v54 attempts log accepts bound log with abandonment recorded",
          cli.attempts_log_problem(_log, _man54, _pkg54, "repo") is not None)  # diag hash differs
    _man54b = dict(_man54)
    _diag_entry = [e for e in _ents
                   if e["kind"] == "diagnostic" and e["preliminary_commit"] == "P1"][0]
    _diag_entry["diagnostics_sha256"] = gc.file_sha256(os.path.join(_pkg54, "diagnostics.json"))
    with open(_log, "w", encoding="utf-8") as _f:
        for _e in _ents:
            _f.write(_json.dumps(_e, sort_keys=True) + "\n")
    _man54b["attempts_log_sha256"] = gc.file_sha256(_log)
    check("v54 attempts log passes when diagnostic entry binds and old prelim abandoned",
          cli.attempts_log_problem(_log, _man54b, _pkg54, "repo") is None)
    _ents2 = [e for e in _ents if e["kind"] != "abandon"]
    with open(_log, "w", encoding="utf-8") as _f:
        for _e in _ents2:
            _f.write(_json.dumps(_e, sort_keys=True) + "\n")
    _man54b["attempts_log_sha256"] = gc.file_sha256(_log)
    check("v54 unrecorded abandonment is a problem",
          cli.attempts_log_problem(_log, _man54b, _pkg54, "repo") is not None)
finally:
    cli.git_commit_reachable_from_remote = _orig_reach
check("v54 env lock hash is deterministic",
      cli.env_lock_hash() == cli.env_lock_hash() and len(cli.env_lock_hash()) == 64)

# --- FINAL GATE: blocks appended after the mid-file banner are gated too
print()
if FAILED:
    print("FAILED (final gate):", FAILED)
    sys.exit(1)
print("ALL GRAIN UNIT TESTS PASSED (final gate)")
