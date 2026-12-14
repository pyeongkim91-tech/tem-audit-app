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
# the exit-code contract is exact, not a disjunction (r68): 0 iff
# the recorded analysis status is ok, else 2 -- and this fixture's
# status is pinned
_summ_ok = json.load(open(os.path.join(out_ok, "summary.json")))
check("analyze exit code matches the recorded status exactly",
      rc.returncode == (0 if _summ_ok["status"] == "ok" else 2)
      and _summ_ok["status"] == "partial")  # few-grain field: ECD
      # insufficient, intercept ok -- the pinned fixture outcome
# run_id is the section 2.3 concatenation formula over the seven
# recorded component hashes (v81 added the groove-mask hash; the GUI
# recomputes it the same way to detect stale ledgers -- the two must
# never drift apart again)
import hashlib as _hl
_expect_rid = _hl.sha256("".join([
    _summ_ok["image"]["sha256"], _summ_ok["roi"]["file_sha256"],
    _summ_ok["calibration"]["effective_hash"],
    _summ_ok["experiment_identity"]["config_hash"],
    _summ_ok["experiment_identity"]["core_set_hash"],
    _summ_ok["labels_sha256"],
    _summ_ok["groove_mask_sha256"]]).encode("ascii")).hexdigest()
check("summary run_id follows the section 2.3 formula",
      _summ_ok["run_id"] == _expect_rid)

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
check("finalize refusal is a DEVELOPMENT record (r115)",
      rc.returncode == 1 and dev_record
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
_rows, _man, probs_a, _ri = cli.load_registration(pkg_a, phase="preliminary")
check("v51 excluded rows: blank keys do not collide",
      not any("duplicate" in p for p in probs_a))

pkg_b = _write_pkg("pkg_excl_dup", [
    _blank_row(condition_id="C1"),
    _blank_row(condition_id="C1"),
])
_rows, _man, probs_b, _ri = cli.load_registration(pkg_b, phase="preliminary")
check("v51 excluded condition with two rows is refused",
      any("exactly one ledger row" in p for p in probs_b))

pkg_c = _write_pkg("pkg_no_aspect", [
    _blank_row(condition_id="C1", role="secondary", panel_id="F1",
               image_path="missing.tif", image_sha256="0" * 64),
])
_rows, _man, probs_c, _ri = cli.load_registration(pkg_c, phase="preliminary")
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
_rows, _man, probs_d, _ri = cli.load_registration(pkg_d, phase="preliminary")
check("v58 digitized value on a primary row is refused",
      any("secondary-only" in p for p in probs_d))
pkg_e = _write_pkg("pkg_digi_badunc", [
    _blank_row(condition_id="C1", role="secondary", panel_id="F1",
               image_path="missing.tif", image_sha256="0" * 64,
               reported_source="digitized", reported_value="500",
               reported_precision="40", digitization_uncertainty_nm=""),
])
_rows, _man, probs_e, _ri = cli.load_registration(pkg_e, phase="preliminary")
check("v58 digitized row without uncertainty is refused",
      any("digitization_uncertainty_nm" in p for p in probs_e))
pkg_f = _write_pkg("pkg_digi_badprec", [
    _blank_row(condition_id="C1", role="secondary", panel_id="F1",
               image_path="missing.tif", image_sha256="0" * 64,
               reported_source="digitized", reported_value="500",
               reported_precision="99", digitization_uncertainty_nm="20"),
])
_rows, _man, probs_f, _ri = cli.load_registration(pkg_f, phase="preliminary")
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
      _probs == [] and _devs == {("P1", "C1"): {"eligibility_deviation"}})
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
    {("P1", "C1"): {"roi_changed"}})
check("v83 findings overlap an execution deviation without conflict (r80)",
      _probs == [] and _devs == {("P1", "C1"): {"eligibility_deviation"}})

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
cli.append_attempt(_log60, {"kind": "lineage", "previous_batch": "",
                            "previous_results_commit": ""})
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
cli.append_attempt(_log61, {"kind": "lineage", "previous_batch": "",
                            "previous_results_commit": ""})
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
    # drop a line from the inherited history (the genesis head is
    # kept, so the refusal must come from the inheritance prefix
    # comparison itself, not the v82 head form check)
    f.write(b"".join(_lines61[:1] + _lines61[2:]))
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
cli.append_attempt(_log63, {"kind": "lineage", "previous_batch": "",
                            "previous_results_commit": ""})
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
cli.git_commit_reachable_from_remote = lambda repo, c, _u=None: True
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
cli.append_attempt(_log60b, {"kind": "lineage", "previous_batch": _close60b,
                             "previous_results_commit": ""})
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
def _info(gt, acc=None, ordering=False, signer=None):
    return {"gen_time": gt, "accuracy_s": acc, "ordering": ordering,
            "signer_fp": signer}
_T0 = "Oct 24 10:00:00 2026 GMT"
_T1 = "Oct 24 10:00:01 2026 GMT"
_T3 = "Oct 24 10:00:03 2026 GMT"
check("v62 token order: ordering=true pair uses genTime order",
      cli.token_order_established(_info(_T0, None, True, "tsa"),
                                  _info(_T1, None, True, "tsa")) is True
      and cli.token_order_established(_info(_T1, None, True, "tsa"),
                                      _info(_T0, None, True, "tsa"))
      is False
      and cli.token_order_established(_info(_T0, None, True, "tsa"),
                                      _info(_T0, None, True, "tsa"))
      is False)
check("v96 token order: the shortcut needs the same pinned signer",
      cli.token_order_established(_info(_T0, None, True),
                                  _info(_T1, None, True)) is False
      and cli.token_order_established(_info(_T0, None, True, "a"),
                                      _info(_T1, None, True, "b"))
      is False)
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
    f.write("candidate,status,reason,source\nPX,include,documented estimator,pool\n")
_sp.run(["git", "-C", _repo, "add", "-A"], check=True)
_sp.run(["git", "-C", _repo, "-c", "user.email=t@t", "-c", "user.name=t",
         "commit", "-qm", "prelim"], check=True)
_prelim = _sp.run(["git", "-C", _repo, "rev-parse", "HEAD"],
                  capture_output=True, text=True).stdout.strip()
check("v53 register matching the preliminary commit is clean",
      cli.candidate_register_problem(_repo, _repo, _prelim, _prelim) is None)
with open(_reg, "a", encoding="utf-8") as f:
    f.write("PY,exclude,no scale bar\n")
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

# --- v54 attempt log + G1 environment lock binding -----------------------
import json as _json
_log = os.path.join(tmp, "attempts.jsonl")
cli.append_attempt(_log, {"kind": "lineage", "previous_batch": "",
                          "previous_results_commit": ""})
cli.append_attempt(_log, {"kind": "diagnostic", "preliminary_commit": "P0",
                          "diagnostics_sha256": "D0"})
cli.append_attempt(_log, {"kind": "diagnostic", "preliminary_commit": "P1",
                          "diagnostics_sha256": "D1"})
cli.append_attempt(_log, {"kind": "abandon", "preliminary_commit": "P0",
                          "reason": "pool changed"})
_ents = cli.read_attempts(_log)
check("v54 attempts log roundtrip", len(_ents) == 4 and _ents[0]["kind"] == "lineage"
      and _ents[1]["kind"] == "diagnostic")
_pkg54 = os.path.join(tmp, "pkg54"); os.makedirs(_pkg54, exist_ok=True)
with open(os.path.join(_pkg54, "diagnostics.json"), "w", encoding="utf-8") as _f:
    _f.write('{"x": 1}')
_man54 = {"preliminary_commit": "P1",
          "attempts_log_sha256": gc.file_sha256(_log)}
_orig_reach = cli.git_commit_reachable_from_remote
cli.git_commit_reachable_from_remote = lambda repo, c, _u=None: True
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

# v68 component seeding (root fix for the Codex r63 unseeded class):
# a foreground component whose DT peak stays below tau receives no
# tau-core, but it is still a groove-bounded domain and must be
# seeded with its DT argmax rather than absorbed by neighbours (the
# v65-v67 fail-closed/masking fences rejected whole GT cells in the
# G1 fixtures). The field's eight r=100 disks set the peak median
# ~100, so tau ~ 35; an isolated r=25 disk in the central void (DT
# peak 25 < tau) must appear as its own label, as must an r=15 disk
# (sub-gate: labelled, but excluded from the gated populations).
def _disk_field(extra=None):
    img = np.full((900, 900), 0.45)
    yy2, xx2 = np.mgrid[0:900, 0:900]
    for cy, cx in [(180, 180), (180, 450), (180, 720), (450, 180),
                   (450, 720), (720, 180), (720, 450), (720, 720)]:
        img[(yy2 - cy) ** 2 + (xx2 - cx) ** 2 <= 100 ** 2] = 0.85
    if extra == "material":
        img[(yy2 - 450) ** 2 + (xx2 - 450) ** 2 <= 25 ** 2] = 0.85
    elif extra == "small":
        img[(yy2 - 450) ** 2 + (xx2 - 450) ** 2 <= 15 ** 2] = 0.85
    elif extra == "pair":
        img[(yy2 - 450) ** 2 + (xx2 - 450) ** 2 <= 15 ** 2] = 0.85
        img[(yy2 - 315) ** 2 + (xx2 - 450) ** 2 <= 15 ** 2] = 0.85
    return img

res = gc.analyze_gray(_disk_field(), 2.5, gc.default_config(), (0, 0, 900, 900))
check("v68 plain disk field yields the eight disks",
      res["status"] != "no_grains_detected" and len(res["grains"]) == 8)
res = gc.analyze_gray(_disk_field("material"), 2.5, gc.default_config(), (0, 0, 900, 900))
check("v68 sub-tau component is seeded as its own grain",
      res["status"] != "no_grains_detected"
      and int(res["labels"][450, 450]) > 0 and len(res["grains"]) == 9)
res = gc.analyze_gray(_disk_field("small"), 2.5, gc.default_config(), (0, 0, 900, 900))
_small = [g for g in res["grains"]
          if abs(g["centroid_x_px"] - 450) < 3 and abs(g["centroid_y_px"] - 450) < 3]
check("v68 sub-gate component is labelled but not gated in",
      int(res["labels"][450, 450]) > 0 and len(res["grains"]) == 9
      and len(_small) == 1 and _small[0]["used"] is False
      and _small[0]["ecd_nm"] < 90.0)
res = gc.analyze_gray(_disk_field("pair"), 2.5, gc.default_config(), (0, 0, 900, 900))
check("v68 two sub-tau components are each seeded",
      len(res["grains"]) == 10)


# ---------------------------------------------------------------
# v69 (Codex + Kiro r66 dispositions)

# error-code registry: unregistered codes are refused at construction
try:
    gc.GrainError("definitely_not_registered", "x")
    check("v69 unregistered error code refused at construction", False)
except ValueError:
    check("v69 unregistered error code refused at construction", True)
check("v69 registered error code constructs",
      gc.GrainError("bad_roi", "x").code == "bad_roi")

# PIL mode "I" is judged by its data, not its container: uint16-range
# values are unsigned data; a negative value proves signed data
from PIL import Image as _Im
_i_path = os.path.join(tmp, "int32.tif")
_Im.fromarray(np.full((8, 8), 32768, dtype=np.int32)).save(_i_path)
_a = gc.load_image_gray(_i_path)
check("v69 mode I with uint16-range data accepted",
      abs(float(_a.max()) - 32768 / 65535.0) < 1e-9)
_i_neg = os.path.join(tmp, "int32neg.tif")
_arr = np.full((8, 8), 100, dtype=np.int32)
_arr[0, 0] = -5
_Im.fromarray(_arr).save(_i_neg)
expect_error("v69 mode I with negative data is signed", "signed_int_image",
             lambda: gc.load_image_gray(_i_neg))

# ROI strip from a partial-contact minimal bbox (Codex r66 geometry):
# the strip spans the longest-contact edge in full, pad applied once
roi_partial = {"roi": [0, 0, 400, 272],
               "annotation_strip_bbox": [300, 280, 390, 300],
               "annotation_free_confirmed": False,
               "modality": "SE-SEM-top-view",
               "eligibility": {"grooves_continuous": True,
                               "full_coverage": True}}
_rect3, _ = gc.validate_roi_input(roi_partial, 400, 300, primary=True)
check("v69 strip from partial-contact bbox spans the edge",
      _rect3 == (0, 0, 400, 272))
expect_error("v69 floating annotation bbox is not a strip", "bad_roi",
             lambda: gc.validate_roi_input(
                 {**roi_partial, "annotation_strip_bbox": [100, 100, 200, 150]},
                 400, 300, primary=True))

# the effective scale is validated at the single choke point, so an
# explicit override cannot smuggle in a negative/NaN scale
expect_error("v69 negative scale override refused", "bad_calibration",
             lambda: cli._run_analyze_with_scale(
                 img_path, cal_path, roi_path, gc.default_config(), -2.5,
                 os.path.join(tmp, "out_neg")))
expect_error("v69 NaN scale override refused", "bad_calibration",
             lambda: cli._run_analyze_with_scale(
                 img_path, cal_path, roi_path, gc.default_config(),
                 float("nan"), os.path.join(tmp, "out_nan")))

# run_id = SHA-256 over the plain concatenation of the seven
# component hashes recorded in the summary (spec 2.3; v81 added the
# groove-mask hash)
import hashlib as _hl
summ = json.load(open(os.path.join(out_ok, "summary.json"), encoding="utf-8"))
_expect_rid = _hl.sha256("".join([
    summ["image"]["sha256"], summ["roi"]["file_sha256"],
    summ["calibration"]["effective_hash"],
    summ["experiment_identity"]["config_hash"],
    summ["experiment_identity"]["core_set_hash"],
    summ["labels_sha256"],
    summ["groove_mask_sha256"]]).encode("ascii")).hexdigest()
check("v69 run_id is the concatenated-hash identity",
      summ["run_id"] == _expect_rid)

# dataset-default calibration (spec 2.2 fallback)
ds_doc = {"scope": "dataset", "nm_per_px": 2.5,
          "declared_uncertainty_rel": 0.01}
_nm3, _u3, _m3, _b3 = gc.compute_dataset_calibration(ds_doc)
check("v69 dataset calibration validates", _nm3 == 2.5 and _u3 == 0.01)
expect_error("v69 dataset calibration rejects image binding",
             "bad_calibration",
             lambda: gc.compute_dataset_calibration(
                 {**ds_doc, "image_sha256": "x"}))
expect_error("v69 dataset calibration requires scope", "bad_calibration",
             lambda: gc.compute_dataset_calibration(
                 {"nm_per_px": 2.5, "declared_uncertainty_rel": 0.01}))
ds_path = os.path.join(tmp, "dataset_cal.json")
with open(ds_path, "w", encoding="utf-8") as f:
    json.dump(ds_doc, f)
# the fallback refuses when a conventional sidecar exists for the
# image (r67) -- the few-image fixture HAS one (few.cal.json)
expect_error("v70 dataset fallback refuses an existing sidecar",
             "bad_calibration",
             lambda: cli.run_analyze_dataset_default(
                 img_path, ds_path, roi_path, gc.default_config(),
                 os.path.join(tmp, "out_ds_blocked")))
import shutil as _sh
img_ds = os.path.join(tmp, "few_ds.png")
_sh.copyfile(img_path, img_ds)
_code_ds, summ_ds, _rds = cli.run_analyze_dataset_default(
    img_ds, ds_path, roi_path, gc.default_config(),
    os.path.join(tmp, "out_ds"))
check("v69 dataset-default analyze records provenance",
      summ_ds["calibration"]["method"] == "dataset_default")
check("v99 direct dataset calibration carries no bar warning",
      summ_ds["warnings"] == [])
_dsbar_path = os.path.join(tmp, "dataset_cal_bar.json")
with open(_dsbar_path, "w", encoding="utf-8") as f:
    json.dump({"scope": "dataset", "declared_uncertainty_rel": 0.01,
               "bar": {"px": 40.0, "value": 100, "unit": "nm"}}, f)
_code_dsb, summ_dsb, _rdsb = cli.run_analyze_dataset_default(
    img_ds, _dsbar_path, roi_path, gc.default_config(),
    os.path.join(tmp, "out_ds_bar"))
check("v99 dataset-default BAR below 50 px warns (r95)",
      summ_dsb["warnings"] == ["short_scale_bar"])

# registration enumeration contracts: a misspelled basis must not
# silently suppress the population cap, and published distributions
# require their sub-90 cross-check value
epkg = os.path.join(tmp, "enum_pkg")
os.makedirs(epkg)
with open(os.path.join(epkg, "manifest.json"), "w", encoding="utf-8") as f:
    json.dump({}, f)
_erow = {c: "" for c in cli.REG_COLUMNS}
_erow.update({"paper_id": "PX", "condition_id": "CX", "panel_id": "a",
              "series_id": "SX", "role": "primary", "statistic": "mean_ecd",
              "population": "border_excluded",
              "population_basis": "documented",
              "aggregation": "single_field", "reported_verbatim": "500",
              "reported_value": "500", "reported_unit": "nm",
              "reported_precision": "100", "distribution_evidence": "published",
              "sub90_fraction_reported": "", "pixel_aspect": "square_attested",
              "image_path": "no.png", "roi_file": "no.roi.json",
              "calibration_file": "no.cal.json", "image_sha256": "a",
              "roi_sha256": "b", "calibration_sha256": "c",
              "acquisition_quote": "q", "bar_label_verbatim": "500 nm"})
for _nm_csv in ("preliminary_registration.csv", "registration.csv"):
    with open(os.path.join(epkg, _nm_csv), "w", encoding="utf-8", newline="") as f:
        _w = _csv.DictWriter(f, fieldnames=cli.REG_COLUMNS)
        _w.writeheader()
        _w.writerow(_erow)
_rows_e, _man_e, probs_e, _ri = cli.load_registration(epkg, phase="closing")
check("v69 invalid population_basis is a registration problem",
      any("population_basis" in p for p in probs_e))
check("v69 published without sub90 value is a registration problem",
      any("sub90_fraction_reported" in p for p in probs_e))

# git-bound checks: reachability is bound to the DECLARED remote and
# to a successful fetch; closing transitions allow only the
# enumerated changes between the preliminary and closing trees
import subprocess as _sp


