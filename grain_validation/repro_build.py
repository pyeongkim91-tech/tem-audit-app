"""Verdict reproduction set — package builder (stage 1: assembly).

Builds the synthetic registration package of REPRO_SET_PLAN.md v2
up to the preliminary registration (two commits), then self-checks
with load_registration(phase="preliminary"). Later stages
(diagnose -> closing -> attestations -> batch -> results ->
finalize, and the defect cases) drive the same layout.

Design rules (plan v2):
- Panels are generated ONCE here with grain_core.generate_fixture
  (the frozen G1 generator); for the real legs the identical
  panel BYTES are distributed from one reference generation and
  hash-verified against this build's record.
- Reported values are the frozen pipeline's own reference
  measurements on those panels (CLI analyze, default config),
  rounded to 0.1 nm with reported_precision 0.1 and u 0.05 — the
  synthetic papers "report" what the reference run measured, so
  the confirmatory PASS is engineered, not hoped for.
- The attempts log lives OUTSIDE the package dir (sibling), at
  the CLI default path.
"""
import csv as _csv
import csv
import io
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
sys.path.insert(0, REPO_ROOT)

from audit_app import grain_cli as cli  # noqa: E402
from audit_app import grain_core as gc  # noqa: E402
from audit_app import grain_reference as gr  # noqa: E402

# (paper_id, series_id, condition_id, target_nm, nm_per_px, seed,
#  statistic, doi)
PANELS = [
    ("RP-A", "SA", "C150", 150, 1.0, 42, "mean_ecd", "10.9999/repro.a"),
    ("RP-A", "SA", "C300", 300, 1.0, 42, "mean_ecd", "10.9999/repro.a"),
    ("RP-A", "SA", "C600", 600, 1.0, 42, "mean_ecd", "10.9999/repro.a"),
    ("RP-B", "SBI", "C300I", 300, 2.5, 43, "intercept", "10.9999/repro.b"),
    ("RP-B", "SBE", "C150E", 150, 2.5, 43, "mean_ecd", "10.9999/repro.b"),
]
GIT_ENV = dict(os.environ, GIT_AUTHOR_NAME="Repro Set",
               GIT_AUTHOR_EMAIL="repro@example.invalid",
               GIT_COMMITTER_NAME="Repro Set",
               GIT_COMMITTER_EMAIL="repro@example.invalid")
# one axis belongs to one series per paper (registration rule):
# RP-B's two single-condition series need distinct axis labels
AXIS_BY_SERIES = {
    ("RP-A", "SA"): "nominal target grain size",
    ("RP-B", "SBI"): "nominal target grain size (intercept)",
    ("RP-B", "SBE"): "nominal target grain size (ECD)",
}


def _git(repo, *a):
    r = subprocess.run(["git", "-C", repo, *a], capture_output=True,
                       text=True, env=GIT_ENV)
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(a)}: {r.stderr.strip()}")
    return r.stdout.strip()


def _reference_validity(labels, boundary, nm_per_px):
    gt = gr.reference_ecd_populations(labels, boundary, nm_per_px,
                                      gc.DEFAULT_D_EXPECTED_NM)
    return gt["border_excluded"]["N"] >= 30 and \
        gt["border_included"]["N"] >= 30


def generate_panels(panels_dir):
    """Generate the fixture panels; return per-condition records."""
    os.makedirs(panels_dir, exist_ok=True)
    from PIL import Image
    recs = []
    for (paper, series, cond, target, nmpx, seed, stat, doi) in PANELS:
        gen = gc.generate_fixture(target, nmpx, seed,
                                  validity_fn=_reference_validity)
        if gen is None:
            raise RuntimeError(f"fixture generation failed: {cond}")
        img8, _gt, _b, F, _n, _steps = gen
        name = f"{paper}_{cond}"
        img_path = os.path.join(panels_dir, name + ".png")
        Image.fromarray(img8).save(img_path)
        img_sha = gc.file_sha256(img_path)
        cal_path, roi_path = cli._fixture_cal_roi(
            panels_dir, name, img_sha, F, F, nmpx)
        # diagnose (bar_only) refuses direct calibration: rewrite the
        # fixture sidecar in scale-bar form. The bar record declares
        # the digitization of the panel's scale: px endpoints whose
        # distance is exactly 200 px and a label value that reproduces
        # the fixture nm_per_px exactly (200 nm at 1.0, 500 nm at 2.5).
        import math as _math
        bar_px = 200.0
        bar_value = nmpx * bar_px
        cal_u = 4.0 * _math.sqrt(2.0) / bar_px
        with open(cal_path, encoding="utf-8") as f:
            cal_doc = json.load(f)
        cal_doc.pop("nm_per_px", None)
        cal_doc["bar"] = {"px": bar_px, "value": bar_value, "unit": "nm",
                          "endpoints": [[24, 990], [224, 990]]}
        cal_doc["uncertainty_rel"] = cal_u
        with open(cal_path, "w", encoding="utf-8") as f:
            json.dump(cal_doc, f, indent=1, sort_keys=True)
            f.write("\n")
        recs.append(dict(paper=paper, series=series, cond=cond,
                         target=target, nmpx=nmpx, seed=seed,
                         statistic=stat, doi=doi, name=name,
                         img=img_path, cal=cal_path, roi=roi_path,
                         bar_px=bar_px, bar_value=bar_value, cal_u=cal_u))
    return recs