def _git(cwd, *a):
    r = _sp.run(["git", "-C", cwd, *a], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


grepo = os.path.join(tmp, "grepo")
gbare = os.path.join(tmp, "gbare.git")
pkgd = os.path.join(grepo, "pkg")
os.makedirs(pkgd)
_sp.run(["git", "init", "--bare", gbare], capture_output=True)
_sp.run(["git", "init", grepo], capture_output=True)
_git(grepo, "config", "user.email", "t@t.t")
_git(grepo, "config", "user.name", "t")
_git(grepo, "remote", "add", "origin", gbare)


def _put(name, data):
    with open(os.path.join(pkgd, name), "w", encoding="utf-8") as f:
        f.write(data)


_put("manifest.json", json.dumps({"core_set_hash": "x"}))
_put("preliminary_registration.csv", "csv-bytes")
_put("registration_index.json", json.dumps({"digest": "d0", "payload": 1}))
_put("attempts.jsonl", "{\"kind\": \"lineage\"}\n")
_put("img.png", "IMG1")
_git(grepo, "add", "-A")
_git(grepo, "commit", "-m", "preliminary content")
PRE = _git(grepo, "rev-parse", "HEAD")
_git(grepo, "push", "origin", "HEAD:refs/heads/main")
check("v69 declared remote reachability after push",
      cli.git_commit_reachable_from_remote(grepo, PRE, gbare))
check("v69 reachability refuses an undeclared remote URL",
      not cli.git_commit_reachable_from_remote(
          grepo, PRE, "ssh://elsewhere.invalid/x.git"))
_git(grepo, "remote", "set-url", "origin", "/nonexistent/x.git")
check("v69 reachability fails closed when the fetch fails",
      not cli.git_commit_reachable_from_remote(grepo, PRE, "/nonexistent/x.git"))
_git(grepo, "remote", "set-url", "origin", gbare)
_put("manifest.json", json.dumps(
    {"core_set_hash": "x", "preliminary_commit": PRE,
     "attempts_log_sha256": "h"}))
_put("registration_index.json", json.dumps(
    {"digest": "d1", "payload": 1, "diagnostics": "dh"}))
_put("attempts.jsonl", "{\"kind\": \"lineage\"}\n{\"kind\": \"diagnostic\"}\n")
_put("diagnostics.json", "{}")
_put("registration.csv", "csv-bytes")
_git(grepo, "add", "-A")
_git(grepo, "commit", "-m", "closing")
CLO = _git(grepo, "rev-parse", "HEAD")
check("v69 enumerated closing transitions pass",
      cli._closing_transition_problems(pkgd, grepo, PRE, CLO) == [])
_put("img.png", "IMG2-CHANGED")
_git(grepo, "add", "-A")
_git(grepo, "commit", "-m", "tampered")
BAD = _git(grepo, "rev-parse", "HEAD")
_tp = cli._closing_transition_problems(pkgd, grepo, PRE, BAD)
check("v69 image change after diagnosis is caught",
      any("img.png" in p for p in _tp))


# ---------------------------------------------------------------
# v70 (Codex + Kiro r67 dispositions)

def _g70(cwd, *a):
    r = _sp.run(["git", "-C", cwd, *a], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


# unknown units are refused at the conversion choke point, never
# silently judged as nm (Kiro r67)
expect_error("v70 unknown unit token is refused", "bad_verbatim",
             lambda: gc.unit_factor_nm("mm"))
check("v70 micro unit factor", gc.unit_factor_nm("µm") == 1000.0)

# the candidate register is mandatory (Codex/Kiro r67): no register,
# no confirmatory batch
check("v70 missing candidate register is a problem",
      cli.candidate_register_problem(tmp, tmp, None, None) is not None)

# nested packages: git paths resolve package-relatively (Codex r67)
repo70 = os.path.join(tmp, "repo70")
os.makedirs(os.path.join(repo70, "sub"))
_sp.run(["git", "init", repo70], capture_output=True)
_g70(repo70, "config", "user.email", "t@t.t")
_g70(repo70, "config", "user.name", "t")
with open(os.path.join(repo70, "sub", "candidate_register.csv"), "w",
          encoding="utf-8") as f:
    f.write("candidate,status,reason,source\nA,include,documented estimator,pool\n")
_g70(repo70, "add", "-A")
_g70(repo70, "commit", "-m", "c1")
C70 = _g70(repo70, "rev-parse", "HEAD")
sub70 = os.path.join(repo70, "sub")
check("v70 nested package register matches its commits",
      cli.candidate_register_problem(sub70, repo70, C70, C70) is None)
# the attempts log must be committed, byte for byte, at closing
_log70 = os.path.join(repo70, "attempts.jsonl")
with open(_log70, "w", encoding="utf-8") as f:
    f.write('{"kind": "lineage"}\n')
check("v70 uncommitted attempts log is a problem",
      cli.attempts_log_committed_problem(_log70, repo70, C70) is not None)
# a results tree inside the same repo, committed with c2, for the
# two-directional commit matching checks below
rdir70 = os.path.join(repo70, "res70")
os.makedirs(rdir70)
for _nm70, _data70 in (("a.txt", "A"), ("b.txt", "B")):
    with open(os.path.join(rdir70, _nm70), "w", encoding="utf-8") as f:
        f.write(_data70)
_g70(repo70, "add", "-A")
_g70(repo70, "commit", "-m", "c2")
C70b = _g70(repo70, "rev-parse", "HEAD")
check("v70 committed attempts log matches",
      cli.attempts_log_committed_problem(_log70, repo70, C70b) is None)
with open(_log70, "a", encoding="utf-8") as f:
    f.write('{"kind": "diagnostic"}\n')
check("v70 uncommitted log append is a problem",
      cli.attempts_log_committed_problem(_log70, repo70, C70b) is not None)

# diagnose binds to the committed preliminary tree (Codex r67)
check("v70 preliminary tree accepts the committed state",
      cli._preliminary_tree_problems(sub70, repo70, C70) is None)
with open(os.path.join(sub70, "candidate_register.csv"), "a",
          encoding="utf-8") as f:
    f.write("tampered\n")
check("v70 preliminary tree refuses a working-tree edit",
      cli._preliminary_tree_problems(sub70, repo70, C70) is not None)

# commit matching is two-directional (Kiro r67): a committed file
# deleted from the results tree is a mismatch
check("v70 complete results tree matches its commit",
      cli._package_files_match_commit(rdir70, repo70, C70b) == [])
os.remove(os.path.join(rdir70, "b.txt"))
_pm70 = cli._package_files_match_commit(rdir70, repo70, C70b)
check("v70 committed file missing from disk is caught",
      any("b.txt" in p for p in _pm70))

# row-level input deviation separation (Codex r67): a wrong image
# hash is a row_input deviation, not a frame problem
ipkg = os.path.join(tmp, "input_pkg")
os.makedirs(ipkg)
with open(os.path.join(ipkg, "manifest.json"), "w", encoding="utf-8") as f:
    json.dump({}, f)
_irow = {c: "" for c in cli.REG_COLUMNS}
_irow.update({"paper_id": "PI", "condition_id": "CI", "panel_id": "a",
              "series_id": "SI", "role": "primary", "statistic": "mean_ecd",
              "population": "border_excluded",
              "population_basis": "confirmed",
              "aggregation": "single_field", "reported_verbatim": "500",
              "reported_value": "500", "reported_unit": "nm",
              "reported_precision": "100",
              "distribution_evidence": "none",
              "pixel_aspect": "square_attested",
              "image_path": os.path.basename(img_path),
              "roi_file": os.path.basename(roi_path),
              "calibration_file": os.path.basename(cal_path),
              "image_sha256": "0" * 64,
              "roi_sha256": gc.file_sha256(roi_path),
              "calibration_sha256": gc.file_sha256(cal_path),
              "acquisition_quote": "q", "acquisition_source": "s",
              "definition_quote": "d", "bar_label_verbatim": "500 nm"})
for _src in (img_path, roi_path, cal_path):
    _sh.copyfile(_src, os.path.join(ipkg, os.path.basename(_src)))
for _nm_csv in ("preliminary_registration.csv", "registration.csv"):
    with open(os.path.join(ipkg, _nm_csv), "w", encoding="utf-8",
              newline="") as f:
        _w = _csv.DictWriter(f, fieldnames=cli.REG_COLUMNS)
        _w.writeheader()
        _w.writerow(_irow)
_rows_i, _man_i, probs_i, rowin_i = cli.load_registration(
    ipkg, phase="closing")
check("v70 changed image is a row_input deviation, not a frame problem",
      rowin_i.get("PI/CI/a", (None,))[0] == "image_changed"
      and not any("hash mismatch" in p for p in probs_i))


# ---------------------------------------------------------------
# v71 (Codex + Kiro r68 dispositions)

# TSA accuracy: "unspecified" is unknown accuracy, not zero -- with
# no policy accuracy either, a 1-second separation establishes no
# ordering; a stated 1-second accuracy with a 5-second separation does
import types as _types


class _FakeRun:
    def __init__(self, text):
        self._text = text

    def __call__(self, cmd, capture_output=True, text=True):
        if "-signer" in cmd:
            # the extracted signer IS the pinned cert under the fake:
            # copy the -CAfile bytes so the fingerprints agree
            with open(cmd[cmd.index("-CAfile") + 1], "rb") as f:
                _ca_bytes = f.read()
            with open(cmd[cmd.index("-signer") + 1], "wb") as f:
                f.write(_ca_bytes)
        out = "Verification: OK" if "-verify" in cmd else self._text
        return _types.SimpleNamespace(returncode=0, stdout=out, stderr="")


def _token_info(text):
    fake = _FakeRun(text)
    orig = cli.subprocess.run
    cli.subprocess.run = fake.__call__
    try:
        def _tlv(payload):
            return bytes([0x30, len(payload)]) + payload
        _resp = _tlv(_tlv(b"status") + _tlv(b"TOKEN"))
        for _nm, _data in (("tok.tsr", _resp), ("data.bin", b"x"),
                           ("tsa.pem", b"x")):
            with open(os.path.join(tmp, _nm), "wb") as f:
                f.write(_data)
        ok, info = cli.verify_rfc3161_token_for_file(
            os.path.join(tmp, "tok.tsr"), os.path.join(tmp, "data.bin"),
            os.path.join(tmp, "tsa.pem"))
    finally:
        cli.subprocess.run = orig
    assert ok
    return info


_T1 = ("Time stamp: Oct 25 00:00:00 2026 GMT\n"
       "Accuracy: unspecified\nOrdering: no\n")
_T2 = ("Time stamp: Oct 25 00:00:01 2026 GMT\n"
       "Accuracy: unspecified\nOrdering: no\n")
_i1, _i2 = _token_info(_T1), _token_info(_T2)
check("v71 unspecified TSA accuracy stays unknown",
      _i1["accuracy_s"] is None
      and not cli.token_order_established(_i1, _i2, None))
_T3 = _T2.replace("00:00:01", "00:00:05").replace("unspecified", "1 seconds")
_T1a = _T1.replace("unspecified", "1 seconds")
_i1a, _i3 = _token_info(_T1a), _token_info(_T3)
check("v71 stated accuracy with wide separation orders tokens",
      _i1a["accuracy_s"] == 1.0
      and cli.token_order_established(_i1a, _i3, None))

# OpenSSL prints accuracy components in HEX (r69): "0x01 seconds,
# 0x01F4 millis" is 1.5 s -- a decimal parse reads 1.004 s and would
# accept a 3-second separation that must not establish ordering
_TH1 = ("Time stamp: Oct 25 00:00:00 2026 GMT\n"
        "Accuracy: 0x01 seconds, 0x01F4 millis, unspecified micros\n"
        "Ordering: no\n")
_TH2 = _TH1.replace("00:00:00", "00:00:03")
_TH3 = _TH1.replace("00:00:00", "00:00:04")
_ih1, _ih2, _ih3 = _token_info(_TH1), _token_info(_TH2), _token_info(_TH3)
check("v72 TSA accuracy parses hexadecimal components",
      _ih1["accuracy_s"] == 1.5
      and not cli.token_order_established(_ih1, _ih2, None)
      and cli.token_order_established(_ih1, _ih3, None))

# a literal own-interface address is local even when it is not a
# loopback (r69): patch the resolver the function consults
import socket as _sock
_orig_gai, _orig_ghn = _sock.getaddrinfo, _sock.gethostname
def _fake_gai(host, port, *a, **k):
    if host == "testhost":
        return [(2, 1, 6, "", ("192.0.2.8", 0))]
    return [(2, 1, 6, "", (host, 0))]
_sock.gethostname = lambda: "testhost"
_sock.getaddrinfo = _fake_gai
try:
    _own = cli._host_is_local("192.0.2.8")
    _foreign = cli._host_is_local("198.51.100.7")
finally:
    _sock.getaddrinfo, _sock.gethostname = _orig_gai, _orig_ghn
check("v72 literal own-interface IP is local, foreign literal is not",
      _own is True and _foreign is False)

# output directory names cannot collide across distinct identifiers
check("v72 row-id directory encoding is collision-free",
      cli._safe_dir("P__X/C/a") != cli._safe_dir("P/X__C/a")
      and cli._safe_dir("P/X/C") == "P%2FX%2FC")

# the runtime record carries the ABI identity the G1 gate compares
_rt = cli.runtime_record()
check("v72 runtime record carries ABI identity",
      "soabi" in _rt and "abiflags" in _rt)

# ---------------------------------------------------------------
# v73 (Codex + Kiro r70 dispositions)

# the sensitivity report obeys the reporting floor too (Codex r70):
# a variant that drops to N=29 is a variant no-result in the
# decomposition, not a reconstructed 500 nm "ok"
def _sr_summary(mean, n, grains):
    blk = {"status": "ok" if mean is not None else "insufficient_grains",
           "mean": mean, "median": mean, "sd": 40.0,
           "N": n if mean is not None else 0}
    return {"ecd": {"border_excluded": blk, "border_included": blk},
            "lbar": {"status": "ok", "lbar_nm": 480.0, "segment_total": 120,
                     "line_length_total": 57600.0},
            "grains": grains, "config": {"d_expected_nm": 300},
            "calibration": {"u": 0.02}}

_sr_row = {"paper_id": "P1", "condition_id": "C1", "panel_id": "a",
           "series_id": "S1", "statistic": "mean_ecd",
           "population": "border_excluded",
           "aggregation": "multi_field_pooled", "role": "primary",
           "_u": 0.02, "_nm_per_px": 2.5}
_sr_g = ([{"ecd_nm": 500.0, "touches_border": False, "used": True}] * 29
         + [{"ecd_nm": 100.0, "touches_border": False, "used": True}])
_sr_prim = _sr_summary(486.667, 30, _sr_g)
_sr_sums = {(cli.row_id_of(_sr_row), k): _sr_prim for k in cli.RUN_KINDS}
_sr_sums[(cli.row_id_of(_sr_row), "sensitivity_1.4")] = \
    _sr_summary(None, 0, _sr_g[:29])
_sr_pairs = {(cli.row_id_of(_sr_row), "sensitivity_1.4"):
             [(500.0, 500.0)] * 29,
             (cli.row_id_of(_sr_row), "sensitivity_0.7"):
             [(500.0, 500.0)] * 29}
_sr_rep = cli._sensitivity_report([_sr_row], _sr_sums, _sr_pairs, set())
check("v73 sub-floor variant is not_decomposable in the report",
      _sr_rep["P1/C1"]["sensitivity_1.4"]["status"] == "not_decomposable"
      and _sr_rep["P1/C1"]["sensitivity_1.4"]["reason"] == "variant no-result")

# register status tokens are exactly include/exclude (Kiro r70)
with open(os.path.join(repo70, "sub", "candidate_register.csv"), "w",
          encoding="utf-8") as f:
    f.write("candidate,status,reason,source\nA,included,documented estimator,pool\n")
_g70(repo70, "add", "-A")
_g70(repo70, "commit", "-m", "c2")
_C70b = _g70(repo70, "rev-parse", "HEAD")
check("v73 register status 'included' is refused",
      cli.candidate_register_problem(sub70, repo70, _C70b, _C70b) is not None)

# a measured row must establish its unit (Kiro r70)
pkg_u = _write_pkg("pkg_unit", [
    _blank_row(role="primary", series_id="S1", panel_id="a",
               reported_unit="", reported_verbatim="500",
               distribution_evidence="published",
               sub90_fraction_reported="indeterminate",
               statistic="mean_ecd", population="border_excluded",
               aggregation="multi_field_pooled")])
_rows, _man, probs_u, _ri = cli.load_registration(pkg_u, phase="preliminary")
check("v73 unitless measured value is a registration problem",
      any("unit is not" in x and "established" in x for x in probs_u))

# identifiers cannot carry the row-identity separator (Codex r70)
pkg_i = _write_pkg("pkg_ident", [_blank_row(paper_id="P/X")])
_rows, _man, probs_i, _ri = cli.load_registration(pkg_i, phase="preliminary")
check("v73 identifier with a path separator is refused",
      any("path separator" in x for x in probs_i))

# inventory: duplicate keys and uncited axis records (Kiro r70)
pkg_v = _write_pkg("pkg_inv", [_blank_row(condition_id="C1")])
with open(os.path.join(pkg_v, "condition_inventory.csv"), "w",
          newline="", encoding="utf-8") as f:
    w = _csv.writer(f)
    w.writerow(["paper_id", "condition_id", "axis_label", "axis_quote",
                "exclusion_reason"])
    w.writerow(["P1", "C1", "annealing", "quoted axis", "coverage"])
    w.writerow(["P1", "C1", "annealing", "quoted axis", "coverage"])
_rows, _man, probs_v, _ri = cli.load_registration(pkg_v, phase="preliminary")
check("v73 duplicate inventory rows are a problem",
      any("duplicate" in x and "condition_inventory" in x for x in probs_v))
pkg_w = _write_pkg("pkg_inv2", [_blank_row(condition_id="C1")])
with open(os.path.join(pkg_w, "condition_inventory.csv"), "w",
          newline="", encoding="utf-8") as f:
    w = _csv.writer(f)
    w.writerow(["paper_id", "condition_id", "axis_label", "axis_quote",
                "exclusion_reason"])
    w.writerow(["P1", "C1", "", "", "coverage"])
_rows, _man, probs_w, _ri = cli.load_registration(pkg_w, phase="preliminary")
check("v73 registered condition without an axis citation is a problem",
      any("axis_label" in x for x in probs_w))

# the documented diagnose option exists (Codex r70)
_help = _sp.run([sys.executable, "-m", "audit_app.grain_cli",
                 "diagnose", "--help"], capture_output=True, text=True,
                cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
check("v73 diagnose accepts --attempts-log",
      _help.returncode == 0 and "--attempts-log" in _help.stdout)

# ---------------------------------------------------------------
# v74 (Codex + Kiro r71 dispositions)

# excluded ledger rows keep their documented blank panel_id (Codex
# r71-1: the v73 identifier rule fired before the role branch)
check("v74 excluded rows with blank panel_id raise no identifier problem",
      not any("identifier" in x or "path separator" in x
              for x in probs_a))

# a measured row with an empty or Windows-reserved panel_id is refused
pkg_p = _write_pkg("pkg_panel", [
    _blank_row(role="primary", series_id="S1", panel_id="a:b",
               reported_verbatim="500 nm",
               distribution_evidence="published",
               sub90_fraction_reported="indeterminate",
               statistic="mean_ecd", population="border_excluded",
               aggregation="multi_field_pooled")])
_rows, _man, probs_p, _ri = cli.load_registration(pkg_p, phase="preliminary")
check("v74 reserved-character panel_id is refused",
      any("reserved character" in x for x in probs_p))

# identifiers are canonicalized in place (stripped), like enum fields
pkg_s = _write_pkg("pkg_strip", [_blank_row(paper_id=" P1 ")])
_rows_s, _man, probs_s, _ri = cli.load_registration(pkg_s, phase="preliminary")
check("v74 identifiers are stripped in place",
      _rows_s and _rows_s[0]["paper_id"] == "P1")

# the directory encoding is portable: only [A-Za-z0-9.%-] survives
_sd = cli._safe_dir("P/a:b?c d")
check("v74 safe_dir output is Windows-portable and injective",
      all(ch.isalnum() or ch in ".%-" for ch in _sd)
      and _sd == "P%2Fa%3Ab%3Fc%20d")

# an inventory condition with no registration row is a problem (Kiro
# r71): omission is one role=excluded row, not an inventory note
pkg_x = _write_pkg("pkg_invx", [_blank_row(condition_id="C1")])
with open(os.path.join(pkg_x, "condition_inventory.csv"), "w",
          newline="", encoding="utf-8") as f:
    w = _csv.writer(f)
    w.writerow(["paper_id", "condition_id", "axis_label", "axis_quote",
                "exclusion_reason"])
    w.writerow(["P1", "C9", "annealing", "quoted axis", "coverage"])
_rows, _man, probs_x, _ri = cli.load_registration(pkg_x, phase="preliminary")
check("v74 inventory-only condition is refused",
      any("no registration row" in x for x in probs_x))

# diagnose's attempt-log gate (Codex r71-5), exercised directly
repo74 = os.path.join(tmp, "repo74")
os.makedirs(os.path.join(repo74, "pkg"))
_sp.run(["git", "init", repo74], capture_output=True)
_g70(repo74, "config", "user.email", "t@t.t")
_g70(repo74, "config", "user.name", "t")
_log74 = os.path.join(repo74, "pkg", "attempts.jsonl")
with open(_log74, "w", encoding="utf-8") as f:
    f.write('{"kind": "init"}\n')
_g70(repo74, "add", "-A")
_g70(repo74, "commit", "-m", "prelim")
_C74 = _g70(repo74, "rev-parse", "HEAD")
check("v74 diagnose log gate accepts committed prefix + appendage",
      cli._diagnose_log_problem(os.path.join(repo74, "pkg"), repo74,
                                _C74, _log74) is None)
with open(_log74, "a", encoding="utf-8") as f:
    f.write('{"kind": "diagnostic"}\n')
check("v74 diagnose log gate accepts appended entries",
      cli._diagnose_log_problem(os.path.join(repo74, "pkg"), repo74,
                                _C74, _log74) is None)
with open(_log74, "w", encoding="utf-8") as f:
    f.write('{"kind": "forged"}\n')
check("v74 diagnose log gate refuses a rewritten log",
      cli._diagnose_log_problem(os.path.join(repo74, "pkg"), repo74,
                                _C74, _log74) is not None)


def _reg_pkg(dirname, row_over, manifest_over=None, extra_files=None):
    d = os.path.join(tmp, dirname)
    os.makedirs(d)
    man = {}
    if manifest_over:
        man.update(manifest_over)
    with open(os.path.join(d, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(man, f)
    r = {c: "" for c in cli.REG_COLUMNS}
    r.update({"paper_id": "PI", "condition_id": "CI", "panel_id": "a",
              "series_id": "SI", "role": "primary",
              "statistic": "mean_ecd", "population": "border_excluded",
              "population_basis": "confirmed",
              "aggregation": "single_field", "reported_verbatim": "500",
              "reported_value": "500", "reported_unit": "nm",
              "reported_precision": "100", "distribution_evidence": "none",
              "pixel_aspect": "square_attested",
              "image_path": os.path.basename(img_path),
              "roi_file": os.path.basename(roi_path),
              "calibration_file": os.path.basename(cal_path),
              "image_sha256": gc.file_sha256(img_path),
              "roi_sha256": gc.file_sha256(roi_path),
              "calibration_sha256": gc.file_sha256(cal_path),
              "acquisition_quote": "q", "acquisition_source": "s",
              "definition_quote": "d", "bar_label_verbatim": "500 nm"})
    r.update(row_over)
    for _src in (img_path, roi_path, cal_path):
        _sh.copyfile(_src, os.path.join(d, os.path.basename(_src)))
    if extra_files:
        for name, data in extra_files.items():
            with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                f.write(data)
    for _nm_csv in ("preliminary_registration.csv", "registration.csv"):
        with open(os.path.join(d, _nm_csv), "w", encoding="utf-8",
                  newline="") as f:
            _w = _csv.DictWriter(f, fieldnames=cli.REG_COLUMNS)
            _w.writeheader()
            _w.writerow(r)
    return d


# a NaN reported SD is refused at registration (Codex r68): with the
# finite-parsing _f it can no longer slip past the derivation check
_pk = _reg_pkg("nan_pkg", {"reported_sd_verbatim": "5",
                           "reported_sd": "nan"})
_r, _m, _pr, _ri = cli.load_registration(_pk, phase="closing")
check("v71 NaN reported_sd is a registration problem",
      any("reported_sd" in p for p in _pr))

# all_labels is intercept-only (Kiro/Codex r68)
_pk = _reg_pkg("combo_pkg", {"population": "all_labels"})
_r, _m, _pr, _ri = cli.load_registration(_pk, phase="closing")
check("v71 mean_ecd + all_labels is refused at registration",
      any("all_labels" in p for p in _pr))

# every registered condition must appear in the inventory (r68)
_pk = _reg_pkg("inv_pkg", {}, extra_files={
    "condition_inventory.csv":
        "paper_id,condition_id,axis_label,exclusion_reason\n"
        "PI,OTHER,x,\n"})
_r, _m, _pr, _ri = cli.load_registration(_pk, phase="closing")
check("v71 registered condition missing from inventory is refused",
      any("missing from condition_inventory" in p for p in _pr))

# an out-of-bounds panel_bbox cannot slice-validate a crop (Kiro r68)
_parent_sha = gc.file_sha256(img_path)
_pk = _reg_pkg("bbox_pkg",
               {"parent_sha256": _parent_sha,
                "panel_bbox": "[-5, 0, 10, 10]"},
               manifest_over={"parent_files":
                              {_parent_sha: os.path.basename(img_path)}})
_r, _m, _pr, _ri = cli.load_registration(_pk, phase="closing")
check("v71 negative panel_bbox is refused at registration",
      any("panel_bbox" in p for p in _pr))

# a header-only candidate register authenticates nothing (r68)
_regdir = os.path.join(tmp, "regonly")
os.makedirs(_regdir)
with open(os.path.join(_regdir, "candidate_register.csv"), "w",
          encoding="utf-8") as f:
    f.write("candidate,status,reason\n")
check("v71 header-only candidate register is a problem",
      cli.candidate_register_problem(_regdir, _regdir, None, None)
      is not None)

# hand-computed intercept oracle (Codex r68): 64x64 vertical stripes
# of width 8 -- spacing rhu(64/8)=8, offset 4; horizontal lines
# (y=4,12,...,60) cross 7 boundaries each (8 segments x 8 lines = 64),
# vertical lines sit inside stripes (1 segment x 8 = 8); total 72
# segments over 16 lines x 64 px = 1024 px of test line
_stripes = np.tile(np.repeat(np.arange(1, 9, dtype=np.int32), 8), (64, 1))
_lb = gc.intercept_lbar(_stripes, 2.0)
check("v71 intercept matches the hand-computed oracle",
      _lb["segment_total"] == 72
      and abs(_lb["lbar_nm"] - 2048.0 / 72) < 1e-9)

# --- FINAL GATE: blocks appended after the mid-file banner are gated too
# ---------------------------------------------------------------
# v75 (Codex + Kiro r72 dispositions)

# register rows must declare their provenance (spec 4.1)
_regdir2 = os.path.join(tmp, "regsrc")
os.makedirs(_regdir2)
with open(os.path.join(_regdir2, "candidate_register.csv"), "w",
          encoding="utf-8") as f:
    f.write("candidate,status,reason\nA,include,ok\n")
check("v75 register row without source is a problem",
      "source" in (cli.candidate_register_problem(
          _regdir2, _regdir2, None, None) or ""))
with open(os.path.join(_regdir2, "candidate_register.csv"), "w",
          encoding="utf-8") as f:
    f.write("candidate,status,reason,source\nA,include,ok,expansion\n")
check("v75 expansion rows without a protocol are a problem",
      cli.expansion_protocol_problem({}, _regdir2) is not None)
check("v75 header-only register needs no protocol",
      cli.expansion_protocol_problem({}, _regdir) is None)

# a non-object bar is a coded error, not an AttributeError (r72)
expect_error("v75 non-object bar is bad_calibration", "bad_calibration",
             lambda: gc.compute_calibration(
                 {"image_sha256": "h", "image_width": 4,
                  "image_height": 4, "bar": []}, "h", 4, 4))

if os.environ.get("GRAIN_FIXTURE_SUITE_NESTED"):
    print("SKIP v75 fixture-command baseline sections (nested invocation from cmd_fixture)")
else:
    # --write-baseline is a recording act on EVERY invocation (r72)
    import types as _types
    _fix_out = os.path.join(tmp, "fixw")
    _fix_base = os.path.join(tmp, "fixbase.json")
    _ns = _types.SimpleNamespace(out=_fix_out, write_baseline=True,
                                 baseline_path=_fix_base, config=None)
    _rc1 = cli.cmd_fixture(_ns)
    _rep1 = json.load(open(os.path.join(_fix_out, "g1_report.json")))
    _rc2 = cli.cmd_fixture(_ns)
    _rep2 = json.load(open(os.path.join(_fix_out, "g1_report.json")))
    check("v75 --write-baseline never issues a gate verdict",
          _rc1 == 0 and _rc2 == 0
          and _rep1["verdict"] == "BASELINE_WRITTEN"
          and _rep2["verdict"] == "BASELINE_WRITTEN")

# G1 report authentication enforces suites + committed baseline (r72)
_g1dir = os.path.join(tmp, "g1synth")
os.makedirs(_g1dir)
_head = _sp.run(["git", "-C", cli.REPO_ROOT, "rev-parse", "HEAD"],
                capture_output=True, text=True).stdout.strip()


_have_entry = (cli.runtime_record()["platform_tag"]
               in json.load(open(cli.BASELINE_PATH))["platforms"])

def _synth_report(**over):
    _tag = cli.runtime_record()["platform_tag"]
    # bootstrap (Codex r90 MINOR): on a platform whose baseline
    # entry does not exist yet (a first --write-baseline run),
    # there are no recorded artifacts to mirror; verify then
    # reports the missing entry as a controlled problem instead
    # of this helper crashing on the lookup
    _plats = json.load(open(cli.BASELINE_PATH))["platforms"]
    _arts = _plats[_tag]["artifacts"] if _tag in _plats else {}
    _per_image = [{"name": os.path.splitext(os.path.basename(k))[0],
                   "pass": True}
                  for k in _arts if k.endswith(".png")]
    r = {"verdict": "PASS",
         "core_set_hash": cli.core_set_hash(cli.core_file_set()),
         "config_hash": gc.config_hash(gc.default_config()),
         "fixture_baseline_hash": gc.file_sha256(cli.BASELINE_PATH),
         "baseline_commit": _head,
         "libraries": cli.library_versions(),
         "env_lock_sha256": cli.env_lock_hash(),
         "runtime": cli.runtime_record(),
         "suites": {n: {"exit_code": 0, "passed": True, "skips": 0,
                        "sha256": gc.file_sha256(os.path.join(
                            cli.REPO_ROOT, "tests", s))}
                    for n, s in (("units", "test_grain_units.py"),
                                 ("judge", "test_grain_judge.py"))},
         "per_image": _per_image}
    r.update(over)
    return r


def _verify(report):
    rp = os.path.join(_g1dir, "g1_report.json")
    with open(rp, "w", encoding="utf-8") as f:
        json.dump(report, f)
    man = {"core_set_hash": cli.core_set_hash(cli.core_file_set()),
           "g1_report": {"path": rp, "sha256": gc.file_sha256(rp)}}
    return cli.verify_g1_report(man, _g1dir)


if _have_entry:
    if _head:
        check("v75 synthetic valid G1 report authenticates",
              _verify(_synth_report()) == [])
    else:
        # a non-repo working copy cannot bind a baseline commit; every
        # OTHER authentication layer must still pass cleanly
        _probs = _verify(_synth_report(baseline_commit=None))
        check("v75 synthetic valid G1 report authenticates "
              "(non-repo copy: only the commit binding unmet)",
              _probs and all("baseline_commit" in x for x in _probs))
    check("v75 G1 report without suites is refused",
          any("suite" in x for x in _verify(_synth_report(suites={}))))
    _bad = _synth_report()
    _bad["suites"]["units"]["passed"] = False
    _bad["suites"]["units"]["exit_code"] = 1
    check("v75 G1 report with a failed suite is refused",
          _verify(_bad) != [])
    check("v75 G1 report without baseline_commit is refused",
          any("baseline_commit" in x
              for x in _verify(_synth_report(baseline_commit=None))))

    # ---------------------------------------------------------------
    # v76 (Codex + Kiro r73 dispositions)

    # intercept rows must declare the all-labels population (Kiro r73)
    pkg_i = _write_pkg("pkg_intercept_pop", [
        _blank_row(role="primary", series_id="S1", panel_id="a",
                   statistic="intercept", population="border_excluded",
                   reported_verbatim="500 nm",
                   distribution_evidence="published",
                   sub90_fraction_reported="indeterminate",
                   aggregation="multi_field_pooled")])
    _rows, _man, probs_i, _ri = cli.load_registration(pkg_i, phase="preliminary")
    check("v76 intercept row with a border population is refused",
          any("all_labels" in x for x in probs_i))

    # the loader refuses containers outside the frozen format set (Kiro)
    from PIL import Image as _PILImage
    _gif = os.path.join(tmp, "tiny.gif")
    _PILImage.new("L", (8, 8), 128).save(_gif)
    expect_error("v76 GIF input is refused by format", "unsupported_image_format",
                 lambda: gc.load_image_gray(_gif))

    # a non-object dataset bar is a coded error too (Codex r73-7)
    expect_error("v76 non-object dataset bar is bad_calibration",
                 "bad_calibration",
                 lambda: gc.compute_dataset_calibration(
                     {"scope": "dataset", "bar": []}))

    # a G1 report naming an unknown platform tag authenticates nothing
    _tampered = _synth_report()
    _tampered["runtime"] = dict(_tampered["runtime"], platform_tag="plan9")
    check("v76 G1 report with a foreign platform tag is refused",
          _verify(_tampered) != [])
    _hollow = _synth_report()
    _hollow["per_image"] = [{"name": "bad", "pass": False}]
    check("v79 G1 report with a failing fixture image is refused",
          any("fixture" in x for x in _verify(_hollow)))
    _hollow2 = _synth_report()
    del _hollow2["per_image"]
    check("v79 G1 report without fixture results is refused",
          any("per-image" in x for x in _verify(_hollow2)))
else:
    print("SKIP G1 synthetic-report checks "
          "(no baseline entry for this platform yet)")

# ---------------------------------------------------------------
# v77 (Codex r74 CRITICAL x2 + MAJOR x2 + MINOR, Kiro r74 CRITICAL)

# an uninventoried distribution is not a verified payload (F5)
_uninv = cli.verify_installed_manifest(
    {"demo": {"version": "1.0", "files": None}},
    current={"demo": {"version": "1.0", "files": None}})
check("v77 uninventoried payload is a verification problem",
      any("inventory unavailable" in x for x in _uninv))

# the remote scheme list is enforced (F6)
_sch = cli.remote_host_problem(
    {"remote_host": "example.invalid",
     "remote_url": "http://example.invalid/repo.git"})
check("v77 http remote_url is refused by scheme",
      _sch is not None and "scheme" in _sch)

# ---------------------------------------------------------------
# v78 (Codex r75 CRITICAL + MAJOR x4 + MINOR, Kiro r75 HIGH x2)

# fractional-second RFC 3161 timestamps parse (Codex r75)
check("v78 fractional TSA timestamp parses",
      cli._parse_tsa_time("Oct 25 00:00:00.123 2026") is not None)

# IPv6 loopback remotes are parsed as hosts, not as "[" (Kiro r75)
_v6 = cli.remote_host_problem(
    {"remote_host": "::1", "remote_url": "ssh://git@[::1]/repo.git"})
check("v78 IPv6 loopback remote is refused", _v6 is not None)

# candidate-register join: an included candidate that never reaches
# the inventory or registration is a scope problem (Codex r75)
pkg_j = _write_pkg("pkg_register_join", [
    _blank_row(role="primary", series_id="S1", panel_id="a",
               statistic="mean_ecd", population="border_excluded",
               reported_verbatim="500 nm",
               distribution_evidence="published",
               sub90_fraction_reported="indeterminate",
               aggregation="multi_field_pooled")])
with open(os.path.join(pkg_j, "condition_inventory.csv"), "w",
          encoding="utf-8") as f:
    f.write("paper_id,condition_id,axis_label,axis_quote,exclusion_reason\n"
            "P1,C1,dose,\"dose axis\",\n")
with open(os.path.join(pkg_j, "candidate_register.csv"), "w",
          encoding="utf-8") as f:
    f.write("candidate,status,reason,source\n"
            "P1,include,survey,pool\n"
            "PX,include,survey,pool\n")
_rows, _man, probs_j, _ri = cli.load_registration(pkg_j,
                                                  phase="preliminary")
check("v78 included-but-unregistered candidate is a problem",
      any("PX" in x and "candidate register" in x for x in probs_j))

# ---------------------------------------------------------------
# v79 (Codex r76 CRITICAL + MAJOR x3, Kiro r76 CRITICAL + HIGH)

# a negative policy accuracy cannot manufacture ordering (r76)
_o = cli.token_order_established(
    {"gen_time": "Oct 25 00:00:10 2026", "accuracy_s": None,
     "ordering": False},
    {"gen_time": "Oct 25 00:00:09 2026", "accuracy_s": None,
     "ordering": False}, default_accuracy_s=-1)
check("v79 negative accuracy establishes no ordering", _o is False)
_o2 = cli.token_order_established(
    {"gen_time": "Oct 25 00:00:10 2026", "accuracy_s": 1.0,
     "ordering": False},
    {"gen_time": "Oct 25 00:00:10 2026", "accuracy_s": 1.0,
     "ordering": False})
check("v79 equal timestamps establish no ordering", _o2 is False)

# nanosecond-precision TSA timestamps still parse (r76 MINOR)
check("v79 nine-digit fractional TSA timestamp parses",
      cli._parse_tsa_time("Oct 25 00:00:00.123456789 2026") is not None)

# ---------------------------------------------------------------
# v80 (Kiro r77 HIGH 1 + MEDIUM 2)

# fixture Voronoi ties go to the lowest site index (spec 2.6)
_tie_sites = np.array([[0.5, 0.5], [2.5, 0.5]])
_tie_lab = gc.voronoi_labels(_tie_sites, 3)
check("v80 Voronoi exact ties resolve to the lowest site index",
      _tie_lab[0, 1] == 1 and _tie_lab[1, 1] == 1
      and _tie_lab[0, 0] == 1 and _tie_lab[0, 2] == 2)

# ---------------------------------------------------------------
# v81 (Kiro r78 HIGH 1 + MEDIUM)

# groove_excluded_counts mirrors the grain table's area definition
_lab81 = np.zeros((4, 5), np.int32)
_lab81[0:2, 0:3] = 1
_lab81[2:4, 2:5] = 2
_gm81 = np.zeros((4, 5), bool)
_gm81[0, 0] = True
_gm81[3, 4] = True
_cnt81 = gc.groove_excluded_counts(_lab81, _gm81)
check("v81 groove-excluded counts match the table definition",
      _cnt81 == {1: 5, 2: 5})

# the analyze writer persists the groove mask and binds it: the
# summary hash matches the file, and every recorded area and gate
# membership recomputes from labels + mask
import tifffile as _tf81
_groove_file = os.path.join(out_ok, "groove_mask.tif")
check("v81 analyze persists groove_mask.tif bound by hash",
      os.path.isfile(_groove_file)
      and gc.labels_canonical_hash(_tf81.imread(_groove_file))
      == _summ_ok["groove_mask_sha256"])
_lab_ok = _tf81.imread(os.path.join(out_ok, "labels.tif"))
_cnt_ok = gc.groove_excluded_counts(
    _lab_ok, _tf81.imread(_groove_file).astype(bool))
_nmpp81 = _summ_ok["calibration"]["nm_per_px"]
_gate81 = np.pi * (_summ_ok["config"]["gate_frac"]
                   * (_summ_ok["config"]["d_expected_nm"]
                      / _nmpp81)) ** 2 / 4.0
check("v81 recorded areas and gate membership recompute exactly",
      all(abs(g["area_nm2"] - _cnt_ok.get(g["grain_label"], 0)
              * _nmpp81 ** 2) <= 1e-6 * max(
                  1.0, _cnt_ok.get(g["grain_label"], 0) * _nmpp81 ** 2)
          and g["used"] == (_cnt_ok.get(g["grain_label"], 0)
                            >= _gate81)
          for g in _summ_ok["grains"]))

# a corrupt image is the coded hard error, never a Pillow traceback
_bad81 = os.path.join(tmp, "corrupt.png")
with open(_bad81, "wb") as f:
    f.write(b"this is not an image at all")
rc = subprocess.run([sys.executable, "-m", "audit_app.grain_cli",
                     "analyze", "--image", _bad81,
                     "--calibration", cal_path, "--roi", roi_path,
                     "--out", os.path.join(tmp, "out_corrupt")],
                    capture_output=True, text=True,
                    cwd=os.path.dirname(os.path.dirname(
                        os.path.abspath(__file__))))
check("v81 corrupt image exits 1 with image_load_failed",
      rc.returncode == 1 and "image_load_failed" in rc.stdout
      and "Traceback" not in rc.stderr)

# ---------------------------------------------------------------
# v82 (r79): lineage head + truncated image

# a log containing only the current diagnostic (no lineage head) is
# refused by attempts_log_problem before any other check can pass
_log82 = os.path.join(tmp, "attempts_headless.jsonl")
cli.append_attempt(_log82, {"kind": "diagnostic",
                            "preliminary_commit": "PX",
                            "diagnostics_sha256": "z"})
_prob82 = cli.attempts_log_problem(
    _log82, {"attempts_log_sha256": gc.file_sha256(_log82),
             "preliminary_commit": "PX"}, tmp, "")
check("v82 headless attempts log is refused",
      _prob82 is not None and "lineage" in _prob82, )

# a PNG with a valid header but a truncated payload is the coded
# image_load_failed, not a raw Pillow/OSError leak (r79)
import io as _io82
_buf82 = _io82.BytesIO()
Image.fromarray((np.random.rand(24, 24) * 255).astype(np.uint8)).save(
    _buf82, format="PNG")
_png82 = _buf82.getvalue()
_trunc82 = os.path.join(tmp, "truncated.png")
with open(_trunc82, "wb") as f:
    f.write(_png82[:len(_png82) // 2])
# the truncated file gets its OWN bound calibration/roi pair: with
# the original pair the run would (correctly) stop at the image
# binding check and never reach the decoder under test
_sha82 = gc.file_sha256(_trunc82)
_cal82 = os.path.join(tmp, "trunc.cal.json")
with open(_cal82, "w", encoding="utf-8") as f:
    json.dump({"nm_per_px": 2.5, "uncertainty_rel": 0.01,
               "source": "fixture", "image_sha256": _sha82,
               "image_width": 24, "image_height": 24}, f)
_roi82 = os.path.join(tmp, "trunc.roi.json")
with open(_roi82, "w", encoding="utf-8") as f:
    json.dump({"roi": None, "annotation_strip_bbox": None,
               "annotation_free_confirmed": True,
               "modality": "SE-SEM-top-view",
               "eligibility": {"grooves_continuous": True,
                                 "full_coverage": True},
               "image_sha256": _sha82, "image_width": 24,
               "image_height": 24}, f)
rc = subprocess.run([sys.executable, "-m", "audit_app.grain_cli",
                     "analyze", "--image", _trunc82,
                     "--calibration", _cal82, "--roi", _roi82,
                     "--out", os.path.join(tmp, "out_trunc")],
                    capture_output=True, text=True,
                    cwd=os.path.dirname(os.path.dirname(
                        os.path.abspath(__file__))))
check("v82 truncated PNG exits 1 with image_load_failed",
      rc.returncode == 1 and "image_load_failed" in rc.stdout
      and "Traceback" not in rc.stderr)

# --- v83 (r80): lineage locations are content-addressed ---------------
# the predecessor package and log live at DIFFERENT paths than the
# successor's (spec 4.2: a separate log file per lineage); the chain
# must still verify -- predecessor artifacts are located by content
_repo62 = os.path.join(tmp, "repo62")
_bare62 = os.path.join(tmp, "bare62.git")
os.makedirs(_repo62)
_sp.run(["git", "init", "--bare", "-q", _bare62], check=True,
        capture_output=True)
def _g62(*a):
    _sp.run(["git", "-C", _repo62, *a], check=True, env=_env57,
            capture_output=True)
_g62("init", "-q")
_g62("remote", "add", "origin", _bare62)
_pkg62a = os.path.join(_repo62, "batch1", "pkg")
os.makedirs(_pkg62a)
_diag62a = os.path.join(_pkg62a, "diagnostics.json")
with open(_diag62a, "w", encoding="utf-8") as f:
    f.write("{}")
_g62("add", ".")
_g62("commit", "-qm", "preliminary-1")
_A62 = _sp.run(["git", "-C", _repo62, "rev-parse", "HEAD"],
               capture_output=True, text=True, env=_env57).stdout.strip()
_log62a = os.path.join(_repo62, "batch1", "attempts_B1.jsonl")
cli.append_attempt(_log62a, {"kind": "lineage", "previous_batch": "",
                             "previous_results_commit": ""})
cli.append_attempt(_log62a, {"kind": "diagnostic",
                             "preliminary_commit": _A62,
                             "diagnostics_sha256": gc.file_sha256(_diag62a)})
with open(os.path.join(_pkg62a, "manifest.json"), "w",
          encoding="utf-8") as f:
    json.dump({"preliminary_commit": _A62,
               "attempts_log_sha256": gc.file_sha256(_log62a)}, f)
_g62("add", ".")
_g62("commit", "-qm", "registration closing-1")
_B62 = _sp.run(["git", "-C", _repo62, "rev-parse", "HEAD"],
               capture_output=True, text=True, env=_env57).stdout.strip()
os.makedirs(os.path.join(_repo62, "results"))
with open(os.path.join(_repo62, "results", "results_manifest.json"),
          "w", encoding="utf-8") as f:
    json.dump({"registration_commit": _B62}, f)
_g62("add", ".")
_g62("commit", "-qm", "results-1")
_R62 = _sp.run(["git", "-C", _repo62, "rev-parse", "HEAD"],
               capture_output=True, text=True, env=_env57).stdout.strip()
os.makedirs(os.path.join(_repo62, "verdicts"))
with open(os.path.join(_repo62, "verdicts", _R62 + ".json"),
          "w", encoding="utf-8") as f:
    json.dump({"registration_commit": _B62, "results_commit": _R62,
               "verdict": "PASS"}, f)
_g62("add", ".")
_g62("commit", "-qm", "verdict-1")
_V62 = _sp.run(["git", "-C", _repo62, "rev-parse", "HEAD"],
               capture_output=True, text=True, env=_env57).stdout.strip()
_pkg62b = os.path.join(_repo62, "batch2", "pkg2")
os.makedirs(_pkg62b)
_diag62b = os.path.join(_pkg62b, "diagnostics.json")
with open(_diag62b, "w", encoding="utf-8") as f:
    f.write("{}")
with open(os.path.join(_pkg62b, "notes.txt"), "w", encoding="utf-8") as f:
    f.write("successor")
_g62("add", ".")
_g62("commit", "-qm", "preliminary-2")
_C62 = _sp.run(["git", "-C", _repo62, "rev-parse", "HEAD"],
               capture_output=True, text=True, env=_env57).stdout.strip()
_g62("push", "-q", "origin", "HEAD:refs/heads/main")
_log62b = os.path.join(_repo62, "attempts_B2.jsonl")
with open(_log62a, "rb") as f:
    _b62 = f.read()
with open(_log62b, "wb") as f:
    f.write(_b62)
cli.append_attempt(_log62b, {"kind": "lineage", "previous_batch": _V62,
                             "previous_results_commit": _R62})
cli.append_attempt(_log62b, {"kind": "diagnostic",
                             "preliminary_commit": _C62,
                             "diagnostics_sha256": gc.file_sha256(_diag62b)})
_man62 = {"attempts_log_sha256": gc.file_sha256(_log62b),
          "preliminary_commit": _C62}
check("v83 renamed lineage paths still verify (content-addressed)",
      cli.attempts_log_problem(_log62b, _man62, _pkg62b, _repo62) is None)

# --- v83 (r80): findings merge as code sets ----------------------------
_fdir83 = os.path.join(tmp, "find83")
os.makedirs(_fdir83)
_entries83 = [{"row_id": "P1/C1/panel", "run_kind": "primary",
               "labels_sha256": "LH"}]
def _find83(findings):
    _fp = os.path.join(_fdir83, "eligibility_findings.json")
    with open(_fp, "w", encoding="utf-8") as f:
        json.dump({"findings": findings}, f)
    _res = {"findings_sha256": gc.file_sha256(_fp)}
    return cli.findings_problems(_fdir83, _res, _entries83, {})
_f1 = {"paper_id": "P1", "condition_id": "C1",
       "criterion": "grooves_continuous", "note": "n", "detail": "LH"}
_f2 = dict(_f1, criterion="full_coverage")
_probs83, _devs83 = _find83([_f1, _f2])
check("v83 both eligibility criteria merge into one code set",
      _probs83 == [] and _devs83 == {("P1", "C1"): {"eligibility_deviation"}})
_probs83, _devs83 = _find83([_f1, dict(_f1)])
check("v83 exact duplicate finding is a problem",
      any("duplicate" in p for p in _probs83))

if os.environ.get("GRAIN_FIXTURE_SUITE_NESTED"):
    print("SKIP v83 fixture-command malformed-baseline section (nested invocation from cmd_fixture)")
else:
    # --- v83 (r80): malformed baseline entry is INVALID, not a crash ------
    _fix_out83 = os.path.join(tmp, "fixw83")
    _fix_base83 = os.path.join(tmp, "fixbase83.json")
    _ns83w = _types.SimpleNamespace(out=_fix_out83, write_baseline=True,
                                    baseline_path=_fix_base83, config=None)
    cli.cmd_fixture(_ns83w)
    _bdoc83 = json.load(open(_fix_base83))
    _tag83 = next(iter(_bdoc83["platforms"]))
    _bdoc83["platforms"][_tag83] = "garbage"
    with open(_fix_base83, "w", encoding="utf-8") as f:
        json.dump(_bdoc83, f)
    _ns83g = _types.SimpleNamespace(out=_fix_out83, write_baseline=False,
                                    baseline_path=_fix_base83, config=None)
    _rc83 = cli.cmd_fixture(_ns83g)
    _rep83 = json.load(open(os.path.join(_fix_out83, "g1_report.json")))
    check("v83 malformed baseline entry yields INVALID, not a traceback",
          _rc83 == 1 and _rep83["verdict"] == "INVALID")


# --- v84 (r81): numeric hardening + findings command + containment ----
check("v84 symmetric_rel_diff treats NaN as an unbounded difference",
      gc.symmetric_rel_diff(float("nan"), 500.0) == float("inf")
      and gc.symmetric_rel_diff(500.0, float("inf")) == float("inf")
      and gc.symmetric_rel_diff("x", 1.0) == float("inf")
      and gc.symmetric_rel_diff(500.0, 500.0) == 0.0
      and gc.symmetric_rel_diff(None, 1.0) is None)
expect_error("v84 NaN gate_frac is bad_config", "bad_config",
             lambda: gc.analyze_gray(
                 np.zeros((8, 8)), 2.5,
                 {**gc.default_config(), "gate_frac": float("nan")},
                 (0, 0, 8, 8)))
expect_error("v84 zero d_expected is bad_config", "bad_config",
             lambda: gc.analyze_gray(
                 np.zeros((8, 8)), 2.5,
                 {**gc.default_config(), "d_expected_nm": 0},
                 (0, 0, 8, 8)))
check("v84 findings command records the second criterion (r81)",
      cli.cmd_findings(_ap.Namespace(
          results=_rdir58, paper="P1", condition="C1",
          criterion="grooves_continuous",
          note="grooves break at triple junctions")) == 0
      and cli.cmd_findings(_ap.Namespace(
          results=_rdir58, paper="P1", condition="C1",
          criterion="grooves_continuous", note="again")) == 1)
pkg_esc = _write_pkg("pkg_escape", [
    _blank_row(condition_id="C1", role="primary", panel_id="F1",
               image_path="../escape.png", image_sha256="0" * 64,
               roi_file="ok.roi.json", roi_sha256="0" * 64,
               calibration_file="ok.cal.json", calibration_sha256="0" * 64,
               reported_source="printed", reported_value="500",
               reported_verbatim="500", reported_precision="1"),
])
_rows, _man, probs_esc, _ri = cli.load_registration(pkg_esc,
                                                    phase="preliminary")
check("v84 registration path escaping the package is a problem",
      any("escapes the registration package" in p for p in probs_esc))

# --- v84 (r81): lineage chain binding with preserved packages ---------
# batch 2's registration tree preserves batch 1's package, so its
# tree holds TWO manifests; the chain (not global uniqueness) must
# identify batch 2's manifest for the batch-3 continuation
_repo64 = os.path.join(tmp, "repo64")
_bare64 = os.path.join(tmp, "bare64.git")
os.makedirs(_repo64)
_sp.run(["git", "init", "--bare", "-q", _bare64], check=True,
        capture_output=True)
def _g64(*a):
    _sp.run(["git", "-C", _repo64, *a], check=True, env=_env57,
            capture_output=True)
_g64("init", "-q")
_g64("remote", "add", "origin", _bare64)
def _head64():
    return _sp.run(["git", "-C", _repo64, "rev-parse", "HEAD"],
                   capture_output=True, text=True, env=_env57).stdout.strip()
_pkg64a = os.path.join(_repo64, "batch1", "pkg")
os.makedirs(_pkg64a)
_diag64a = os.path.join(_pkg64a, "diagnostics.json")
with open(_diag64a, "w", encoding="utf-8") as f:
    f.write("{}")
_g64("add", ".")
_g64("commit", "-qm", "preliminary-1")
_A64a = _head64()
_log64a = os.path.join(_repo64, "batch1", "attempts_B1.jsonl")
cli.append_attempt(_log64a, {"kind": "lineage", "previous_batch": "",
                             "previous_results_commit": ""})
cli.append_attempt(_log64a, {"kind": "diagnostic",
                             "preliminary_commit": _A64a,
                             "diagnostics_sha256": gc.file_sha256(_diag64a)})
with open(os.path.join(_pkg64a, "manifest.json"), "w",
          encoding="utf-8") as f:
    json.dump({"preliminary_commit": _A64a,
               "attempts_log_sha256": gc.file_sha256(_log64a)}, f)
_g64("add", ".")
_g64("commit", "-qm", "registration closing-1")
_B64a = _head64()
os.makedirs(os.path.join(_repo64, "results"))
with open(os.path.join(_repo64, "results", "results_manifest.json"),
          "w", encoding="utf-8") as f:
    json.dump({"registration_commit": _B64a}, f)
_g64("add", ".")
_g64("commit", "-qm", "results-1")
_R64a = _head64()
os.makedirs(os.path.join(_repo64, "verdicts"))
with open(os.path.join(_repo64, "verdicts", _R64a + ".json"),
          "w", encoding="utf-8") as f:
    json.dump({"registration_commit": _B64a, "results_commit": _R64a,
               "verdict": "PASS"}, f)
_g64("add", ".")
_g64("commit", "-qm", "verdict-1")
_V64a = _head64()
_pkg64b = os.path.join(_repo64, "batch2", "pkg2")
os.makedirs(_pkg64b)
_diag64b = os.path.join(_pkg64b, "diagnostics.json")
with open(_diag64b, "w", encoding="utf-8") as f:
    f.write("{}")
_g64("add", ".")
_g64("commit", "-qm", "preliminary-2")
_A64b = _head64()
_log64b = os.path.join(_repo64, "attempts_B2.jsonl")
with open(_log64a, "rb") as f:
    _b64 = f.read()
with open(_log64b, "wb") as f:
    f.write(_b64)
cli.append_attempt(_log64b, {"kind": "lineage", "previous_batch": _V64a,
                             "previous_results_commit": _R64a})
cli.append_attempt(_log64b, {"kind": "diagnostic",
                             "preliminary_commit": _A64b,
                             "diagnostics_sha256": gc.file_sha256(_diag64b)})
with open(os.path.join(_pkg64b, "manifest.json"), "w",
          encoding="utf-8") as f:
    json.dump({"preliminary_commit": _A64b,
               "attempts_log_sha256": gc.file_sha256(_log64b)}, f)
_g64("add", ".")
_g64("commit", "-qm", "registration closing-2")
_B64b = _head64()
with open(os.path.join(_repo64, "results", "results_manifest.json"),
          "w", encoding="utf-8") as f:
    json.dump({"registration_commit": _B64b}, f)
_g64("add", ".")
_g64("commit", "-qm", "results-2")
_R64b = _head64()
with open(os.path.join(_repo64, "verdicts", _R64b + ".json"),
          "w", encoding="utf-8") as f:
    json.dump({"registration_commit": _B64b, "results_commit": _R64b,
               "verdict": "PASS"}, f)
_g64("add", ".")
_g64("commit", "-qm", "verdict-2")
_V64b = _head64()
_pkg64c = os.path.join(_repo64, "batch3", "pkg3")
os.makedirs(_pkg64c)
_diag64c = os.path.join(_pkg64c, "diagnostics.json")
with open(_diag64c, "w", encoding="utf-8") as f:
    f.write("{}")
_g64("add", ".")
_g64("commit", "-qm", "preliminary-3")
_A64c = _head64()
_g64("push", "-q", "origin", "HEAD:refs/heads/main")
_log64c = os.path.join(_repo64, "attempts_B3.jsonl")
with open(_log64b, "rb") as f:
    _b64 = f.read()
with open(_log64c, "wb") as f:
    f.write(_b64)
cli.append_attempt(_log64c, {"kind": "lineage", "previous_batch": _V64b,
                             "previous_results_commit": _R64b})
cli.append_attempt(_log64c, {"kind": "diagnostic",
                             "preliminary_commit": _A64c,
                             "diagnostics_sha256": gc.file_sha256(_diag64c)})
_man64 = {"attempts_log_sha256": gc.file_sha256(_log64c),
          "preliminary_commit": _A64c}
check("v84 two preserved manifests still bind via the chain",
      cli.attempts_log_problem(_log64c, _man64, _pkg64c, _repo64) is None)


# --- v85 (r82): resolved containment + config integrality + findings --
_outside85 = os.path.join(tmp, "outside85")
os.makedirs(_outside85)
with open(os.path.join(_outside85, "img.png"), "wb") as f:
    f.write(b"x")
pkg_sym = _write_pkg("pkg_symlink", [
    _blank_row(condition_id="C1", role="primary", panel_id="F1",
               image_path="linked/img.png", image_sha256="0" * 64,
               roi_file="ok.roi.json", roi_sha256="0" * 64,
               calibration_file="ok.cal.json", calibration_sha256="0" * 64,
               reported_source="printed", reported_value="500",
               reported_verbatim="500", reported_precision="1"),
])
_link_ok85 = True
try:
    os.symlink(_outside85, os.path.join(pkg_sym, "linked"))
except OSError:
    # symlink creation needs Developer Mode or privilege on
    # Windows: the capability is reported distinctly, and the
    # containment case is skipped rather than aborting the suite
    _link_ok85 = False
    print("SKIP v85 symlink containment: symlink creation is "
          "unavailable on this platform")
_rows, _man, probs_sym, _ri = cli.load_registration(pkg_sym,
                                                    phase="preliminary")
if _link_ok85:
    check("v85 symlink path escaping the package is a problem",
          any("escapes the registration package" in p
              for p in probs_sym))
expect_error("v85 fractional peak_min_distance is bad_config",
             "bad_config",
             lambda: gc.analyze_gray(
                 np.zeros((8, 8)), 2.5,
                 {**gc.default_config(), "peak_min_distance": 3.5},
                 (0, 0, 8, 8)))
_fdoc85 = os.path.join(tmp, "findings85")
os.makedirs(_fdoc85)
with open(os.path.join(_fdoc85, "eligibility_findings.json"), "w",
          encoding="utf-8") as f:
    json.dump({"findings": [{"criterion": "full_coverage",
                             "note": "no keys"}]}, f)
with open(os.path.join(_fdoc85, "results_manifest.json"), "w",
          encoding="utf-8") as f:
    json.dump({"entries": [], "deviations": [],
               "findings_sha256": gc.file_sha256(
                   os.path.join(_fdoc85, "eligibility_findings.json"))}, f)
_probs85, _devs85 = cli.findings_problems(
    _fdoc85, json.load(open(os.path.join(_fdoc85, "results_manifest.json"))),
    [], {})
check("v85 malformed finding entry is a problem, not a crash",
      any("malformed" in p for p in _probs85))


# --- v86 (r83): calibration provenance formula + ledger preservation ---
check("v86 effective calibration hash is the writer formula",
      gc.effective_calibration_hash(2.5, 0.01, "bar_click")
      == gc.sha256_hex(gc.canonical_json_bytes(
          {"nm_per_px": 2.5, "u": 0.01, "method": "bar_click"}))
      and gc.effective_calibration_hash(2.5, 0.01, "bar_click")
      != gc.effective_calibration_hash(2.5, 0.02, "bar_click"))


# --- v87 (r84): _dig ordering + malformed g1_report reference ---
import ast as _ast87
_src87 = _ast87.parse(open(cli.__file__, encoding="utf-8").read())
_fin87 = next(n for n in _ast87.walk(_src87)
              if isinstance(n, _ast87.FunctionDef)
              and n.name == "cmd_finalize")
_def87 = [n.lineno for n in _ast87.walk(_fin87)
          if isinstance(n, _ast87.FunctionDef) and n.name == "_dig"]
_call87 = [n.lineno for n in _ast87.walk(_fin87)
           if isinstance(n, _ast87.Call)
           and isinstance(n.func, _ast87.Name) and n.func.id == "_dig"]
check("v87 _dig is defined before every use in cmd_finalize",
      bool(_def87) and all(_def87[0] < c for c in _call87))
_m87 = {"g1_report": ["not-a-dict"], "core_set_hash": "x"}
check("v87 malformed g1_report reference is a problem, not a crash",
      cli.verify_g1_report(_m87, tmp)
      == ["manifest's G1 report reference is malformed"])

# r84 Codex MAJOR 2 residuals: every bound container is validated
if _have_entry:
    check("v87 report with a list runtime record is refused, not crashed",
          _verify(_synth_report(runtime=["damaged"])) != [])
    _pi87 = _synth_report()
    _pi87["per_image"] = [{"name": [], "pass": True}]
    check("v87 per-image entry with a non-string name is refused",
          _verify(_pi87) != [])
    _load87 = cli._load_json
    cli._load_json = lambda pth: ({"platforms": ["damaged"]}
                                  if pth == cli.BASELINE_PATH
                                  else _load87(pth))
    try:
        _probs87 = _verify(_synth_report())
    finally:
        cli._load_json = _load87
    check("v87 baseline with a list platforms map is refused, not crashed",
          isinstance(_probs87, list) and len(_probs87) > 0)

# r84 Codex MINOR 5: seeded-marker placement is deterministic --
# repeated analysis of the same field is byte-identical
_r1 = gc.analyze_gray(_disk_field("pair"), 2.5, gc.default_config(),
                      (0, 0, 900, 900))
_r2 = gc.analyze_gray(_disk_field("pair"), 2.5, gc.default_config(),
                      (0, 0, 900, 900))
check("v87 seeded analysis is deterministic (label hash identical)",
      gc.labels_canonical_hash(_r1["labels"])
      == gc.labels_canonical_hash(_r2["labels"]))


# v88 (r85): per-image entries must be exactly the expected set
# (duplicates refused), suite records must carry a valid skip
# count, the fixture gate's platforms lookup is type-guarded, and
# finalize validates the results entries schema before use
if _have_entry:
    _dup = _synth_report()
    _dup["per_image"] = _dup["per_image"] + [dict(_dup["per_image"][0])]
    check("v88 G1 report with a duplicated per-image entry is refused",
          len(_verify(_dup)) > 0)
    _noskip = _synth_report()
    del _noskip["suites"]["units"]["skips"]
    check("v88 G1 report without a suite skip count is refused",
          len(_verify(_noskip)) > 0)
_cli_src = open(cli.__file__, encoding="utf-8").read()
check("v88 fixture gate platforms lookup is type-guarded",
      "if isinstance(platforms, dict) else None" in _cli_src)
_seg_src = _cli_src[_cli_src.index(
    "    # results manifest completeness + binding"):]
_seg_src = _seg_src[:_seg_src.index("    live_rows =")]
_seg = "\n".join(ln[4:] if ln.startswith("    ") else ln
                 for ln in _seg_src.splitlines())
_ns = {"os": os, "results_dir": tmp,
       "results": {"entries": [{"row_id": "r1",
                                "run_kind": "primary",
                                "dir": "d1", "summary_sha256": "s",
                                "labels_sha256": "l",
                                "config_hash": "c",
                                "calibration_source": "cal"},
                               "junk", {"row_id": "r2"}]},
       "refusals": [], "rows": [],
       "row_id_of": lambda r: "x",
       "RUN_KINDS": cli.RUN_KINDS}
exec(_seg, _ns)
check("v88 finalize entries validation refuses malformed entries "
      "without crashing",
      len(_ns["refusals"]) >= 2 and len(_ns["entries"]) == 1)
_seg2_src = _cli_src[_cli_src.index("    dev_by_row = {}"):]
_seg2_src = _seg2_src[:_seg2_src.index("    expected_cfg =")]
_seg2 = "\n".join(ln[4:] if ln.startswith("    ") else ln
                  for ln in _seg2_src.splitlines())
_ns2 = {"results": {"deviations": ["junk", {"row_id": "rX"},
                                   {"row_id": "rX",
                                    "code": "no_coverage",
                                    "detail": "panel has voids"}]},
        "refusals": [], "live_ids": {"rX"}, "entries": []}
exec(_seg2, _ns2)
check("v89 finalize deviations validation refuses malformed "
      "deviations without crashing",
      len(_ns2["refusals"]) >= 2 and "rX" in _ns2["dev_by_row"])
_ns3 = {"results": {"deviations": [
            {"row_id": ["P/C/a"], "code": "x", "detail": "y"},
            {"row_id": "rY", "code": "x"},
            {"row_id": "rZ", "code": ["x"], "detail": "y"}]},
        "refusals": [], "live_ids": {"rY", "rZ"}, "entries": []}
exec(_seg2, _ns3)
check("v90 deviation entries require string row_id, code, detail",
      len(_ns3["refusals"]) >= 3 and not _ns3["dev_by_row"])
from scipy import ndimage as _ndi2
_tie = np.zeros((3, 5))
_tie[0, 4] = 7.0
_tie[2, 1] = 7.0
check("v88 DT tie oracle: first maximum in row-major order",
      tuple(_ndi2.maximum_position(_tie)) == (0, 4))
_comp = np.ones((3, 5), dtype=int)
check("v89 DT tie oracle (production labeled form): first maximum "
      "in row-major order",
      tuple(_ndi2.maximum_position(_tie, labels=_comp, index=1))
      == (0, 4))

check("v91 safe_dir percent-encodes a trailing period",
      cli._safe_dir("P/C/a.").endswith("a%2E")
      and cli._safe_dir("P/C/a") == "P%2FC%2Fa")

def _trow(v, verb, stat="mean_ecd"):
    return {"reported_value": v, "reported_verbatim": verb,
            "reported_unit": "nm", "statistic": stat}
check("v92 trend pair: non-tied pair is evaluable",
      cli._trend_pair_evaluable([_trow(537.7, "537.7"),
                                  _trow(841.5, "841.5")]))
check("v92 trend pair: tied pair is not evaluable",
      not cli._trend_pair_evaluable([_trow(500, "500"),
                                     _trow(500, "500")]))
check("v92 trend pair: cross-statistic pair is not evaluable",
      not cli._trend_pair_evaluable(
          [_trow(300, "300"), _trow(900, "900", "intercept")]))
check("v92 trend pair: unparseable verbatim cannot crash",
      not cli._trend_pair_evaluable([_trow(300, ""),
                                     _trow(900, "900")]))

_src90 = open(cli.__file__, encoding="utf-8").read()
check("v93 finalize validates summary leaf fields and containers",
      "summary fields" in _src90 and "are malformed" in _src90)
check("v93 findings document shape is guarded",
      "eligibility findings document is" in _src90)
check("v93 entries are read raw, never coerced",
      'entries = results.get("entries")\n' in _src90)
_view93 = open(os.path.join(os.path.dirname(cli.__file__),
                            "grain_view.py"), encoding="utf-8").read()
check("v93 terminated run keeps its status in audit recompute",
      "if not grain_rows:" in _view93
      and '"no_grains_detected"' in _view93)

# v94 (r91): behavioral malformed-input checks -- the reviewer's
# exact payload must be refused by the shape predicate, and
# cmd_findings must refuse malformed documents without raising
_bad94 = {"ecd": {"border_excluded": {}, "border_included": {}},
          "lbar": {}, "grains": [{}]}
check("v94 reviewer malformed summary payload is refused",
      len(cli._summary_shape_problems(_bad94)) > 0)
_good94 = {"n_all": 45, "groove_area_fraction": 0.31,
           "ecd": {pp: {"status": "ok", "N": 40, "mean": 500.0,
                        "median": 490.0, "sd": 60.0}
                   for pp in ("border_excluded", "border_included")},
           "lbar": {"status": "ok", "line_count": 16,
                    "segment_total": 900, "lbar_nm": 480.0,
                    "line_length_total": 7200.0},
           "grains": [{"grain_label": 1, "ecd_nm": 500.0,
                       "area_nm2": 196349.0,
                       "touches_border": False, "used": True}]}
check("v94 well-formed summary passes the shape predicate",
      cli._summary_shape_problems(_good94) == [])
_fdir94 = os.path.join(tmp, "findings94")
os.makedirs(_fdir94)
with open(os.path.join(_fdir94, "results_manifest.json"), "w") as f:
    json.dump([], f)
class _A94:
    results = _fdir94
    paper, condition, criterion, note = "P", "C", "grooves_continuous", "n"
check("v94 cmd_findings refuses a non-object results manifest",
      cli.cmd_findings(_A94()) == 1)
with open(os.path.join(_fdir94, "results_manifest.json"), "w") as f:
    json.dump({"entries": [{"row_id": "P/C/primary",
                            "labels_sha256": "abc",
                            "run_kind": "primary"}]}, f)
with open(os.path.join(_fdir94, "eligibility_findings.json"), "w") as f:
    json.dump([], f)
check("v94 cmd_findings refuses a non-object findings document",
      cli.cmd_findings(_A94()) == 1)
_cli94 = open(cli.__file__, encoding="utf-8").read()
check("v94 batch passes repo and preliminary commit to the "
      "expansion check",
      "prelim_commit=manifest.get(\"preliminary_commit\"))" in _cli94)
check("v94 deviated rows may not keep a groove mask artifact",
      '"grains.csv", "groove_mask.tif"' in _cli94)

_nonall = dict(_good94)
del _nonall["n_all"]
check("v95 summary without n_all is refused by the predicate",
      len(cli._summary_shape_problems(_nonall)) > 0)
_nogaf = dict(_good94)
_nogaf["groove_area_fraction"] = "wide"
check("v95 summary with a textual groove fraction is refused",
      len(cli._summary_shape_problems(_nogaf)) > 0)
with open(os.path.join(_fdir94, "eligibility_findings.json"), "w") as f:
    json.dump({"findings": [["not-an-object"]]}, f)
check("v95 cmd_findings refuses malformed finding entries",
      cli.cmd_findings(_A94()) == 1)

# v96 (r93): presence is required independently of nullability,
# findings entries carry the complete schema, the findings judge
# never strips a non-string
_miss96 = json.loads(json.dumps(_good94))
del _miss96["ecd"]["border_excluded"]["mean"]
check("v96 summary with a deleted ECD mean is refused",
      len(cli._summary_shape_problems(_miss96)) > 0)
_miss96b = json.loads(json.dumps(_good94))
del _miss96b["grains"][0]["ecd_nm"]
check("v96 summary with a deleted grain ECD is refused",
      len(cli._summary_shape_problems(_miss96b)) > 0)
_fpath96 = os.path.join(_fdir94, "eligibility_findings.json")
with open(_fpath96, "w") as f:
    json.dump({"findings": [{"paper_id": "P", "condition_id": "C",
                             "criterion": "grooves_continuous",
                             "note": 7, "detail": "abc"}]}, f)
_p96, _d96 = cli.findings_problems(
    _fdir94, {"findings_sha256": gc.file_sha256(_fpath96)}, [], {})
check("v96 findings judge refuses a numeric note without crashing",
      any("note" in x for x in _p96))
with open(os.path.join(_fdir94, "eligibility_findings.json"), "w") as f:
    json.dump({"findings": [{"paper_id": "P", "condition_id": "X",
                             "criterion": "grooves_continuous",
                             "detail": "abc"}]}, f)
check("v96 cmd_findings refuses an entry missing its note",
      cli.cmd_findings(_A94()) == 1)

# v97 (r93b): calibration methods are exclusive (spec 2.2)
_img_sha97 = "ab" * 32
_cal97 = {"image_sha256": _img_sha97, "image_width": 200,
          "image_height": 100, "nm_per_px": 2.5,
          "bar": {"px": 100.0, "value": 250, "unit": "nm",
                  "endpoints": [[0, 0], [100, 0]]}}
try:
    gc.compute_calibration(_cal97, _img_sha97, 200, 100)
    _both97 = False
except gc.GrainError as _e97:
    _both97 = "both" in str(_e97)
check("v97 sidecar carrying both methods is rejected "
      "for that reason", _both97)
try:
    gc.compute_dataset_calibration(
        {"scope": "dataset", "nm_per_px": 2.5,
         "declared_uncertainty_rel": 0.02,
         "bar": {"px": 100.0, "value": 250, "unit": "nm"}})
    _both97d = False
except gc.GrainError as _e97d:
    _both97d = "both" in str(_e97d)
check("v97 dataset calibration carrying both methods is rejected "
      "for that reason", _both97d)

# v98 (r94): the TimeStampResp unwrap is a pure DER walk -- a
# synthetic response wraps a marker payload as its second element
def _tlv98(payload):
    if len(payload) < 128:
        return bytes([0x30, len(payload)]) + payload
    return (bytes([0x30, 0x81, len(payload)])
            + payload)


_tok98 = _tlv98(b"TOKEN-CONTENT")
_resp98 = _tlv98(_tlv98(b"status") + _tok98)
_p98 = os.path.join(tmp, "resp98.tsr")
with open(_p98, "wb") as f:
    f.write(_resp98)
check("v98 TimeStampResp unwrap returns the token element",
      cli._extract_tstoken(_p98) == _tok98)
with open(_p98, "wb") as f:
    f.write(b"not a response")
check("v98 unwrap of garbage returns None",
      cli._extract_tstoken(_p98) is None)
check("v98 signer fingerprint of garbage is None",
      cli._token_signer_fingerprint(_p98, _p98) is None)

# v99 (r95): strip edge selection by expansion reach -- Codex's
# inset bbox ([300,280,390,292] in a 400x300 panel) expands to the
# bottom strip; a bbox beyond pad of every edge stays unchanged
check("v99 inset strip bbox expands to its edge",
      gc._expand_strip((300, 280, 390, 292), 400, 300)
      == (0, 272, 400, 300))
check("v99 floating bbox is not a strip",
      gc._expand_strip((100, 100, 150, 120), 400, 300)
      == (100, 100, 150, 120))
check("v99 touching bbox expansion unchanged",
      gc._expand_strip((300, 280, 390, 300), 400, 300)
      == (0, 272, 400, 300))

# v99 (r95): an unparseable baseline file is an INVALID gate in
# both modes, never a traceback and never a silent reset
if os.environ.get("GRAIN_FIXTURE_SUITE_NESTED"):
    print("SKIP v99 fixture-command corrupt-baseline section (nested invocation from cmd_fixture)")
else:
    _fix_out99 = os.path.join(tmp, "fixw99")
    _fix_base99 = os.path.join(tmp, "fixbase99.json")
    with open(_fix_base99, "w", encoding="utf-8") as f:
        f.write("{ this is not json")
    _ns99g = _types.SimpleNamespace(
        out=_fix_out99, write_baseline=False,
        baseline_path=_fix_base99, config=None)
    _rc99 = cli.cmd_fixture(_ns99g)
    _rep99 = json.load(open(os.path.join(_fix_out99, "g1_report.json")))
    check("v99 corrupt baseline gates INVALID, not a traceback",
          _rc99 != 0 and _rep99["verdict"] == "INVALID")
    _ns99w = _types.SimpleNamespace(
        out=_fix_out99, write_baseline=True,
        baseline_path=_fix_base99, config=None)
    _rc99w = cli.cmd_fixture(_ns99w)
    _rep99w = json.load(open(os.path.join(_fix_out99, "g1_report.json")))
    check("v99 corrupt baseline refuses the write too",
          _rc99w != 0 and _rep99w["verdict"] == "INVALID")

# v99 (r95): fresh-paper exposure helper against a fabricated repo
import subprocess as _sp99
_repo99 = os.path.join(tmp, "repo99")
_sp99.run(["git", "init", "-q", _repo99], check=True)
_sp99.run(["git", "-C", _repo99, "config", "user.email", "t@t"],
          check=True)
_sp99.run(["git", "-C", _repo99, "config", "user.name", "t"],
          check=True)


def _pkg99(name, core, papers):
    d = os.path.join(_repo99, name)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "manifest.json"), "w") as f:
        json.dump({"core_set_hash": core}, f)
    with open(os.path.join(d, "preliminary_registration.csv"),
              "w") as f:
        f.write("paper_id,condition_id\n")
        for pp in papers:
            f.write(f"{pp},C1\n")
    _sp99.run(["git", "-C", _repo99, "add", "-A"], check=True)
    _sp99.run(["git", "-C", _repo99, "commit", "-q", "-m", name],
              check=True)
    return _sp99.run(["git", "-C", _repo99, "rev-parse", "HEAD"],
                     capture_output=True, text=True).stdout.strip()


_c_old = _pkg99("pkg_old", "coreOLD", ["PAP_OLD"])
_c_same = _pkg99("pkg_same", "coreNEW", ["PAP_OLD"])
_entries99 = [{"kind": "diagnostic", "preliminary_commit": _c_old},
              {"kind": "diagnostic", "preliminary_commit": _c_same}]
_probs99 = cli._prior_exposure_problems(
    _repo99, _entries99, "currentprelim", {"PAP_OLD"}, "coreNEW")
check("v99 paper exposed under a different core is a problem",
      len(_probs99) == 1 and "PAP_OLD" in _probs99[0])
check("v99 same-core reuse and fresh papers are fine",
      cli._prior_exposure_problems(
          _repo99, _entries99, "currentprelim", {"PAP_NEW"},
          "coreNEW") == [])


# ---------------- v100: r96 fixes ----------------
_tmp = tempfile.mkdtemp(prefix="grain_v100_")

def _sp100(cwd=None, args=None):
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True,
                          check=True)
import builtins as _builtins100
import io as _io100

_orig_open100 = _builtins100.open

def _perm_open100(path, *a, **k):
    raise PermissionError("denied for test")

with open(os.path.join(_tmp, "x.json"), "w") as _fx100:
    _fx100.write("{}")
try:
    _builtins100.open = _perm_open100
    try:
        cli._load_json(os.path.join(_tmp, "x.json"))
        _lj100 = False
    except gc.GrainError as _e100:
        _lj100 = _e100.code == "bad_json"
    except Exception:
        _lj100 = False
finally:
    _builtins100.open = _orig_open100
check("v100 unreadable JSON file becomes a GrainError, never a "
      "raw OSError", _lj100)

# TSA manifest fingerprint = FIRST certificate of the bundle (r96)
_tsa_dir100 = os.path.join(_tmp, "tsa100"); os.makedirs(_tsa_dir100)
_c1_100 = "-----BEGIN CERTIFICATE-----\nQUJD\n-----END CERTIFICATE-----\n"
_c2_100 = "-----BEGIN CERTIFICATE-----\nREVG\n-----END CERTIFICATE-----\n"
with open(os.path.join(_tsa_dir100, "bundle.pem"), "w") as _f100:
    _f100.write(_c1_100 + _c2_100)
_man100 = {"tsa": {"fingerprint": cli._cert_fingerprint(
    os.path.join(_tsa_dir100, "bundle.pem")),
    "cert_file": "bundle.pem"}}
check("v100 manifest TSA pin accepts the first-certificate "
      "fingerprint of a bundle",
      cli.tsa_fingerprint_problem(_man100, _tsa_dir100) is None)
_man100b = {"tsa": {"fingerprint": gc.file_sha256(
    os.path.join(_tsa_dir100, "bundle.pem")), "cert_file": "bundle.pem"}}
check("v100 manifest TSA pin rejects the whole-file hash",
      cli.tsa_fingerprint_problem(_man100b, _tsa_dir100) is not None)

# verify_g1_report: unreadable baseline -> problems, never a raise
_pkg100 = os.path.join(_tmp, "pkg100"); os.makedirs(_pkg100)
_core100 = cli.core_set_hash(cli.core_file_set())
_rep100 = {"verdict": "PASS", "core_set_hash": _core100,
           "runtime": {"platform_tag": "nope-1.0"},
           "suites": {}, "per_image": {}}
_rp100 = os.path.join(_pkg100, "g1.json")
with open(_rp100, "w") as _f100:
    json.dump(_rep100, _f100)
_man100c = {"core_set_hash": _core100,
            "g1_report": {"path": "g1.json",
                          "sha256": gc.file_sha256(_rp100)}}

def _baseline_deny100(path, *a, **k):
    if os.path.abspath(str(path)) == os.path.abspath(cli.BASELINE_PATH):
        raise PermissionError("denied for test")
    return _orig_open100(path, *a, **k)

try:
    _builtins100.open = _baseline_deny100
    try:
        _probs100 = cli.verify_g1_report(_man100c, _pkg100)
        _vg100 = (isinstance(_probs100, list) and any(
            "unreadable" in _p for _p in _probs100))
    except Exception:
        _vg100 = False
finally:
    _builtins100.open = _orig_open100
check("v100 verify_g1_report returns an unreadable-baseline "
      "problem instead of raising", _vg100)

# fresh-paper: CSV committed BEFORE the preliminary commit (r96 CRIT)
_repo100 = os.path.join(_tmp, "repo100")
_sp100(cwd=_tmp, args=["git", "init", "-q", "repo100"])
_sp100(cwd=_repo100, args=["git", "config", "user.email", "t@example.com"])
_sp100(cwd=_repo100, args=["git", "config", "user.name", "T"])

def _commit100(msg):
    _sp100(cwd=_repo100, args=["git", "add", "-A"])
    _sp100(cwd=_repo100, args=["git", "commit", "-q", "-m", msg])
    return _sp100(cwd=_repo100,
                  args=["git", "rev-parse", "HEAD"]).stdout.strip()

_d100 = os.path.join(_repo100, "pkgL"); os.makedirs(_d100)
with open(os.path.join(_d100, "preliminary_registration.csv"), "w") as _f100:
    _f100.write("paper_id,condition_id\nPAP_LATE,C1\n")
_c_csv100 = _commit100("csv first")
with open(os.path.join(_d100, "manifest.json"), "w") as _f100:
    json.dump({"core_set_hash": "coreOLD100"}, _f100)
_c_man100 = _commit100("manifest binds the core")
_entries100 = [{"kind": "diagnostic", "preliminary_commit": _c_man100}]
_pro100 = cli._prior_exposure_problems(
    _repo100, _entries100, "curP100", {"PAP_LATE"}, "coreNEW100")
check("v100 paper from a CSV committed before its preliminary is "
      "still exposed", len(_pro100) == 1 and "PAP_LATE" in _pro100[0])
_entries100b = _entries100 + [
    {"kind": "diagnostic", "preliminary_commit": _c_csv100}]
_pro100b = cli._prior_exposure_problems(
    _repo100, _entries100b, "curP100", {"PAP_LATE"}, "coreNEW100")
check("v100 the same paper exposed by two preliminaries is "
      "reported once", len(_pro100b) == 1)

# DER long-form lengths beyond two octets (Kiro r96)
def _tlv100(content):
    n = len(content)
    if n < 128:
        return bytes([0x30, n]) + content
    lb = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x30, 0x80 | len(lb)]) + lb + content

_inner100 = _tlv100((70000).to_bytes(3, "big") + b"\x05" * 69997)
_status100 = _tlv100(b"\x02\x01\x00")
_resp100 = _tlv100(_status100 + _inner100)
_resp_p100 = os.path.join(_tmp, "big_resp100.tsr")
with open(_resp_p100, "wb") as _f100:
    _f100.write(_resp100)
_tok100 = cli._extract_tstoken(_resp_p100)
check("v100 a token larger than 65535 bytes still unwraps",
      _tok100 is not None and len(_tok100) == len(_inner100))

# cp949 stdout: the CLI error path stays encodable JSON (r96 MAJOR)
_buf100 = _io100.BytesIO()
_wrap100 = _io100.TextIOWrapper(_buf100, encoding="cp949")
_old_stdout100 = sys.stdout
_old_fix100 = cli.cmd_fixture

def _boom100(args):
    raise gc.GrainError("bad_calibration",
                        "bar unit must be nm or \u00b5m")

try:
    cli.cmd_fixture = _boom100
    sys.stdout = _wrap100
    try:
        _rc100 = cli.main(["fixture", "--out", _tmp])
        _cp_ok100 = (_rc100 == 1)
    except Exception:
        _cp_ok100 = False
    try:
        sys.stdout.flush()
    except Exception:
        _cp_ok100 = False
finally:
    sys.stdout = _old_stdout100
    cli.cmd_fixture = _old_fix100
    try:
        _wrap100.detach()
    except Exception:
        pass
_out100 = _buf100.getvalue().decode("cp949")
check("v100 CLI error JSON survives a cp949 stdout",
      _cp_ok100 and "bad_calibration" in _out100
      and "\\u00b5" in _out100)



# ---------------- v101: r97 fixes ----------------
_tmp = tempfile.mkdtemp(prefix="grain_v101_")

def _sp101(cwd=None, args=None):
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True,
                          check=True)

# attempts log: scalar/list entries are a controlled problem (Kiro r97)
_log101 = os.path.join(_tmp, "attempts.jsonl")
with open(_log101, "w") as _f101:
    _f101.write(json.dumps({"kind": "lineage", "previous_batch": "",
                            "previous_results_commit": ""}) + "\n")
    _f101.write("42\n")
_man101 = {"attempts_log_sha256": gc.file_sha256(_log101)}
try:
    _p101 = cli.attempts_log_problem(_log101, _man101, _tmp, _tmp)
    _att_ok101 = isinstance(_p101, str) and "unreadable" in _p101
except Exception:
    _att_ok101 = False
check("v101 a scalar attempts entry is a problem, not a crash", _att_ok101)
try:
    cli.read_attempts(_log101)
    _ra101 = False
except gc.GrainError:
    _ra101 = True
except Exception:
    _ra101 = False
check("v101 read_attempts rejects non-object entries", _ra101)

# verify_lock: containment + declared hash (Codex r97 MAJOR)
_pkg101 = os.path.join(_tmp, "pkg101"); os.makedirs(_pkg101)
_doc101 = cli.installed_file_manifest()
_envp101 = os.path.join(_pkg101, "env_manifest.json")
with open(_envp101, "w") as _f101:
    json.dump(_doc101, _f101)
_ps101 = cli.package_set(_doc101)
_sha101 = gc.file_sha256(_envp101)
_good101 = {"lock": {"installed_manifest": {
    "file": "env_manifest.json", "sha256": _sha101},
    "package_set": _ps101}}
check("v101 verify_lock accepts a committed, hash-declared manifest",
      cli.verify_lock(_good101, _pkg101) == [])
_abs101 = {"lock": {"installed_manifest": {
    "file": _envp101, "sha256": _sha101}, "package_set": _ps101}}
check("v101 verify_lock refuses an absolute manifest path",
      len(cli.verify_lock(_abs101, _pkg101)) == 1)
_esc101 = {"lock": {"installed_manifest": {
    "file": "../env_manifest.json", "sha256": _sha101},
    "package_set": _ps101}}
check("v101 verify_lock refuses a package-escaping manifest path",
      len(cli.verify_lock(_esc101, _pkg101)) == 1)
_nohash101 = {"lock": {"installed_manifest": "env_manifest.json",
                       "package_set": _ps101}}
check("v101 verify_lock refuses a manifest with no declared hash",
      len(cli.verify_lock(_nohash101, _pkg101)) == 1)
_badhash101 = {"lock": {"installed_manifest": {
    "file": "env_manifest.json", "sha256": "0" * 64},
    "package_set": _ps101}}
check("v101 verify_lock refuses a manifest hash mismatch",
      len(cli.verify_lock(_badhash101, _pkg101)) == 1)

# verify_g1_report: unreadable REPORT file -> problems (Codex r97 MINOR)
import builtins as _builtins101
_orig_open101 = _builtins101.open

def _deny_report101(path, *a, **k):
    if os.path.basename(str(path)) == "g1.json":
        raise PermissionError("denied for test")
    return _orig_open101(path, *a, **k)

_pkg101b = os.path.join(_tmp, "pkg101b"); os.makedirs(_pkg101b)
_rep101 = {"verdict": "PASS"}
_rp101 = os.path.join(_pkg101b, "g1.json")
with open(_rp101, "w") as _f101:
    json.dump(_rep101, _f101)
_man101b = {"g1_report": {"path": "g1.json",
                          "sha256": gc.file_sha256(_rp101)}}
try:
    _builtins101.open = _deny_report101
    try:
        _probs101 = cli.verify_g1_report(_man101b, _pkg101b)
        _vg101 = (isinstance(_probs101, list) and len(_probs101) == 1
                  and "unreadable" in _probs101[0])
    except Exception:
        _vg101 = False
finally:
    _builtins101.open = _orig_open101
check("v101 verify_g1_report returns an unreadable-report problem",
      _vg101)

# fresh-paper identity: DOI survives relabeling; env change counts (r97)
_repo101 = os.path.join(_tmp, "repo101")
_sp101(cwd=_tmp, args=["git", "init", "-q", "repo101"])
_sp101(cwd=_repo101, args=["git", "config", "user.email", "t@example.com"])
_sp101(cwd=_repo101, args=["git", "config", "user.name", "T"])

def _commit101(msg):
    _sp101(cwd=_repo101, args=["git", "add", "-A"])
    _sp101(cwd=_repo101, args=["git", "commit", "-q", "-m", msg])
    return _sp101(cwd=_repo101,
                  args=["git", "rev-parse", "HEAD"]).stdout.strip()

_dA101 = os.path.join(_repo101, "pkgA"); os.makedirs(_dA101)
with open(os.path.join(_dA101, "preliminary_registration.csv"), "w") as _f101:
    _f101.write("paper_id,condition_id,doi\nHGB,C1,10.1000/XYZ123\n")
with open(os.path.join(_dA101, "manifest.json"), "w") as _f101:
    json.dump({"core_set_hash": "coreOLD101"}, _f101)
_cA101 = _commit101("pkgA")
_entA101 = [{"kind": "diagnostic", "preliminary_commit": _cA101}]
_pro101 = cli._prior_exposure_problems(
    _repo101, _entA101, "curP101", {"10.1000/xyz123"}, "coreNEW101")
check("v101 a relabeled paper is still exposed via its DOI",
      len(_pro101) == 1 and "HGB" in _pro101[0])
_pro101b = cli._prior_exposure_problems(
    _repo101, _entA101, "curP101", {"HGB"}, "coreNEW101")
check("v103 a label-only current record still matches a "
      "DOI-identified historical paper (union identity, r99)",
      len(_pro101b) == 1)
_dB101 = os.path.join(_repo101, "pkgB"); os.makedirs(_dB101)
with open(os.path.join(_dB101, "preliminary_registration.csv"), "w") as _f101:
    _f101.write("paper_id,condition_id,doi\nENV,C1,10.1000/ENV9\n")
with open(os.path.join(_dB101, "g1.json"), "w") as _f101:
    json.dump({"env_lock_sha256": "envOLD101"}, _f101)
with open(os.path.join(_dB101, "manifest.json"), "w") as _f101:
    json.dump({"core_set_hash": "coreSAME101",
               "g1_report": {"path": "g1.json", "sha256": "x"}}, _f101)
_cB101 = _commit101("pkgB")
_entB101 = [{"kind": "diagnostic", "preliminary_commit": _cB101}]
_pro101c = cli._prior_exposure_problems(
    _repo101, _entB101, "curP101", {"10.1000/env9"}, "coreSAME101",
    {"envNEW101"})
check("v101 an environment-lock change alone exposes the paper",
      len(_pro101c) == 1 and "environment lock" in _pro101c[0])
_pro101d = cli._prior_exposure_problems(
    _repo101, _entB101, "curP101", {"10.1000/env9"}, "coreSAME101",
    {"envOLD101"})
check("v101 the same core and env lock expose nothing",
      _pro101d == [])

# grain_view summary load is fail-closed (source-level; the GUI
# behaviour itself is exercised by the Mac E2E). v133: the dialog
# string moved to the i18n catalog in the section-1 migration, so
# the check follows it there -- the view must route the unreadable
# summary through the trt() source string and the ko catalog must
# carry its translation.
_gv_src101 = open(os.path.join(os.path.dirname(cli.__file__),
                               "grain_view.py"), encoding="utf-8").read()
_gv_ko101 = open(os.path.join(os.path.dirname(cli.__file__),
                              "translations", "app_ko.ts"),
                 encoding="utf-8").read()
check("v101 grain_view refuses an unreadable summary with a dialog",
      'self.trt("summary.json cannot be read.")' in _gv_src101
      and "summary.json을 읽을 수 없습니다" in _gv_ko101)



# ---------------- v102: r98 fixes ----------------
_tmp = tempfile.mkdtemp(prefix="grain_v102_")

# canonical DOI spellings compare equal (Kiro r98)
check("v102 canonical_doi strips doi: and resolver prefixes",
      cli.canonical_doi("doi:10.1000/ABC") == "10.1000/abc"
      and cli.canonical_doi("https://doi.org/10.1000/ABC") == "10.1000/abc"
      and cli.canonical_doi(" http://dx.doi.org/10.1000/ABC ") == "10.1000/abc"
      and cli.canonical_doi("10.1000/abc") == "10.1000/abc")

# one DOI under two labels is a registration problem (Codex r98 C1)
_pkg102a = _write_pkg("pkg102_dup_doi", [
    _blank_row(paper_id="ALIAS_A", condition_id="C1", doi="10.1000/same"),
    _blank_row(paper_id="ALIAS_B", condition_id="C1",
               doi="https://doi.org/10.1000/SAME")])
_r102, _m102, _p102a, _ri102 = cli.load_registration(
    _pkg102a, phase="preliminary")
check("v102 one DOI under two paper labels is refused",
      any("multiple paper_ids" in x for x in _p102a))

# a primary paper carries its DOI on every row (Codex r98 C1)
_pkg102b = _write_pkg("pkg102_blank_doi", [
    _blank_row(paper_id="PP", condition_id="C1", role="primary",
               doi="10.1000/p1"),
    _blank_row(paper_id="PP", condition_id="C2", role="primary",
               doi="")])
_r102, _m102, _p102b, _ri102 = cli.load_registration(
    _pkg102b, phase="preliminary")
check("v102 a primary row without the paper's DOI is refused",
      any("row without its DOI" in x for x in _p102b))

# invalid UTF-8 attempts log -> problem, not a decode crash (r98 MINOR)
_log102 = os.path.join(_tmp, "attempts_bad8.jsonl")
with open(_log102, "wb") as _f102:
    _f102.write(b"\xff\xfe not utf-8\n")
_man102 = {"attempts_log_sha256": gc.file_sha256(_log102)}
try:
    _p102c = cli.attempts_log_problem(_log102, _man102, _tmp, _tmp)
    _att102 = isinstance(_p102c, str) and "unreadable" in _p102c
except Exception:
    _att102 = False
check("v102 an undecodable attempts log is a problem, not a crash",
      _att102)

# verify_lock container type checks (Kiro r98 HIGH)
check("v102 verify_lock refuses a non-object lock",
      cli.verify_lock({"lock": []}, _tmp) ==
      ["manifest lock is not a JSON object"])
_pkg102c = os.path.join(_tmp, "pkg102c"); os.makedirs(_pkg102c)
_listp102 = os.path.join(_pkg102c, "env.json")
with open(_listp102, "w") as _f102:
    _f102.write("[]")
_man102c = {"lock": {"installed_manifest": {
    "file": "env.json", "sha256": gc.file_sha256(_listp102)},
    "package_set": {}}}
check("v102 verify_lock refuses a non-object installed manifest",
      cli.verify_lock(_man102c, _pkg102c) ==
      ["installed-file manifest is not a JSON object"])

# exposure: declared-but-unresolvable env identity (Codex r98 C2)
def _sp102(cwd=None, args=None):
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True,
                          check=True)

_repo102 = os.path.join(_tmp, "repo102")
_sp102(cwd=_tmp, args=["git", "init", "-q", "repo102"])
_sp102(cwd=_repo102, args=["git", "config", "user.email", "t@example.com"])
_sp102(cwd=_repo102, args=["git", "config", "user.name", "T"])

def _commit102(msg):
    _sp102(cwd=_repo102, args=["git", "add", "-A"])
    _sp102(cwd=_repo102, args=["git", "commit", "-q", "-m", msg])
    return _sp102(cwd=_repo102,
                  args=["git", "rev-parse", "HEAD"]).stdout.strip()

_dC102 = os.path.join(_repo102, "pkgC"); os.makedirs(_dC102)
with open(os.path.join(_dC102, "preliminary_registration.csv"), "w") as _f102:
    _f102.write("paper_id,condition_id,doi\nABS,C1,10.1000/ABS1\n")
with open(os.path.join(_dC102, "manifest.json"), "w") as _f102:
    json.dump({"core_set_hash": "coreSAME102",
               "g1_report": {"path": "/abs/nowhere/g1.json",
                             "sha256": "x"}}, _f102)
_cC102 = _commit102("pkgC")
_pro102a = cli._prior_exposure_problems(
    _repo102, [{"kind": "diagnostic", "preliminary_commit": _cC102}],
    "curP102", {"10.1000/abs1"}, "coreSAME102", {"envX102"})