def reference_measure(recs, ref_dir, python):
    """Run the frozen analyze per panel; attach reported values."""
    os.makedirs(ref_dir, exist_ok=True)
    for rec in recs:
        out = os.path.join(ref_dir, rec["name"])
        r = subprocess.run(
            [python, "-m", "audit_app.grain_cli", "analyze",
             "--image", rec["img"], "--calibration", rec["cal"],
             "--roi", rec["roi"], "--out", out],
            capture_output=True, text=True, cwd=REPO_ROOT)
        if r.returncode not in (0, 2):
            raise RuntimeError(f"analyze {rec['name']}: {r.stderr[:300]}")
        with open(os.path.join(out, "summary.json")) as f:
            s = json.load(f)
        if rec["statistic"] == "mean_ecd":
            v = s["ecd"]["border_excluded"]["mean"]
            n = s["ecd"]["border_excluded"]["N"]
        else:
            v = s["lbar"]["lbar_nm"]
            n = s["lbar"]["segment_total"]
        if s["status"] != "ok" or not v or v <= 0:
            raise RuntimeError(f"reference run not ok: {rec['name']}")
        rec["measured"] = v
        rec["n"] = n
        rec["reported"] = f"{v:.1f}"
        # sub-90 nm fraction of the border-excluded ECD population,
        # from the same reference run's grains.csv
        grows = list(_csv.DictReader(
            open(os.path.join(out, "grains.csv"))))
        pop = [float(g["ecd_nm"]) for g in grows
               if g["used"] == "True" and g["touches_border"] == "False"]
        rec["sub90"] = (f"{sum(1 for e in pop if e < 90.0) / len(pop):.3f}"
                        if pop else "indeterminate")
    return recs