check("v102 an unresolvable historical env identity exposes the paper",
      len(_pro102a) == 1)
_dD102 = os.path.join(_repo102, "pkgD"); os.makedirs(_dD102)
with open(os.path.join(_dD102, "preliminary_registration.csv"), "w") as _f102:
    _f102.write("paper_id,condition_id,doi\nLEG,C1,10.1000/LEG1\n")
with open(os.path.join(_dD102, "manifest.json"), "w") as _f102:
    json.dump({"core_set_hash": "coreSAME102"}, _f102)
_cD102 = _commit102("pkgD")
_pro102b = cli._prior_exposure_problems(
    _repo102, [{"kind": "diagnostic", "preliminary_commit": _cD102}],
    "curP102", {"10.1000/leg1"}, "coreSAME102", {"envX102"})
check("v102 a legacy same-core package without a report reference "
      "exposes nothing", _pro102b == [])

# grain_view guards (source-level; behaviour is in the Mac GUI E2E)
_gv_src102 = open(os.path.join(os.path.dirname(cli.__file__),
                               "grain_view.py"), encoding="utf-8").read()
check("v102 expected_run_id validates component types",
      "isinstance(x, str) for x in parts" in _gv_src102)
check("v102 the table selection paints the selected label",
      "_highlight_label" in _gv_src102
      and "(255, 255, 0)" in _gv_src102)



# ---------------- v103: r99 fixes ----------------
_tmp = tempfile.mkdtemp(prefix="grain_v103_")

def _sp103(cwd=None, args=None):
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True,
                          check=True)

_repo103 = os.path.join(_tmp, "repo103")
_sp103(cwd=_tmp, args=["git", "init", "-q", "repo103"])
_sp103(cwd=_repo103, args=["git", "config", "user.email", "t@example.com"])
_sp103(cwd=_repo103, args=["git", "config", "user.name", "T"])

def _commit103(msg):
    _sp103(cwd=_repo103, args=["git", "add", "-A"])
    _sp103(cwd=_repo103, args=["git", "commit", "-q", "-m", msg])
    return _sp103(cwd=_repo103,
                  args=["git", "rev-parse", "HEAD"]).stdout.strip()

# legacy paper without a DOI, current record with one (Codex r99 C1)
_dE103 = os.path.join(_repo103, "pkgE"); os.makedirs(_dE103)
with open(os.path.join(_dE103, "preliminary_registration.csv"), "w") as _f103:
    _f103.write("paper_id,condition_id\nHGB,C1\n")
with open(os.path.join(_dE103, "manifest.json"), "w") as _f103:
    json.dump({"core_set_hash": "coreOLD103"}, _f103)
_cE103 = _commit103("pkgE")
_pro103a = cli._prior_exposure_problems(
    _repo103, [{"kind": "diagnostic", "preliminary_commit": _cE103}],
    "curP103", {"HGB", "10.1002/smsc.202300069"}, "coreNEW103")