def build_package(workdir, recs, remote_url, remote_host):
    """Assemble repo + pkg, attempts log, preliminary 2 commits."""
    repo = os.path.join(workdir, "repo")
    pkg = os.path.join(repo, "pkg")
    os.makedirs(pkg, exist_ok=True)
    # panels are copied INTO the package (registered files live
    # under the package dir, as in _reg_pkg)
    for rec in recs:
        for src, kind in ((rec["img"], "img"), (rec["cal"], "cal"),
                          (rec["roi"], "roi")):
            dst = os.path.join(pkg, os.path.basename(src))
            with open(src, "rb") as f, open(dst, "wb") as g:
                g.write(f.read())
            rec[kind + "_pkg"] = dst
    # TSA pin bundle (recipe asset, identical bytes on all legs)
    bundle_src = os.path.join(HERE, "repro_assets", "tsa_pin_bundle.pem")
    with open(bundle_src, "rb") as f, \
            open(os.path.join(pkg, "tsa_pin_bundle.pem"), "wb") as g:
        g.write(f.read())
    # candidate register (candidate values ARE paper_ids)
    with open(os.path.join(pkg, "candidate_register.csv"), "w",
              newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["candidate", "status", "reason", "source"])
        for paper in ("RP-A", "RP-B"):
            w.writerow([paper, "include",
                        "synthetic reproduction-set paper", "pool"])
    # condition inventory (every registered condition appears)
    with open(os.path.join(pkg, "condition_inventory.csv"), "w",
              newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["paper_id", "condition_id", "axis_label",
                    "axis_quote", "exclusion_reason"])
        for rec in recs:
            w.writerow([rec["paper"], rec["cond"],
                        AXIS_BY_SERIES[(rec["paper"], rec["series"])],
                        "synthetic reproduction set; conditions ordered "
                        "by nominal target size (150, 300, 600 nm)", ""])
    # registration CSVs (preliminary form; registration.csv is the
    # closing-phase name for the same rows)
    rows = []
    for rec in recs:
        r = {c: "" for c in cli.REG_COLUMNS}
        r.update({
            "paper_id": rec["paper"], "series_id": rec["series"],
            "condition_id": rec["cond"], "panel_id": rec["name"],
            "statistic": rec["statistic"],
            "population": ("all_labels" if rec["statistic"] == "intercept"
                           else "border_excluded"),
            "population_basis": "confirmed", "role": "primary",
            "aggregation": "single_field",
            "reported_verbatim": rec["reported"],
            "reported_value": rec["reported"],
            "reported_unit": "nm", "reported_precision": "0.1",
            "reported_source": "printed",
            "sub90_fraction_reported": rec.get("sub90", "indeterminate"),
            "sub90_source": "printed",
            "distribution_evidence": "published",
            "pixel_aspect": "square_attested",
            "image_path": os.path.basename(rec["img_pkg"]),
            "roi_file": os.path.basename(rec["roi_pkg"]),
            "calibration_file": os.path.basename(rec["cal_pkg"]),
            "image_sha256": gc.file_sha256(rec["img_pkg"]),
            "roi_sha256": gc.file_sha256(rec["roi_pkg"]),
            "calibration_sha256": gc.file_sha256(rec["cal_pkg"]),
            "acquisition_quote": "synthetic fixture panel",
            "acquisition_source": "grain_core.generate_fixture",
            "definition_quote": "synthetic reproduction set",
            "bar_label_verbatim": f"{rec['bar_value']:g} nm",
            "bar_px": f"{rec['bar_px']:g}",
            "u": repr(rec["cal_u"]), "doi": rec["doi"],
        })
        rows.append(r)
    for nm in ("preliminary_registration.csv", "registration.csv"):
        with open(os.path.join(pkg, nm), "w", newline="",
                  encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cli.REG_COLUMNS)
            w.writeheader()
            for r in rows:
                w.writerow(r)
    # registration index (preliminary form)
    idx = {"phase": "preliminary",
           "papers": sorted({rec["paper"] for rec in recs})}
    with open(os.path.join(pkg, "registration_index.json"), "w") as f:
        json.dump(idx, f, indent=1, sort_keys=True)
    # manifest (preliminary_commit added by the record commit)
    manifest = {
        "remote_url": remote_url, "remote_host": remote_host,
        "tsa": {"fingerprint":
                "32e841a95cc1164101ffde41298ef2fc75c1c4372ef095e88a6bbd47dfb191fc",
                "cert_file": "tsa_pin_bundle.pem"},
        "config_set": cli.config_set_hashes(),
    }
    man_path = os.path.join(pkg, "manifest.json")
    with open(man_path, "w") as f:
        json.dump(manifest, f, indent=1, sort_keys=True)
    # attempts log: sibling of the package dir (CLI default path)
    log_path = os.path.join(repo, "attempts.jsonl")
    r = subprocess.run(
        [sys.executable, "-m", "audit_app.grain_cli", "attempts",
         "--log", log_path, "--init"],
        capture_output=True, text=True, cwd=REPO_ROOT)
    if r.returncode != 0:
        raise RuntimeError(f"attempts --init: {r.stderr[:300]}")
    # git: content commit, then record commit (preliminary_commit)
    _git(repo, "init", "-b", "main", ".") if not os.path.isdir(
        os.path.join(repo, ".git")) else None
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "repro preliminary content")
    content_commit = _git(repo, "rev-parse", "HEAD")
    manifest["preliminary_commit"] = content_commit
    with open(man_path, "w") as f:
        json.dump(manifest, f, indent=1, sort_keys=True)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "repro preliminary record")
    record_commit = _git(repo, "rev-parse", "HEAD")
    return dict(repo=repo, pkg=pkg, content_commit=content_commit,
                record_commit=record_commit, log=log_path)


def main():
    workdir = sys.argv[1]
    remote_url = sys.argv[2] if len(sys.argv) > 2 else \
        "https://github.com/example.invalid/repro.git"
    remote_host = sys.argv[3] if len(sys.argv) > 3 else "github.com"
    os.makedirs(workdir, exist_ok=True)
    recs = generate_panels(os.path.join(workdir, "panels"))
    recs = reference_measure(recs, os.path.join(workdir, "ref"),
                             sys.executable)
    for rec in recs:
        print(f"{rec['paper']}/{rec['cond']} {rec['statistic']}: "
              f"measured {rec['measured']:.2f} (N={rec['n']}) "
              f"-> reported {rec['reported']}")
    built = build_package(workdir, recs, remote_url, remote_host)
    print("content commit:", built["content_commit"])
    print("record commit: ", built["record_commit"])
    _rows, _man, problems, _ri = cli.load_registration(
        built["pkg"], phase="preliminary")
    print("load_registration problems:", len(problems))
    for p in problems:
        print(" -", p)


if __name__ == "__main__":
    main()