check("v103 adding a DOI later does not launder an exposed paper",
      len(_pro103a) == 1 and "HGB" in _pro103a[0])

# partially unresolved environment map counts as unresolved (r99 M2)
_dF103 = os.path.join(_repo103, "pkgF"); os.makedirs(_dF103)
with open(os.path.join(_dF103, "preliminary_registration.csv"), "w") as _f103:
    _f103.write("paper_id,condition_id,doi\nPM,C1,10.1000/PM7\n")
with open(os.path.join(_dF103, "g1a.json"), "w") as _f103:
    json.dump({"env_lock_sha256": "envF103"}, _f103)
with open(os.path.join(_dF103, "manifest.json"), "w") as _f103:
    json.dump({"core_set_hash": "coreSAME103",
               "g1_report": {"reports": {
                   "macosx-26.0-arm64": {"path": "g1a.json",
                                         "sha256": "x"},
                   "linux-x86_64": {"path": "g1b.json",
                                    "sha256": "x"}}}}, _f103)
_cF103 = _commit103("pkgF")
_pro103b = cli._prior_exposure_problems(
    _repo103, [{"kind": "diagnostic", "preliminary_commit": _cF103}],
    "curP103", {"10.1000/pm7"}, "coreSAME103", {"envF103"})
check("v103 a partially unresolved env map exposes the paper",
      len(_pro103b) == 1)

# attempts entry field types (r99 MINOR)
_log103 = os.path.join(_tmp, "attempts_types.jsonl")
with open(_log103, "w") as _f103:
    _f103.write(json.dumps({"kind": "lineage", "previous_batch": "",
                            "previous_results_commit": ""}) + "\n")
    _f103.write(json.dumps({"kind": "abandon",
                            "preliminary_commit": []}) + "\n")
_man103 = {"attempts_log_sha256": gc.file_sha256(_log103)}
try:
    _p103 = cli.attempts_log_problem(_log103, _man103, _tmp, _tmp)
    _att103 = isinstance(_p103, str) and "non-string" in _p103
except Exception:
    _att103 = False
check("v103 a non-string attempts field is a problem, not a crash",
      _att103)

# verify_lock record hygiene (r99 MINOR / Kiro)
_pkg103 = os.path.join(_tmp, "pkg103"); os.makedirs(_pkg103)
_badp103 = os.path.join(_pkg103, "env.json")
with open(_badp103, "w") as _f103:
    json.dump({"demo": []}, _f103)
_man103b = {"lock": {"installed_manifest": {
    "file": "env.json", "sha256": gc.file_sha256(_badp103)},
    "package_set": {}}}
try:
    _vl103 = cli.verify_lock(_man103b, _pkg103)
    _vlok103 = (len(_vl103) == 1 and "malformed" in _vl103[0])
except Exception:
    _vlok103 = False
check("v103 verify_lock refuses a malformed manifest record", _vlok103)

# grain_view guards (source-level; behaviour is in the Mac GUI E2E)
_gv_src103 = open(os.path.join(os.path.dirname(cli.__file__),
                               "grain_view.py"), encoding="utf-8").read()
check("v103 an empty recomputed run_id never authenticates",
      "not expected_run_id(summary)" in _gv_src103)
check("v103 load_run resets the selection highlight",
      _gv_src103.count("_highlight_label = None") >= 2)



# ---------------- v104: r100 (Kiro) fixes ----------------
_tmp = tempfile.mkdtemp(prefix="grain_v104_")
# a malformed declared reports entry makes the env identity
# unresolved (None), never a silently empty lock set
_locks104 = cli._manifest_env_locks(
    {"g1_report": {"reports": {"macosx-26.0-arm64": "not-an-object"}}},
    lambda rel: b"{}")
check("v104 a malformed reports entry is unresolved, not absent",
      _locks104 is None)
_locks104b = cli._manifest_env_locks(
    {"g1_report": {"reports": {"macosx-26.0-arm64":
                                {"sha256": "x"}}}},
    lambda rel: b"{}")
check("v104 a reports entry without a string path is unresolved",
      _locks104b is None)
_locks104c = cli._manifest_env_locks({"core_set_hash": "x"},
                                     lambda rel: b"{}")
check("v104 no declared reference still compares on core alone",
      _locks104c == set())

# a diagnostic entry that does not name its preliminary is a
# hygiene problem, not an invisible attempt
_log104 = os.path.join(_tmp, "attempts_noname.jsonl")
with open(_log104, "w") as _f104:
    _f104.write(json.dumps({"kind": "lineage", "previous_batch": "",
                            "previous_results_commit": ""}) + "\n")
    _f104.write(json.dumps({"kind": "diagnostic",
                            "diagnostics_sha256": "x"}) + "\n")
_man104 = {"attempts_log_sha256": gc.file_sha256(_log104),
           "preliminary_commit": "curP104"}
try:
    _p104 = cli.attempts_log_problem(_log104, _man104, _tmp, _tmp)
    _att104 = isinstance(_p104, str) and "does not name" in _p104
except Exception:
    _att104 = False
check("v104 an unnamed diagnostic entry is a problem, not invisible",
      _att104)

# grain_view grains.csv read is fail-closed for OS and csv errors
_gv_src104 = open(os.path.join(os.path.dirname(cli.__file__),
                               "grain_view.py"), encoding="utf-8").read()
check("v104 grains.csv read refuses on OSError and csv.Error",
      "csv.Error" in _gv_src104)



# ---------------- v105: r101 (Kiro) fixes ----------------
# a truthy non-object parent_files refuses the package with a
# problem instead of raising AttributeError mid-validation
_pk105 = _reg_pkg("pf105_pkg",
                  {"parent_sha256": gc.file_sha256(img_path),
                   "panel_bbox": "[0, 0, 10, 10]"},
                  manifest_over={"parent_files": ["not-a-mapping"]})
_r105, _m105, _pr105, _ri105 = cli.load_registration(_pk105,
                                                    phase="closing")
check("v105 a non-object parent_files is a registration problem",
      any("parent_files is not an object" in p for p in _pr105))



# ---------------- v106: r102 (Kiro) fixes ----------------
# the parent_files guard is frame-level: even a row whose inputs
# deviated (early exit before the parent block) cannot hide a
# malformed declaration
_pk106 = _reg_pkg("pf106_pkg",
                  {"parent_sha256": gc.file_sha256(img_path),
                   "panel_bbox": "[0, 0, 10, 10]",
                   "image_sha256": "0" * 64},
                  manifest_over={"parent_files": ["not-a-mapping"]})
_r106, _m106, _pr106, _ri106 = cli.load_registration(_pk106,
                                                     phase="closing")
check("v106 malformed parent_files surfaces despite a deviated row",
      any("parent_files is not an object" in p for p in _pr106))
# a present non-object reports binding is malformed, not absent
_prob106 = cli.verify_g1_report({"g1_report": {"reports": []}}, tmp)
check("v106 a list-valued reports binding is malformed",
      any("malformed" in p for p in _prob106))



# ---------------- v107: r102 Codex fixes ----------------
# a present but non-object g1_report declaration is unresolved
_locks107 = cli._manifest_env_locks({"g1_report": ["broken"]},
                                    lambda rel: b"{}")
check("v107 a malformed top-level g1_report is unresolved",
      _locks107 is None)
_locks107b = cli._manifest_env_locks({"g1_report": None},
                                     lambda rel: b"{}")
check("v107 a null g1_report is unresolved, not absent",
      _locks107b is None)
_locks107c = cli._manifest_env_locks({"core_set_hash": "x"},
                                     lambda rel: b"{}")
check("v107 an absent g1_report still compares on core alone",
      _locks107c == set())



# ---------------- v108: r103 (Kiro) fixes ----------------
# an undecodable registration CSV is a problem, not a traceback
_pk108 = _reg_pkg("csv108_pkg", {})
with open(os.path.join(_pk108, "preliminary_registration.csv"),
          "wb") as _f108:
    _f108.write(b"paper_id,condition_id\xff\xfe\n")
try:
    _r108, _m108, _pr108, _ri108 = cli.load_registration(
        _pk108, phase="preliminary")
    _csv108 = any("registration CSV unreadable" in p for p in _pr108)
except Exception:
    _csv108 = False
check("v108 an undecodable registration CSV is a problem", _csv108)

# a hash-matching but undecodable image is a calibration problem
_pk108b = _reg_pkg("img108_pkg", {})
_garbage108 = b"this is not an image at all"
_gpath108 = os.path.join(_pk108b, os.path.basename(img_path))
with open(_gpath108, "wb") as _f108b:
    _f108b.write(_garbage108)
_gsha108 = gc.file_sha256(_gpath108)
for _nm108 in ("preliminary_registration.csv", "registration.csv"):
    _rows108 = []
    with open(os.path.join(_pk108b, _nm108), newline="",
              encoding="utf-8") as _f108c:
        _rows108 = [dict(r) for r in _csv.DictReader(_f108c)]
    for _row108 in _rows108:
        _row108["image_sha256"] = _gsha108
    with open(os.path.join(_pk108b, _nm108), "w", newline="",
              encoding="utf-8") as _f108d:
        _w108 = _csv.DictWriter(_f108d, fieldnames=cli.REG_COLUMNS)
        _w108.writeheader()
        for _row108 in _rows108:
            _w108.writerow(_row108)
try:
    _r108b, _m108b, _pr108b, _ri108b = cli.load_registration(
        _pk108b, phase="closing")
    _img108 = any("calibration: image unreadable" in p
                  or "calibration:" in p for p in _pr108b)
except Exception:
    _img108 = False
check("v108 an undecodable image is a problem, not a traceback",
      _img108)

# an undecodable parent figure is a parent/panel problem
_pk108c = _reg_pkg("par108_pkg",
                   {"parent_sha256": gc.file_sha256(_gpath108),
                    "panel_bbox": "[0, 0, 10, 10]"},
                   manifest_over={"parent_files":
                                  {gc.file_sha256(_gpath108):
                                   "parent_garbage.bin"}},
                   extra_files={"parent_garbage.bin":
                                "not an image"})
# extra_files writes text; rewrite the parent as the garbage bytes
with open(os.path.join(_pk108c, "parent_garbage.bin"), "wb") as _f108e:
    _f108e.write(_garbage108)
# the row parent hash must name the garbage file's hash
_ph108 = gc.file_sha256(os.path.join(_pk108c, "parent_garbage.bin"))
for _nm108 in ("preliminary_registration.csv", "registration.csv"):
    _rows108 = []
    with open(os.path.join(_pk108c, _nm108), newline="",
              encoding="utf-8") as _f108f:
        _rows108 = [dict(r) for r in _csv.DictReader(_f108f)]
    for _row108 in _rows108:
        _row108["parent_sha256"] = _ph108
    with open(os.path.join(_pk108c, _nm108), "w", newline="",
              encoding="utf-8") as _f108g:
        _w108 = _csv.DictWriter(_f108g, fieldnames=cli.REG_COLUMNS)
        _w108.writeheader()
        for _row108 in _rows108:
            _w108.writerow(_row108)
# manifest parent_files key must be the same hash
_man108p = os.path.join(_pk108c, "manifest.json")
_man108 = json.load(open(_man108p))
_man108["parent_files"] = {_ph108: "parent_garbage.bin"}
with open(_man108p, "w", encoding="utf-8") as _f108h:
    json.dump(_man108, _f108h)
try:
    _r108c, _m108c, _pr108c, _ri108c = cli.load_registration(
        _pk108c, phase="closing")
    _par108 = any("parent/panel image unreadable" in p
                  for p in _pr108c)
except Exception:
    _par108 = False
check("v108 an undecodable parent figure is a problem", _par108)



# ---------------- v109: r103 (Codex) fixes ----------------
# an unavailable openssl is tooling failure, not an invalid token
_tmp = tempfile.mkdtemp(prefix="grain_v109_")
_tok109 = os.path.join(_tmp, "t.der")
_dat109 = os.path.join(_tmp, "d.txt")
_crt109 = os.path.join(_tmp, "c.pem")
for _p109, _b109 in ((_tok109, b"x"), (_dat109, b"x"), (_crt109, b"x")):
    with open(_p109, "wb") as _f109:
        _f109.write(_b109)
_path109 = os.environ.get("PATH", "")
os.environ["PATH"] = "/nonexistent-grain-v109"
try:
    cli.verify_rfc3161_token_for_file(_tok109, _dat109, _crt109)
    _tu109 = False
except gc.GrainError as _e109:
    _tu109 = _e109.code == "tool_unavailable"
except Exception:
    _tu109 = False
finally:
    os.environ["PATH"] = _path109
check("v109 a missing openssl raises tool_unavailable", _tu109)
# the GUI load refuses a non-object summary grain record in source
_gv_src109 = open(os.path.join(os.path.dirname(cli.__file__),
                               "grain_view.py"), encoding="utf-8").read()
check("v109 GUI load refuses non-object summary grain records",
      "any(not isinstance(g, dict) for g in sg)" in _gv_src109)



# ---------------- v110: r104 (Kiro) fixes ----------------
_locks110 = cli._manifest_env_locks({"g1_report": {}}, lambda rel: b"{}")
check("v110 an empty g1_report object is unresolved, not legacy",
      _locks110 is None)

# a header-valid but pixel-corrupt image refuses at registration:
# build one by truncating a real PNG after its header chunk
_pk110 = _reg_pkg("trunc110_pkg", {})
_ipath110 = os.path.join(_pk110, os.path.basename(img_path))
_raw110 = open(_ipath110, "rb").read()
with open(_ipath110, "wb") as _f110:
    _f110.write(_raw110[:40])
_tsha110 = gc.file_sha256(_ipath110)
for _nm110 in ("preliminary_registration.csv", "registration.csv"):
    _rows110 = []
    with open(os.path.join(_pk110, _nm110), newline="",
              encoding="utf-8") as _f110b:
        _rows110 = [dict(r) for r in _csv.DictReader(_f110b)]
    for _row110 in _rows110:
        _row110["image_sha256"] = _tsha110
    with open(os.path.join(_pk110, _nm110), "w", newline="",
              encoding="utf-8") as _f110c:
        _w110 = _csv.DictWriter(_f110c, fieldnames=cli.REG_COLUMNS)
        _w110.writeheader()
        for _row110 in _rows110:
            _w110.writerow(_row110)
try:
    _r110, _m110, _pr110, _ri110 = cli.load_registration(
        _pk110, phase="closing")
    _tr110 = any("calibration:" in p for p in _pr110)
except Exception:
    _tr110 = False
check("v110 a pixel-corrupt image is a registration problem", _tr110)



# ---------------- v111: r104 (Codex) fixes ----------------
check("v111 _safe_sha256 returns None on an unreadable file",
      cli._safe_sha256(os.path.join(_tmp, "no-such-file.bin")) is None)
check("v111 _safe_sha256 hashes a readable file",
      cli._safe_sha256(_crt109) == gc.file_sha256(_crt109))



# ---------------- v112: r105 (Kiro) fixes ----------------
# an unreadable submitted file in the package-vs-commit comparison
# is a content problem, not an OSError. The payload is a committed
# REGULAR file made unreadable (chmod 0), which forces the guarded
# hash read itself (r106: a dangling symlink can resolve through
# realpath to the not-present branch instead). Where the file
# stays readable (privileged runner), the case is a capability
# skip, recorded as such.
_r112 = os.path.join(_tmp, "pkgcmp112")
os.makedirs(os.path.join(_r112, "pkg"), exist_ok=True)
_f112 = os.path.join(_r112, "pkg", "a.txt")
with open(_f112, "w") as f:
    f.write("committed bytes")
subprocess.check_call(["git", "init", "-q", _r112])
subprocess.check_call(["git", "-C", _r112, "add", "-A"])
subprocess.check_call(["git", "-C", _r112, "-c", "user.email=t@t",
                       "-c", "user.name=t", "commit", "-q", "-m", "x"])
_c112 = subprocess.check_output(
    ["git", "-C", _r112, "rev-parse", "HEAD"], text=True).strip()
os.chmod(_f112, 0)
try:
    with open(_f112, "rb"):
        pass
    _readable112 = True
except OSError:
    _readable112 = False
if _readable112:
    print("SKIP v112 unreadable package file (capability)")
else:
    _pr112 = cli._package_files_match_commit(
        os.path.join(_r112, "pkg"), _r112, _c112)
    check("v112 unreadable package file is a content problem",
          any("content differs" in p for p in _pr112))
os.chmod(_f112, 0o644)

# ---------------- v113: r105 (Codex) fixes ----------------
# a DIRECT second calibration must not pass a bar-only load
_pk113 = _reg_pkg("seccal113", {})
_r113, _m113, _p113, _ri113 = cli.load_registration(
    _pk113, phase="closing")
_nm113 = _r113[0]["_nm_per_px"]
_caldoc113 = json.load(open(os.path.join(
    _pk113, os.path.basename(cal_path))))
_direct113 = {"nm_per_px": _nm113, "uncertainty_rel": 0.01,
              "image_sha256": _caldoc113["image_sha256"],
              "image_width": _caldoc113["image_width"],
              "image_height": _caldoc113["image_height"]}
with open(os.path.join(_pk113, "cal2.json"), "w") as f:
    json.dump(_direct113, f)
_sha113 = gc.file_sha256(os.path.join(_pk113, "cal2.json"))
for _nm113csv in ("preliminary_registration.csv", "registration.csv"):
    _rows113 = []
    with open(os.path.join(_pk113, _nm113csv), newline="",
              encoding="utf-8") as f:
        _rows113 = [dict(r) for r in _csv.DictReader(f)]
    for _row113 in _rows113:
        _row113["second_calibration_file"] = "cal2.json"
        _row113["second_calibration_sha256"] = _sha113
    with open(os.path.join(_pk113, _nm113csv), "w", newline="",
              encoding="utf-8") as f:
        _w113 = _csv.DictWriter(f, fieldnames=cli.REG_COLUMNS)
        _w113.writeheader()
        for _row113 in _rows113:
            _w113.writerow(_row113)
_r113b, _m113b, _p113b, _ri113b = cli.load_registration(
    _pk113, phase="closing", bar_only=True)
check("v113 direct second calibration refused under bar_only",
      any("second calibration method" in p for p in _p113b))
_r113c, _m113c, _p113c, _ri113c = cli.load_registration(
    _pk113, phase="closing")
check("v113 direct second calibration allowed without bar_only",
      not any("second calibration" in p for p in _p113c))



# ---------------- v115: r107 (Kiro) fixes ----------------
# an unreadable bound input is a row deviation, not a crash; an
# unreadable analyze image is the coded image_load_failed error.
# (chmod payload; capability skip where the file stays readable)
_pk115 = _reg_pkg("unread115", {})
_img115 = os.path.join(_pk115, os.path.basename(img_path))
os.chmod(_img115, 0)
try:
    with open(_img115, "rb"):
        pass
    _readable115 = True
except OSError:
    _readable115 = False
if _readable115:
    print("SKIP v115 unreadable inputs (capability)")
    print("SKIP v115 unreadable analyze image (capability)")
else:
    _r115, _m115, _p115, _ri115 = cli.load_registration(
        _pk115, phase="closing", bar_only=True)
    check("v115 unreadable bound image is a row deviation",
          any(v[0] == "image_changed" for v in _ri115.values()))
    try:
        cli.run_analyze(_img115, os.path.join(
            _pk115, os.path.basename(cal_path)), os.path.join(
            _pk115, os.path.basename(roi_path)), gc.default_config(),
            os.path.join(_tmp, "unread115_out"))
        _ge115 = None
    except gc.GrainError as ge:
        _ge115 = ge.code
    except OSError:
        _ge115 = "RAW-OSERROR"
    check("v115 unreadable analyze image is image_load_failed",
          _ge115 == "image_load_failed")
os.chmod(_img115, 0o644)



# ---------------- v116: r108 (Kiro) fixes ----------------
# an unreadable parent figure is a registration problem (guarded
# hash read), never a raw OSError. (chmod payload; capability
# skip where the file stays readable)
import shutil as _sh116
_srcp116 = os.path.join(_tmp, "parent116.png")
_sh116.copyfile(img_path, _srcp116)
_sha116 = gc.file_sha256(_srcp116)
_caldoc116 = json.load(open(cal_path))
_W116, _H116 = _caldoc116["image_width"], _caldoc116["image_height"]
_pk116 = _reg_pkg(
    "parent116", {"parent_sha256": _sha116,
                  "panel_bbox": json.dumps([0, 0, _W116, _H116])},
    manifest_over={"parent_files": {_sha116: "parent116.png"}})
_sh116.copyfile(img_path, os.path.join(_pk116, "parent116.png"))
_r116, _m116, _p116, _ri116 = cli.load_registration(
    _pk116, phase="closing")
check("v116 readable parent figure passes the parent check",
      not any("parent" in p for p in _p116))
os.chmod(os.path.join(_pk116, "parent116.png"), 0)
try:
    with open(os.path.join(_pk116, "parent116.png"), "rb"):
        pass
    _readable116 = True
except OSError:
    _readable116 = False
if _readable116:
    print("SKIP v116 unreadable parent (capability)")
else:
    _r116b, _m116b, _p116b, _ri116b = cli.load_registration(
        _pk116, phase="closing")
    check("v116 unreadable parent figure is a problem",
          any("parent hash mismatch" in p for p in _p116b))
os.chmod(os.path.join(_pk116, "parent116.png"), 0o644)



# ---------------- v117: r109 (Kiro) fixes ----------------
# verify_lock and the registration index digest answer unreadable
# files with problems/digests, never a raw OSError (chmod payload;
# capability skip where files stay readable)
_ld117 = os.path.join(_tmp, "lock117")
os.makedirs(_ld117, exist_ok=True)
_env117 = os.path.join(_ld117, "env.json")
with open(_env117, "w") as f:
    f.write("{}")
_man117 = {"lock": {"installed_manifest": {
    "file": "env.json", "sha256": gc.file_sha256(_env117)}}}
_pk117 = _reg_pkg("digest117", {})
_csv117 = os.path.join(_pk117, "registration.csv")
os.chmod(_env117, 0)
os.chmod(_csv117, 0)
try:
    with open(_env117, "rb"):
        pass
    _readable117 = True
except OSError:
    _readable117 = False
if _readable117:
    print("SKIP v117 unreadable lock manifest (capability)")
    print("SKIP v117 unreadable index digest (capability)")
else:
    check("v117 unreadable lock manifest is a problem",
          any("hash differs" in p
              for p in cli.verify_lock(_man117, _ld117)))
    _dg117, _pl117 = cli.registration_index_digest(
        _pk117, [], {}, closing=True)
    check("v117 unreadable registration CSV digests as None",
          _pl117["registration_csv"] is None)
os.chmod(_env117, 0o644)
os.chmod(_csv117, 0o644)



# ---------------- v118: r108 (Codex) + r110 (Kiro) fixes ----------------
# guarded authentication hash reads: attempts log, candidate
# register (index digest), eligibility findings (chmod payloads;
# capability skip where files stay readable)
_lg118 = os.path.join(_tmp, "attempts118.jsonl")
with open(_lg118, "w") as f:
    f.write("{}\n")
_lgsha118 = gc.file_sha256(_lg118)
_pk118 = _reg_pkg("digest118", {})
_cr118 = os.path.join(_pk118, "candidate_register.csv")
with open(_cr118, "w") as f:
    f.write("paper_id,decision,reason,source\n")
_rd118 = os.path.join(_tmp, "findings118")
os.makedirs(_rd118, exist_ok=True)
_fd118 = os.path.join(_rd118, "eligibility_findings.json")
with open(_fd118, "w") as f:
    f.write("{}")
for _p118 in (_lg118, _cr118, _fd118):
    os.chmod(_p118, 0)
try:
    with open(_lg118, "rb"):
        pass
    _readable118 = True
except OSError:
    _readable118 = False
if _readable118:
    print("SKIP v118 unreadable attempts log (capability)")
    print("SKIP v118 unreadable candidate register digest (capability)")
    print("SKIP v118 unreadable findings file (capability)")
else:
    check("v118 unreadable attempts log is a problem",
          cli.attempts_log_problem(
              _lg118, {"attempts_log_sha256": _lgsha118},
              _tmp, _tmp) is not None)
    _dg118, _pl118 = cli.registration_index_digest(
        _pk118, [], {}, closing=True)
    check("v118 unreadable candidate register digests as None",
          _pl118["candidate_register"] is None)
    _fp118, _fdv118 = cli.findings_problems(
        _rd118, {"findings_sha256": "0" * 64}, [], {})
    check("v118 unreadable findings file is a problem",
          any("findings file missing or hash mismatch" in p
              for p in _fp118))
for _p118 in (_lg118, _cr118, _fd118):
    os.chmod(_p118, 0o644)



# ---------------- v119: r111 (Codex + Kiro) fixes ----------------
# (1) stale analyze artifacts are invalidated by a new attempt
_out119 = os.path.join(_tmp, "stale119")
cli.run_analyze(img_path, cal_path, roi_path, gc.default_config(),
                _out119)
check("v119 first analyze writes a summary",
      os.path.isfile(os.path.join(_out119, "summary.json")))
_doc119 = json.load(open(cal_path))
_doc119["image_sha256"] = "0" * 64
_bad119 = os.path.join(_tmp, "bad119.cal.json")
with open(_bad119, "w") as f:
    json.dump(_doc119, f)
try:
    cli.run_analyze(img_path, _bad119, roi_path,
                    gc.default_config(), _out119)
    _e119 = None
except gc.GrainError as ge:
    _e119 = ge.code
check("v119 failed rerun clears the stale summary",
      _e119 is not None
      and not os.path.exists(os.path.join(_out119, "summary.json")))

# (2) the second scale bar must point in a different direction
_sha_img = gc.file_sha256(img_path)
_u200 = 4.0 * math.sqrt(2.0) / 200.0
def _bar_doc119(eps):
    return {"bar": {"px": 200, "value": 500, "unit": "nm",
                    "endpoints": eps},
            "image_sha256": _sha_img, "image_width": 900,
            "image_height": 900}
def _dir_pkg119(name, eps2):
    d1 = json.dumps(_bar_doc119([[100, 100], [300, 100]]))
    d2 = json.dumps(_bar_doc119(eps2))
    h1 = _hl.sha256(d1.encode()).hexdigest()
    h2 = _hl.sha256(d2.encode()).hexdigest()
    pkg = _reg_pkg(name, {
        "calibration_file": "bar.cal.json",
        "calibration_sha256": h1, "bar_px": "200",
        "u": repr(_u200),
        "second_calibration_file": "bar2.cal.json",
        "second_calibration_sha256": h2})
    with open(os.path.join(pkg, "bar.cal.json"), "w") as f:
        f.write(d1)
    with open(os.path.join(pkg, "bar2.cal.json"), "w") as f:
        f.write(d2)
    return pkg
_pk119a = _dir_pkg119("dir119a", [[100, 100], [300, 100]])
_pk119b = _dir_pkg119("dir119b", [[100, 100], [100, 300]])
_r119a, _m119a, _p119a, _ri119a = cli.load_registration(
    _pk119a, phase="closing")
_r119b, _m119b, _p119b, _ri119b = cli.load_registration(
    _pk119b, phase="closing")
check("v119 parallel second bar is refused",
      any("different direction" in p for p in _p119a))
check("v119 perpendicular second bar passes direction",
      not any("different direction" in p for p in _p119b))

# (3) the index digest records precision derivation paths
_dg119, _pl119 = cli.registration_index_digest(
    _pk119b, _r119b, _m119b, closing=True)
check("v119 index digest records precision paths",
      _pl119["precision_paths"].get("PI/CI/a")
      in ("decimal", "trailing_zeros"))

# (4) guarded diagnostics hashes (chmod payloads; capability
# skip where files stay readable)
_diag119 = os.path.join(_pk119b, "diagnostics.json")
with open(_diag119, "w") as f:
    f.write("{}")
_log119 = os.path.join(_tmp, "attempts119.jsonl")
with open(_log119, "w") as f:
    f.write(json.dumps({"kind": "lineage",
                        "previous_batch": "b0",
                        "previous_results_commit": "c0"}) + "\n")
    f.write(json.dumps({"kind": "diagnostic",
                        "preliminary_commit": "P1",
                        "diagnostics_sha256": "abc"}) + "\n")
_cr119 = os.path.join(_pk119b, "candidate_register.csv")
with open(_cr119, "w") as f:
    f.write("candidate,status,reason,source\n")
    f.write("PX,include,r,pool\n")
for _p119 in (_diag119, _cr119):
    os.chmod(_p119, 0)
try:
    with open(_diag119, "rb"):
        pass
    _readable119 = True
except OSError:
    _readable119 = False
if _readable119:
    print("SKIP v119 unreadable diagnostics digest (capability)")
    print("SKIP v119 unreadable attempts diagnostics (capability)")
    print("SKIP v119 unreadable candidate register (capability)")
else:
    _dg119b, _pl119b = cli.registration_index_digest(
        _pk119b, _r119b, _m119b, closing=True)
    check("v119 unreadable diagnostics digests as None",
          _pl119b["diagnostics"] is None)
    check("v119 unreadable diagnostics is an attempts problem",
          cli.attempts_log_problem(
              _log119,
              {"preliminary_commit": "P1",
               "attempts_log_sha256": gc.file_sha256(_log119)},
              _pk119b, "")
          == "attempts log has no diagnostic entry binding this "
             "batch's diagnostics")
    check("v119 unreadable candidate register is a problem",
          cli.candidate_register_problem(
              _pk119b, "", None, None) is not None)
for _p119 in (_diag119, _cr119):
    os.chmod(_p119, 0o644)



# ---------------- v120: r112 (Codex) fixes ----------------
# (1) the attempts diagnostic binding cannot be satisfied by
# None == None (missing file, missing hash)
_pk120 = _reg_pkg("att120", {})
_log120 = os.path.join(_tmp, "attempts120.jsonl")
with open(_log120, "w") as f:
    f.write(json.dumps({"kind": "lineage",
                        "previous_batch": "b0",
                        "previous_results_commit": "c0"}) + "\n")
    f.write(json.dumps({"kind": "diagnostic",
                        "preliminary_commit": "P1"}) + "\n")
_man120 = {"preliminary_commit": "P1",
           "attempts_log_sha256": gc.file_sha256(_log120)}
check("v120 missing diagnostics cannot bind by absence",
      cli.attempts_log_problem(_log120, _man120, _pk120, "")
      == "attempts log has no diagnostic entry binding this "
         "batch's diagnostics")
_diag_doc120 = json.dumps({"diagnostics": {}})
with open(os.path.join(_pk120, "diagnostics.json"), "w") as f:
    f.write(_diag_doc120)
_log120b = os.path.join(_tmp, "attempts120b.jsonl")
with open(_log120b, "w") as f:
    f.write(json.dumps({"kind": "lineage",
                        "previous_batch": "b0",
                        "previous_results_commit": "c0"}) + "\n")
    f.write(json.dumps(
        {"kind": "diagnostic", "preliminary_commit": "P1",
         "diagnostics_sha256":
             _hl.sha256(_diag_doc120.encode()).hexdigest()}) + "\n")
_man120b = {"preliminary_commit": "P1",
            "attempts_log_sha256": gc.file_sha256(_log120b)}
check("v120 present diagnostics with matching hash binds",
      cli.attempts_log_problem(_log120b, _man120b, _pk120, "")
      != "attempts log has no diagnostic entry binding this "
         "batch's diagnostics")

# (2) a changed second calibration is a row deviation, not a
# frame refusal
def _bar_doc120(eps, px):
    return {"bar": {"px": px, "value": 500, "unit": "nm",
                    "endpoints": eps},
            "image_sha256": _sha_img, "image_width": 900,
            "image_height": 900}
_d120 = json.dumps(_bar_doc120([[100, 100], [300, 100]], 200))
_pk120b = _reg_pkg("second120", {
    "calibration_file": "bar.cal.json",
    "calibration_sha256": _hl.sha256(_d120.encode()).hexdigest(),
    "bar_px": "200", "u": repr(_u200),
    "second_calibration_file": "bar2.cal.json",
    "second_calibration_sha256": "0" * 64})
with open(os.path.join(_pk120b, "bar.cal.json"), "w") as f:
    f.write(_d120)
with open(os.path.join(_pk120b, "bar2.cal.json"), "w") as f:
    f.write(_d120)
_r120, _m120, _p120, _ri120 = cli.load_registration(
    _pk120b, phase="closing")
check("v120 changed second calibration is a row deviation",
      _ri120.get("PI/CI/a", (None,))[0] == "second_calibration_changed"
      and not any("second calibration hash mismatch" in p
                  for p in _p120))

# (3) the 30-degree direction boundary is inclusive
_dx120 = 200.0 * math.cos(math.radians(30.0))
_dy120 = 200.0 * math.sin(math.radians(30.0))
_px120 = math.hypot(_dx120, _dy120)
_d120b = json.dumps(_bar_doc120(
    [[100, 100], [100 + _dx120, 100 + _dy120]], _px120))
_pk120c = _reg_pkg("dir120", {
    "calibration_file": "bar.cal.json",
    "calibration_sha256": _hl.sha256(_d120.encode()).hexdigest(),
    "bar_px": "200", "u": repr(_u200),
    "second_calibration_file": "bar2.cal.json",
    "second_calibration_sha256":
        _hl.sha256(_d120b.encode()).hexdigest()})
with open(os.path.join(_pk120c, "bar.cal.json"), "w") as f:
    f.write(_d120)
with open(os.path.join(_pk120c, "bar2.cal.json"), "w") as f:
    f.write(_d120b)
_r120c, _m120c, _p120c, _ri120c = cli.load_registration(
    _pk120c, phase="closing")
check("v120 a 30-degree second bar is accepted",
      not any("different direction" in p for p in _p120c))

# (4) a malformed --config also invalidates prior artifacts
_root120 = os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))
_out120 = os.path.join(_tmp, "cli120_out")
_rc120 = subprocess.run(
    [sys.executable, "-m", "audit_app.grain_cli", "analyze",
     "--image", img_path, "--calibration", cal_path,
     "--roi", roi_path, "--out", _out120],
    capture_output=True, text=True, cwd=_root120)
_badcfg120 = os.path.join(_tmp, "bad120.json")
with open(_badcfg120, "w") as f:
    f.write("{not json")
_rc120b = subprocess.run(
    [sys.executable, "-m", "audit_app.grain_cli", "analyze",
     "--image", img_path, "--calibration", cal_path,
     "--roi", roi_path, "--config", _badcfg120,
     "--out", _out120],
    capture_output=True, text=True, cwd=_root120)
check("v120 malformed config exits 1 with no stale summary",
      _rc120.returncode == 2 and _rc120b.returncode == 1
      and not os.path.exists(os.path.join(_out120, "summary.json")))

# (5) a blocked grains.csv leaves no summary (publication order)
_out120d = os.path.join(_tmp, "blocked120")
os.makedirs(os.path.join(_out120d, "grains.csv"))
try:
    cli.run_analyze(img_path, cal_path, roi_path,
                    gc.default_config(), _out120d)
    _e120 = None
except Exception as ex:
    _e120 = type(ex).__name__
check("v120 blocked grains.csv leaves no summary",
      _e120 is not None
      and not os.path.exists(os.path.join(_out120d, "summary.json")))



# ---------------- v121: r113 fixes ----------------
# (1) JSON publication is atomic: a failed dump leaves nothing
_aw121 = os.path.join(_tmp, "atomic121.json")
try:
    cli._write_json({"x": object()}, _aw121)
    _e121 = None
except Exception as ex:
    _e121 = type(ex).__name__
check("v121 failed JSON write leaves no partial file",
      _e121 is not None and not os.path.exists(_aw121)
      and not os.path.exists(_aw121 + ".tmp-" + str(os.getpid())))
with open(_aw121, "w") as f:
    f.write("ORIGINAL")
try:
    cli._write_json({"x": object()}, _aw121)
except Exception:
    pass
check("v121 failed JSON write preserves the prior file",
      open(_aw121).read() == "ORIGINAL")

# (2) an unreadable preliminary registration is a problem, not
# an exception (closing phase, epkg from the v69 block)
_pre121 = os.path.join(epkg, "preliminary_registration.csv")
os.chmod(_pre121, 0)
try:
    _r121, _m121, _p121, _ri121 = cli.load_registration(
        epkg, phase="closing")
    _e121b = None
except Exception as ex:
    _e121b = type(ex).__name__
    _p121 = []
finally:
    os.chmod(_pre121, 0o644)
_is_root121 = hasattr(os, "geteuid") and os.geteuid() == 0
if _is_root121 or os.name == "nt":
    # capability carve-out (v133 gram diagnosis, Codex CLOSED):
    # root ignores chmod on POSIX, and Windows chmod cannot make a
    # file unreadable to its owner, so the unreadable-preliminary
    # scenario is not constructible on either; it stays exercised
    # on ordinary POSIX runs
    print("SKIP v121 unreadable preliminary (chmod cannot deny "
          "reads here)")
else:
    check("v121 unreadable preliminary is a closing problem",
          _e121b is None and any(
              "closing registration differs" in p for p in _p121))

# (3) an unreadable expansion protocol file is a hash mismatch
_proto121 = os.path.join(_tmp, "proto121.md")
with open(_proto121, "w") as f:
    f.write("protocol")
os.chmod(_proto121, 0)
try:
    _ep121 = cli.expansion_protocol_problem(
        {"expansion_protocol": {"file": "proto121.md",
                                "sha256": "x", "commit": "C"}},
        _tmp)
    _e121c = None
except Exception as ex:
    _e121c = type(ex).__name__
    _ep121 = None
finally:
    os.chmod(_proto121, 0o644)
if _is_root121:
    print("SKIP v121 unreadable protocol (root ignores chmod)")
else:
    check("v121 unreadable protocol file is a hash mismatch",
          _e121c is None
          and _ep121 == "expansion protocol file hash mismatch")

# (4) malformed manifest members are refusals, not exceptions
check("v121 malformed tsa member is a problem",
      cli.tsa_fingerprint_problem({"tsa": ["bad"]}, _tmp)
      == "manifest tsa entry is malformed")
check("v121 malformed expansion member is a problem",
      cli.expansion_protocol_problem(
          {"expansion_protocol": ["bad"]}, _tmp)
      == "expansion protocol declaration is malformed")

# (5) a digitized row records the digitization derivation path
_pk121 = _reg_pkg("digi121", {})
with open(os.path.join(_pk121, "registration.csv"),
          newline="", encoding="utf-8-sig") as f:
    _rows121 = list(_csv.DictReader(f))
_row121 = dict(_rows121[0])
_row121.update({"condition_id": "CI2", "panel_id": "b",
                "role": "secondary", "reported_source": "digitized",
                "reported_verbatim": "",
                "digitization_uncertainty_nm": "5",
                "reported_precision": "10",
                "reported_value": "300"})
with open(os.path.join(_pk121, "registration.csv"), "w",
          newline="", encoding="utf-8") as f:
    _w121 = _csv.DictWriter(f, fieldnames=cli.REG_COLUMNS)
    _w121.writeheader()
    _w121.writerow(_rows121[0])
    _w121.writerow(_row121)
_r121d, _m121d, _p121d, _ri121d = cli.load_registration(_pk121)
_d121, _pl121 = cli.registration_index_digest(
    _pk121, _r121d, _m121d)
check("v121 digitized row records digitization_uncertainty path",
      _pl121["precision_paths"].get("PI/CI2/b")
      == "digitization_uncertainty")



# ---------------- v122: r114 fixes ----------------
# (1) nested manifest path fields must be strings
check("v122 non-string tsa cert_file is malformed",
      cli.tsa_fingerprint_problem(
          {"tsa": {"fingerprint": "x", "cert_file": []}}, _tmp)
      == "manifest tsa cert_file is malformed")
check("v122 non-string expansion file is malformed",
      cli.expansion_protocol_problem(
          {"expansion_protocol": {"file": [], "sha256": "x",
                                  "commit": "C"}}, _tmp)
      == "expansion protocol declaration is malformed")

# (2) a blank mandatory path is an input deviation
_pk122 = _reg_pkg("blank122", {"calibration_file": ""})
_r122, _m122, _p122, _ri122 = cli.load_registration(_pk122)
check("v122 blank calibration_file is an input deviation",
      _ri122.get("PI/CI/a", (None,))[0] == "input_missing")

# (3) parent fidelity compares decoded pixels, not palette indices
from PIL import Image as _Im122
_idx122 = [[(x + y) % 2 for x in range(20)] for y in range(10)]
_palA122 = [0, 0, 0, 255, 255, 255] + [0] * (768 - 6)
_palB122 = [255, 255, 255, 0, 0, 0] + [0] * (768 - 6)
def _pal_img122(pal):
    im = _Im122.new("P", (20, 10))
    im.putpalette(pal)
    im.putdata([v for row in _idx122 for v in row])
    return im
_pk122b = _reg_pkg("pal122", {})
_pal_path122 = os.path.join(_pk122b, "parent.png")
_pal_img122(_palA122).save(_pal_path122)
_pan_path122 = os.path.join(_pk122b, os.path.basename(img_path))
_pal_img122(_palB122).save(_pan_path122)
_man122p = os.path.join(_pk122b, "manifest.json")
_man122 = json.load(open(_man122p))
_man122["parent_files"] = {
    gc.file_sha256(_pal_path122): "parent.png"}
with open(_man122p, "w") as f:
    json.dump(_man122, f)
with open(os.path.join(_pk122b, "registration.csv"),
          newline="", encoding="utf-8-sig") as f:
    _rows122 = list(_csv.DictReader(f))
_rows122[0].update({
    "image_sha256": gc.file_sha256(_pan_path122),
    "parent_sha256": gc.file_sha256(_pal_path122),
    "panel_bbox": "[0, 0, 20, 10]"})
for _csv122 in ("preliminary_registration.csv",
                  "registration.csv"):
    with open(os.path.join(_pk122b, _csv122), "w",
              newline="", encoding="utf-8") as f:
        _w122 = _csv.DictWriter(f, fieldnames=cli.REG_COLUMNS)
        _w122.writeheader()
        _w122.writerow(_rows122[0])
_r122b, _m122b, _p122b, _ri122b = cli.load_registration(_pk122b)
check("v122 different palette is a parent pixel mismatch",
      any("panel pixels differ from parent crop" in p
          for p in _p122b))
_pal_img122(_palA122).save(_pan_path122)
_rows122[0]["image_sha256"] = gc.file_sha256(_pan_path122)
for _csv122 in ("preliminary_registration.csv",
                "registration.csv"):
    with open(os.path.join(_pk122b, _csv122), "w",
              newline="", encoding="utf-8") as f:
        _w122 = _csv.DictWriter(f, fieldnames=cli.REG_COLUMNS)
        _w122.writeheader()
        _w122.writerow(_rows122[0])
_r122c, _m122c, _p122c, _ri122c = cli.load_registration(_pk122b)
check("v122 same palette passes the parent pixel check",
      not any("panel pixels differ from parent crop" in p
              for p in _p122c))



# ---------------- v123: r115 fixes ----------------
# (1) a non-string parent_files value is a registration problem
_pk123 = _reg_pkg("pfv123", {})
_pp123 = os.path.join(_pk123, "parent.png")
with open(_pp123, "wb") as f:
    f.write(b"parent")
_man123p = os.path.join(_pk123, "manifest.json")
_man123 = json.load(open(_man123p))
_man123["parent_files"] = {gc.file_sha256(_pp123): 7}
with open(_man123p, "w") as f:
    json.dump(_man123, f)
for _csv123 in ("preliminary_registration.csv",
                "registration.csv"):
    with open(os.path.join(_pk123, _csv123),
              newline="", encoding="utf-8-sig") as f:
        _rows123 = list(_csv.DictReader(f))
    _rows123[0]["parent_sha256"] = gc.file_sha256(_pp123)
    _rows123[0]["panel_bbox"] = "[0, 0, 1, 1]"
    with open(os.path.join(_pk123, _csv123), "w",
              newline="", encoding="utf-8") as f:
        _w123 = _csv.DictWriter(f, fieldnames=cli.REG_COLUMNS)
        _w123.writeheader()
        _w123.writerow(_rows123[0])
try:
    _r123, _m123, _p123, _ri123 = cli.load_registration(_pk123)
    _e123 = None
except Exception as ex:
    _e123 = type(ex).__name__
    _p123 = []
check("v123 non-string parent_files value is a problem",
      _e123 is None and any("parent_files entry is malformed" in p
                            for p in _p123))

# (2) a non-object eligibility raises a coded GrainError
try:
    gc.validate_roi_input(
        {"modality": "SE-SEM-top-view", "eligibility": [True]},
        100, 100)
    _e123b = None
except gc.GrainError as ex:
    _e123b = ex.code
except Exception as ex:
    _e123b = type(ex).__name__
check("v123 non-object eligibility is a coded error",
      _e123b == "bad_roi")



# ---------------- v124: r116 fixes ----------------
# (1) a non-object manifest returns a dict row_input, and finalize
# still writes the DEVELOPMENT record for that package
_pk124 = os.path.join(_tmp, "badman124")
os.makedirs(_pk124)
with open(os.path.join(_pk124, "manifest.json"), "w") as f:
    f.write("[]")
_r124x, _m124x, _p124x, _ri124x = cli.load_registration(_pk124)
check("v124 non-object manifest returns a dict row_input",
      any("not a JSON object" in p for p in _p124x)
      and isinstance(_ri124x, dict))
_out124f = os.path.join(_tmp, "finalize124.json")
_rc124f = subprocess.run(
    [sys.executable, "-m", "audit_app.grain_cli", "finalize",
     "--registration", _pk124,
     "--results-manifest", os.path.join(_tmp, "nope.json"),
     "--registration-token", os.path.join(_tmp, "nope.tsr"),
     "--results-token", os.path.join(_tmp, "nope2.tsr"),
     "--out", _out124f], capture_output=True, text=True,
    cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_dev124 = False
if os.path.isfile(_out124f):
    with open(_out124f, encoding="utf-8") as f:
        _dev124 = json.load(f).get("status") == "DEVELOPMENT"
check("v124 finalize on a non-object manifest writes the record",
      _rc124f.returncode == 1 and _dev124
      and "Traceback" not in _rc124f.stderr)

# (2) a non-string remote_url is a problem string, not an exception
check("v124 non-string remote_url is malformed, not a crash",
      cli.remote_host_problem({"remote_host": "otherhost.invalid",
                               "remote_url": 7})
      == "manifest remote_url is malformed")

# (3) frame-level parent_files values are validated even when no
# row references the entry
_pk124b = _reg_pkg("pfv124", {},
                   manifest_over={"parent_files": {"SOMEHASH": 7}})
_r124b, _m124b, _p124b, _ri124b = cli.load_registration(_pk124b)
check("v124 frame-level parent_files value validation",
      any("parent_files entry for SOMEHASH is malformed" in p
          for p in _p124b))

# (4) eligibility: a present non-object (even falsy) is bad_roi;
# an absent eligibility stays ineligible_image
def _elig_code124(doc):
    try:
        gc.validate_roi_input(doc, 100, 100)
        return None
    except gc.GrainError as ex:
        return ex.code
    except Exception as ex:
        return type(ex).__name__
check("v124 falsy non-object eligibility is bad_roi",
      all(_elig_code124({"modality": "SE-SEM-top-view",
                         "eligibility": _pl}) == "bad_roi"
          for _pl in ([], None, 0, ""))
      and _elig_code124({"modality": "SE-SEM-top-view"})
      == "ineligible_image")

# (5) a non-object ROI document in analyze raises bad_roi
_roi124 = os.path.join(_tmp, "roi124.json")
with open(_roi124, "w") as f:
    f.write("[]")
try:
    cli.run_analyze(img_path, cal_path, _roi124,
                    gc.default_config(), os.path.join(_tmp, "ana124"))
    _e124 = None
except gc.GrainError as ex:
    _e124 = ex.code
except Exception as ex:
    _e124 = type(ex).__name__
check("v124 non-object ROI document raises bad_roi", _e124 == "bad_roi")

# (6) parent fidelity is lossless for 16-bit images: an identical
# I;16 crop passes, a shifted one is rejected
from PIL import Image as _Im124
_par124 = (np.arange(16, dtype=np.uint16).reshape(4, 4) * 100 + 1000)
def _pkg16_124(name, panel_arr):
    _pk = _reg_pkg(name, {}, manifest_over={"parent_files": {}})
    _pp = os.path.join(_pk, "parent16.png")
    _Im124.fromarray(_par124).save(_pp)
    _ph = gc.file_sha256(_pp)
    _imgp = None
    for _nm in ("preliminary_registration.csv", "registration.csv"):
        with open(os.path.join(_pk, _nm), newline="",
                  encoding="utf-8") as f:
            _rows = [dict(r) for r in _csv.DictReader(f)]
        for _row in _rows:
            _imgp = os.path.join(_pk, _row["image_path"])
            _Im124.fromarray(panel_arr).save(_imgp)
            _row["image_sha256"] = gc.file_sha256(_imgp)
            _row["parent_sha256"] = _ph
            _row["panel_bbox"] = "[0, 0, 2, 2]"
        with open(os.path.join(_pk, _nm), "w", newline="",
                  encoding="utf-8") as f:
            _w = _csv.DictWriter(f, fieldnames=cli.REG_COLUMNS)
            _w.writeheader()
            for _row in _rows:
                _w.writerow(_row)
    _mp = os.path.join(_pk, "manifest.json")
    _man = json.load(open(_mp))
    _man["parent_files"] = {_ph: "parent16.png"}
    with open(_mp, "w") as f:
        json.dump(_man, f)
    return _pk
_pk124e = _pkg16_124("par16eq124", _par124[0:2, 0:2])
_r124e, _m124e, _p124e, _ri124e = cli.load_registration(_pk124e)
check("v124 identical 16-bit crop passes fidelity",
      not any("panel pixels differ" in p for p in _p124e))
_pk124s = _pkg16_124("par16sh124", _par124[0:2, 0:2] + 100)
_r124s, _m124s, _p124s, _ri124s = cli.load_registration(_pk124s)
check("v124 shifted 16-bit crop fails fidelity",
      any("panel pixels differ" in p for p in _p124s))



# ---- v125 (r117): entry-boundary behaviour, diagnostics ROI guard,
# mixed-family fidelity ---------------------------------------------
# an unexpected exception INSIDE finalize is caught by the entry
# wrapper and still produces the DEVELOPMENT record
_orig_fin = cli.cmd_finalize
def _boom(_args):
    raise RuntimeError("injected finalize failure")
cli.cmd_finalize = _boom
try:
    _fin_out = os.path.join(_tmp, "finalize_entry_record.json")
    _rc_fin = cli.cmd_finalize_entry(
        _types.SimpleNamespace(out=_fin_out))
    with open(_fin_out, encoding="utf-8") as _ff:
        _fin_doc = json.load(_ff)
    check("v125 finalize entry catches an injected internal failure",
          _rc_fin == 1 and _fin_doc.get("status") == "DEVELOPMENT"
          and any("finalize failed unexpectedly" in str(_x)
                  for _x in _fin_doc.get("refusals", [])))
finally:
    cli.cmd_finalize = _orig_fin

# run_diagnostics rejects a non-object ROI document with bad_roi
_diag_pkg = os.path.join(_tmp, "diagroi_pkg")
os.makedirs(_diag_pkg, exist_ok=True)
Image.fromarray(np.full((24, 24), 120, np.uint8)).save(
    os.path.join(_diag_pkg, "im.png"))
with open(os.path.join(_diag_pkg, "roi.json"), "w",
          encoding="utf-8") as _rf:
    _rf.write("[]")
_diag_row = {"paper_id": "DP", "condition_id": "c1",
             "panel_id": "p1", "role": "primary",
             "statistic": "mean_ecd", "image_path": "im.png",
             "roi_file": "roi.json", "_nm_per_px": 2.0,
             "image_sha256": "x"}
expect_error(
    "v125 run_diagnostics rejects a non-object ROI document",
    "bad_roi",
    lambda: cli.run_diagnostics([_diag_row], _diag_pkg,
                                cli._diagnostic_config()))

# mixed-family parent/panel pairs cannot authenticate (r117)
def _pkg_mix_125(name, parent_img, panel_img):
    _pk = _reg_pkg(name, {}, manifest_over={"parent_files": {}})
    _pp = os.path.join(_pk, "parent_mix.tif")
    parent_img.save(_pp)
    _ph = gc.file_sha256(_pp)
    for _nm in ("preliminary_registration.csv", "registration.csv"):
        with open(os.path.join(_pk, _nm), newline="",
                  encoding="utf-8") as f:
            _rows = [dict(r) for r in _csv.DictReader(f)]
        for _row in _rows:
            _imgp = os.path.join(_pk, "panel_mix.tif")
            panel_img.save(_imgp)
            _row["image_path"] = "panel_mix.tif"
            _row["image_sha256"] = gc.file_sha256(_imgp)
            _row["parent_sha256"] = _ph
            _row["panel_bbox"] = "[0, 0, 24, 24]"
        with open(os.path.join(_pk, _nm), "w", newline="",
                  encoding="utf-8") as f:
            _w = _csv.DictWriter(f, fieldnames=cli.REG_COLUMNS)
            _w.writeheader()
            for _row in _rows:
                _w.writerow(_row)
    _mp = os.path.join(_pk, "manifest.json")
    _man = json.load(open(_mp))
    _man["parent_files"] = {_ph: "parent_mix.tif"}
    with open(_mp, "w") as f:
        json.dump(_man, f)
    return _pk

def _fidelity_problem125(pk):
    return any("panel pixels differ" in _x
               or "across image families" in _x
               for _x in cli.load_registration(pk)[2])

_p_mix1 = _pkg_mix_125(
    "mixintfloat125",
    Image.fromarray(np.zeros((24, 24), dtype=np.uint16)),
    Image.fromarray(np.full((24, 24), 0.5, dtype=np.float32)))
check("v125 integer parent vs float panel cannot authenticate",
      _fidelity_problem125(_p_mix1))
_p_mix2 = _pkg_mix_125(
    "mixintrgba125",
    Image.fromarray(np.full((24, 24), 29, dtype=np.uint16)),
    Image.new("RGBA", (24, 24), (0, 0, 255, 0)))
check("v125 integer parent vs RGBA panel cannot authenticate",
      _fidelity_problem125(_p_mix2))
_p_ff = _pkg_mix_125(
    "mixfloateq125",
    Image.fromarray(np.full((24, 24), 0.5, dtype=np.float32)),
    Image.fromarray(np.full((24, 24), 0.5, dtype=np.float32)))
check("v125 float parent vs identical float panel authenticates",
      not _fidelity_problem125(_p_ff))



# ---- v126 (r118): quarantine ownership + path-type tripwires ----
_view_src126 = open(os.path.join(os.path.dirname(
    os.path.abspath(cli.__file__)), "grain_view.py"),
    encoding="utf-8").read()
_i126 = _view_src126.index("def _commit_audit_pair")
_j126 = _view_src126.index("def _save_actions", _i126)
_commit_src126 = _view_src126[_i126:_j126]
check("v126 commit refuses a pre-existing quarantine marker",
      "if os.path.isfile(marker_path):" in _commit_src126
      and _commit_src126.index("if os.path.isfile(marker_path):")
      < _commit_src126.index("cli._write_json(_payload, marker_path)"))
check("v126 ROI given_path is type-checked before probing",
      "if not isinstance(_roi_gp, str):" in _view_src126)
check("v126 save path has an error-dialog boundary",
      _view_src126.count('except Exception as _e_save:') == 2)



# ---- v127 (r119): preservation authentication tripwires ----
check("v127 preservation authenticates by hash, not existence",
      "def _preserve_discarded" in _view_src126
      and "gc.file_sha256(_keep) == _src_sha" in _view_src126
      and "gc.file_sha256(_keep) != _src_sha" in _view_src126)
check("v127 no bare copyfile preservation remains",
      "shutil.copyfile(path, _keep)" not in _view_src126)



# ---- v128 (r120): writer schema projection tripwire ----
check("v128 retained rows are projected onto the writer schema",
      '_rows = [{k: a.get(k, "") for k in ACTION_COLUMNS}'
      in _view_src126)



# ---- v129 (r121): analyze cleanup never deletes its own input ----
_al129 = os.path.join(_tmp, "alias129")
os.makedirs(_al129, exist_ok=True)
_img129 = os.path.join(_al129, "labels.tif")
with open(_img129, "wb") as _f129:
    _f129.write(b"input image bytes")
expect_error("v129 analyze refuses an input aliasing an artifact",
             "input_output_alias",
             lambda: cli.run_analyze(_img129, _img129, _img129,
                                     gc.default_config(), _al129))
check("v129 the aliased input survives the refusal",
      open(_img129, "rb").read() == b"input image bytes")



# ---- v131 (r123): AST census of cleanup calls + batch overlap ----
import ast as _ast131
import glob as _glob131
_bad131 = []
_n131 = 0
_pkgdir131 = os.path.dirname(os.path.abspath(cli.__file__))
for _mp131 in sorted(_glob131.glob(
        os.path.join(_pkgdir131, "**", "*.py"), recursive=True)):
    _tree131 = _ast131.parse(open(_mp131, encoding="utf-8").read())
    for _node131 in _ast131.walk(_tree131):
        if not isinstance(_node131, _ast131.Call):
            continue
        _f131 = _node131.func
        _nm131 = (_f131.attr if isinstance(_f131, _ast131.Attribute)
                  else getattr(_f131, "id", ""))
        if _nm131 != "_clear_run_artifacts":
            continue
        _n131 += 1
        _kw131 = [k for k in _node131.keywords if k.arg == "inputs"]
        if not _kw131 or (isinstance(
                _kw131[0].value,
                (_ast131.Tuple, _ast131.List, _ast131.Set))
                and not _kw131[0].value.elts) or (
                isinstance(_kw131[0].value, _ast131.Dict)
                and not _kw131[0].value.keys):
            _bad131.append(os.path.basename(_mp131))
check("v131 AST census: every cleanup call passes non-empty inputs",
      not _bad131 and _n131 >= 5)
_hits131 = cli._registered_inputs_under(
    [{"image_path": "P1%2FC1%2Fa/source.png",
      "calibration_file": "", "roi_file": "roi.json"}],
    "/registered/pkg",
    ["/registered/pkg/P1%2FC1%2Fa",
     "/registered/pkg/results_manifest.json"])
check("v131 batch overlap check finds an input inside a row dir",
      _hits131 == [os.path.join("/registered/pkg",
                                "P1%2FC1%2Fa/source.png")])
check("v131 batch overlap check is silent for disjoint outputs",
      cli._registered_inputs_under(
          [{"image_path": "img.png", "calibration_file": "c.json",
            "roi_file": "r.json"}],
          "/registered/pkg", ["/elsewhere/out"]) == [])
_src131 = open(cli.__file__, encoding="utf-8").read()
check("v131 cmd_batch checks overlap before any deletion",
      _src131.index("_registered_inputs_under(rows, pkg, _targets")
      < min(_src131.index("os.remove(_stale)"),
            _src131.index("_shutil.rmtree(_rd)")))



# ---- v132 (r124): full bindings, case identity, per-run freeze ----
_hits132 = cli._registered_inputs_under(
    [{"image_path": "", "calibration_file": "",
      "roi_file": "", "second_calibration_file": "sub/cal2.json"}],
    "/pkg132", ["/pkg132/sub"])
check("v132 second calibration is inside the protected set",
      _hits132 == [os.path.join("/pkg132", "sub/cal2.json")])
_hits132b = cli._registered_inputs_under(
    [], "/pkg132", ["/pkg132/rowdir"],
    extra_paths=["/pkg132/rowdir/parent.png"])
check("v132 parent figures are inside the protected set",
      _hits132b == ["/pkg132/rowdir/parent.png"])
_al132 = os.path.join(_tmp, "casealias132")
os.makedirs(_al132, exist_ok=True)
_lab132 = os.path.join(_al132, "labels.tif")
with open(_lab132, "wb") as _f132:
    _f132.write(b"case input")
expect_error("v132 cleanup refuses a case-aliased input",
             "input_output_alias",
             lambda: cli._clear_run_artifacts(
                 _al132, inputs=(os.path.join(_al132, "LABELS.TIF"),)))
check("v132 the case-aliased input survives",
      open(_lab132, "rb").read() == b"case input")
_pkg132 = os.path.join(_tmp, "pkg132")
os.makedirs(_pkg132, exist_ok=True)
_img132 = os.path.join(_pkg132, "im.png")
with open(_img132, "wb") as _f132:
    _f132.write(b"v1")
_row132 = {"image_path": "im.png",
           "image_sha256": gc.file_sha256(_img132),
           "calibration_file": "", "roi_file": "",
           "second_calibration_file": ""}
check("v132 intact row inputs pass the freeze check",
      cli._row_inputs_changed(_row132, _pkg132) == [])
with open(_img132, "wb") as _f132:
    _f132.write(b"v2")
check("v132 an edited input is caught by the freeze check",
      cli._row_inputs_changed(_row132, _pkg132) == ["image_path"])


print()
if FAILED:
    print("FAILED (final gate):", FAILED)
    sys.exit(1)
print("ALL GRAIN UNIT TESTS PASSED (final gate)")
