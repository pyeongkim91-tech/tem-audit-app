"""Decision-table tests for the frozen judging procedure (spec 4.3/6).

Data-driven: fabricated registration rows + summary dicts in the exact
shapes judge_batch consumes. Each case pins one stage or interaction.
Run: .venv/bin/python tests/test_grain_judge.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from audit_app.grain_cli import (judge_batch, row_id_of, RUN_KINDS,
                                 _condition_calibration_envelope)

FAILURES = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  {extra}" if not cond and extra else ""))
    if not cond:
        FAILURES.append(name)


def row(paper="P1", cond="C1", panel="a", series="S1", statistic="mean_ecd",
        population="border_excluded", aggregation="multi_field_pooled",
        role="primary", reported="500", precision="1", sd="", basis="confirmed",
        sub90=""):
    return {"paper_id": paper, "condition_id": cond, "panel_id": panel,
            "series_id": series, "statistic": statistic, "population": population,
            "aggregation": aggregation, "role": role,
            "reported_value": reported, "reported_precision": precision,
            "reported_sd": sd, "reported_sd_verbatim": "", "sub90_fraction_reported": sub90,
            "distribution_evidence": "published",
            "population_basis": basis, "_u": 0.02, "_nm_per_px": 2.5}


def ecd_summary(mean, n=120, status="ok", incl_mean=None, grains=None, u=0.02):
    def blk(m):
        return {"status": status if m is not None else "insufficient_grains",
                "mean": m, "median": m, "sd": 40.0, "N": n if m is not None else 0}
    if grains is None:
        grains = ([{"ecd_nm": mean, "touches_border": False, "used": True}] * n
                  if mean is not None else [])
    return {"status": "ok",
            "ecd": {"border_excluded": blk(mean),
                    "border_included": blk(incl_mean if incl_mean is not None else mean)},
            "lbar": {"status": "ok", "lbar_nm": 480.0, "segment_total": 120,
                     "line_length_total": 57600.0},
            "n_all": n, "groove_area_fraction": 0.05,
            "grains": grains, "config": {"d_expected_nm": 300},
            "calibration": {"u": u}}


def lbar_summary(val, segments=120, status="ok"):
    return {"status": "ok",
            "ecd": {"border_excluded": {"status": "ok", "mean": 500.0, "median": 500.0,
                                        "sd": 40.0, "N": 120},
                    "border_included": {"status": "ok", "mean": 500.0, "median": 500.0,
                                        "sd": 40.0, "N": 120}},
            "lbar": {"status": status, "lbar_nm": val, "segment_total": segments,
                     "line_length_total": (val or 0) * segments},
            "n_all": 120, "groove_area_fraction": 0.05}


def summaries_for(rows, primary, variants=None):
    """primary: {row_id: summary}; variants: {(row_id, kind): summary}.
    Missing variant summaries default to the primary one."""
    out = {}
    for r in rows:
        rid = row_id_of(r)
        for kind in RUN_KINDS:
            if variants and (rid, kind) in variants:
                out[(rid, kind)] = variants[(rid, kind)]
            else:
                out[(rid, kind)] = primary[rid]
    return out


def judge(rows, primary, variants=None, diagnostics=None, deviations=None):
    return judge_batch(rows, summaries_for(rows, primary, variants),
                       diagnostics or {}, deviations or {})


# 1 — clean PASS (interval fully inside [0.8, 1.2])
r = [row()]
conds, batch = judge(r, {row_id_of(r[0]): ecd_summary(505.0)})
c = conds["P1/C1"]
check("clean PASS", c["status"] == "PASS", str(c))

# 2 — FAIL (interval disjoint above 1.2)
conds, batch = judge(r, {row_id_of(r[0]): ecd_summary(700.0)})
check("disjoint FAIL", conds["P1/C1"]["status"] == "FAIL", str(conds["P1/C1"]))

# 3 — BOUNDARY (interval straddles 1.2)
conds, _ = judge(r, {row_id_of(r[0]): ecd_summary(590.0)})
check("boundary candidate", conds["P1/C1"]["status"] == "BOUNDARY", str(conds["P1/C1"]))

# 4 — stage A no_result (panel produced no ECD statistics)
conds, _ = judge(r, {row_id_of(r[0]): ecd_summary(None)})
c = conds["P1/C1"]
check("stage A no_result", c["status"] == "INCONCLUSIVE" and "no_result" in c["codes"], str(c))

# 5 — stage A2 aggregation_unmatched wins over no_result labelling
r5 = [row(aggregation="multi_field_unknown")]
conds, _ = judge(r5, {row_id_of(r5[0]): ecd_summary(505.0)})
c = conds["P1/C1"]
check("A2 aggregation_unmatched", c["status"] == "INCONCLUSIVE"
      and "aggregation_unmatched" in c["codes"], str(c))

# 6 — A2 population_mismatch from the (re-executed) diagnostic cap
conds, _ = judge(r, {row_id_of(r[0]): ecd_summary(505.0)},
                 diagnostics={"P1/C1": {"cap": True}})
c = conds["P1/C1"]
check("A2 population_mismatch", c["status"] == "INCONCLUSIVE"
      and "population_mismatch" in c["codes"], str(c))

# 7 — A2 population_sensitive (defaulted basis, populations diverge > 10%)
r7 = [row(basis="defaulted")]
conds, _ = judge(r7, {row_id_of(r7[0]): ecd_summary(500.0, incl_mean=580.0)})
c = conds["P1/C1"]
check("A2 population_sensitive", c["status"] == "INCONCLUSIVE"
      and "population_sensitive" in c["codes"], str(c))

# 8 — A2 rounding_dominated (p > 0.10 v)
r8 = [row(reported="500", precision="60")]
conds, _ = judge(r8, {row_id_of(r8[0]): ecd_summary(505.0)})
c = conds["P1/C1"]
check("A2 rounding_dominated", c["status"] == "INCONCLUSIVE"
      and "rounding_dominated" in c["codes"], str(c))

# 9 — stage C deviation: condition ends with the deviation code, and its
# series partner is NOT dragged into a trend failure
ra = row(cond="C1", reported="400")
rb = row(cond="C2", reported="600")
rows9 = [ra, rb]
prim9 = {row_id_of(ra): ecd_summary(390.0), row_id_of(rb): ecd_summary(610.0)}
conds, _ = judge(rows9, prim9, deviations={("P1", "C1"): "eligibility_deviation"})
check("stage C code", conds["P1/C1"]["status"] == "INCONCLUSIVE"
      and "eligibility_deviation" in conds["P1/C1"]["codes"], str(conds["P1/C1"]))
check("stage C partner untouched", conds["P1/C2"]["status"] == "PASS", str(conds["P1/C2"]))

# 9b - stage C with a SET of deviation codes (r80): rows of one
# condition may deviate for different reasons; the condition ends
# INCONCLUSIVE carrying every code, the batch is not invalidated
conds, _ = judge(rows9, prim9, deviations={
    ("P1", "C1"): {"roi_changed", "calibration_changed"}})
check("stage C code set", conds["P1/C1"]["status"] == "INCONCLUSIVE"
      and "roi_changed" in conds["P1/C1"]["codes"]
      and "calibration_changed" in conds["P1/C1"]["codes"],
      str(conds["P1/C1"]))
check("stage C code set partner untouched",
      conds["P1/C2"]["status"] == "PASS", str(conds["P1/C2"]))

# 10 — trend reversal fails BOTH endpoints
prim10 = {row_id_of(ra): ecd_summary(650.0), row_id_of(rb): ecd_summary(350.0)}
conds, _ = judge(rows9, prim10)
check("trend reversed both FAIL",
      conds["P1/C1"]["status"] == "FAIL" and conds["P1/C2"]["status"] == "FAIL"
      and "trend_reversed" in conds["P1/C1"]["codes"]
      and "trend_reversed" in conds["P1/C2"]["codes"], str(conds))

# 11 — measured TIE against a non-tied reported pair is a reversal (M4)
prim11 = {row_id_of(ra): ecd_summary(500.0), row_id_of(rb): ecd_summary(500.0)}
conds, _ = judge(rows9, prim11)
check("trend measured tie is reversal",
      conds["P1/C1"]["status"] == "FAIL" and conds["P1/C2"]["status"] == "FAIL",
      str(conds))

# 12 — reported tie: no trend check at all
ra12 = row(cond="C1", reported="500", precision="10")
rb12 = row(cond="C2", reported="505", precision="10")
prim12 = {row_id_of(ra12): ecd_summary(600.0), row_id_of(rb12): ecd_summary(400.0)}
conds, _ = judge([ra12, rb12], prim12)
check("reported tie skips trend",
      "trend_reversed" not in conds["P1/C1"]["codes"]
      and "trend_reversed" not in conds["P1/C2"]["codes"], str(conds))

# 13 — stage D sd_outside caps an otherwise-PASS interval
r13 = [row(sd="5")]
conds, _ = judge(r13, {row_id_of(r13[0]): ecd_summary(520.0)})
c = conds["P1/C1"]
check("stage D sd_outside", c["status"] == "INCONCLUSIVE" and "sd_outside" in c["codes"], str(c))

# 13b - simultaneous reasons are ALL recorded (r94): sd_outside
# and a sensitivity flip together keep both codes
r13b = [row(sd="5")]
rid13b = row_id_of(r13b[0])
conds, _ = judge(r13b, {rid13b: ecd_summary(520.0)},
                 variants={(rid13b, "sensitivity_0.7"): ecd_summary(700.0)})
c = conds["P1/C1"]
check("sd_outside and sensitivity_flip accumulate",
      c["status"] == "INCONCLUSIVE" and "sd_outside" in c["codes"]
      and "sensitivity_flip" in c["codes"], str(c))

# 13c - B2 + D + E accumulate together (r95; Codex's payload):
# the attainable-set cap, the SD cap and a sensitivity flip all
# fire on one condition and every code is recorded
_g13c = ([{"ecd_nm": 90.1, "touches_border": False, "used": True}] * 270
         + [{"ecd_nm": 200.0, "touches_border": False, "used": True}] * 30)
_r13c = row(sd="0.01")
_r13c["reported_value"] = "101"
_r13c["reported_precision"] = "1"
_r13c["_u"] = 0.10
_rid13c = row_id_of(_r13c)
_prim13c = {_rid13c: ecd_summary(101.09, grains=_g13c)}
_var13c = {(_rid13c, "sensitivity_1.4"): ecd_summary(
    200.0, grains=[{"ecd_nm": 200.0, "touches_border": False,
                    "used": True}] * 30)}
conds, _ = judge([_r13c], _prim13c, variants=_var13c)
c = conds["P1/C1"]
check("B2, sd_outside and sensitivity_flip accumulate",
      c["status"] == "INCONCLUSIVE"
      and "calibration_sensitive" in c["codes"]
      and "sd_outside" in c["codes"]
      and "sensitivity_flip" in c["codes"], str(c))

# 14 — stage E: d_expected sensitivity point-category flip
r14 = [row()]
rid14 = row_id_of(r14[0])
prim14 = {rid14: ecd_summary(505.0)}
var14 = {(rid14, "sensitivity_0.7"): ecd_summary(700.0)}
conds, _ = judge(r14, prim14, variants=var14)
c = conds["P1/C1"]
check("stage E sensitivity_flip", c["status"] == "INCONCLUSIVE"
      and "sensitivity_flip" in c["codes"]
      and "calibration_sensitive" not in c["codes"], str(c))

# 15 — stage E: perturbation-only flip is calibration_sensitive
var15 = {(rid14, "perturb_plus"): ecd_summary(700.0)}
conds, _ = judge(r14, prim14, variants=var15)
c = conds["P1/C1"]
check("stage E calibration_sensitive", c["status"] == "INCONCLUSIVE"
      and "calibration_sensitive" in c["codes"]
      and "sensitivity_flip" not in c["codes"], str(c))

# 16 — stage E: variant no-result counts as a flip
var16 = {(rid14, "sensitivity_1.4"): ecd_summary(None)}
conds, _ = judge(r14, prim14, variants=var16)
c = conds["P1/C1"]
check("stage E variant no-result flips", c["status"] == "INCONCLUSIVE"
      and "sensitivity_flip" in c["codes"], str(c))

# 17 — batch PASS predicate: 3 primaries, 2 papers, ECD + intercept,
# one multi-condition primary series with trend checks run
c1 = row(paper="P1", cond="C1", series="S1", reported="400")
c2 = row(paper="P1", cond="C2", series="S1", reported="600")
c3 = row(paper="P2", cond="C1", series="S9", statistic="intercept", reported="480")
rows17 = [c1, c2, c3]
prim17 = {row_id_of(c1): ecd_summary(405.0), row_id_of(c2): ecd_summary(595.0),
          row_id_of(c3): lbar_summary(478.0)}
conds, batch = judge(rows17, prim17)
check("batch PASS predicate", batch["verdict"] == "PASS", str(batch))

# 17b — same shape but the intercept primary is BOUNDARY: no PASS
prim17b = dict(prim17)
prim17b[row_id_of(c3)] = lbar_summary(590.0)
conds, batch = judge(rows17, prim17b)
check("batch not PASS without all primaries PASS", batch["verdict"] != "PASS", str(batch))

# 18 — cross-paper series_id collision must not pair conditions (m1)
x1 = row(paper="P1", cond="C1", series="S1", reported="400")
x2 = row(paper="P2", cond="C1", series="S1", reported="600")
prim18 = {row_id_of(x1): ecd_summary(650.0), row_id_of(x2): ecd_summary(350.0)}
conds, _ = judge([x1, x2], prim18)
check("series pairing is per-paper",
      "trend_reversed" not in conds["P1/C1"]["codes"]
      and "trend_reversed" not in conds["P2/C1"]["codes"], str(conds))

# 19 — A2 priority: a population cap beats a numeric FAIL (stage order)
conds, _ = judge(r, {row_id_of(r[0]): ecd_summary(700.0)},
                 diagnostics={"P1/C1": {"cap": True}})
c = conds["P1/C1"]
check("A2 cap wins over numeric FAIL", c["status"] == "INCONCLUSIVE"
      and "population_mismatch" in c["codes"], str(c))

# 20 — multi-panel pooled aggregation is N-weighted
pa = row(panel="a", reported="550")
pb = row(panel="b", reported="550")
rows20 = [pa, pb]
prim20 = {row_id_of(pa): ecd_summary(400.0, n=100),
          row_id_of(pb): ecd_summary(600.0, n=300)}
conds, _ = judge(rows20, prim20)
c = conds["P1/C1"]
check("pooled aggregation N-weighted", c["measured"] == 550.0
      and c["status"] == "PASS", str(c))

# 21 — multi-panel mean-of-means aggregation ignores N
pa21 = row(panel="a", reported="500", aggregation="multi_field_mean_of_means")
pb21 = row(panel="b", reported="500", aggregation="multi_field_mean_of_means")
prim21 = {row_id_of(pa21): ecd_summary(400.0, n=100),
          row_id_of(pb21): ecd_summary(600.0, n=300)}
conds, _ = judge([pa21, pb21], prim21)
c = conds["P1/C1"]
check("mean-of-means aggregation", c["measured"] == 500.0
      and c["status"] == "PASS", str(c))

# 22 — population_sensitive when one population is absent entirely
r22 = [row(basis="defaulted")]
s22 = ecd_summary(500.0)
s22["ecd"]["border_included"] = {"status": "insufficient_grains",
                                 "mean": None, "median": None, "sd": None, "N": 0}
conds, _ = judge(r22, {row_id_of(r22[0]): s22})
c = conds["P1/C1"]
check("population_sensitive absent population", c["status"] == "INCONCLUSIVE"
      and "population_sensitive" in c["codes"], str(c))

# 23 — stage E order flip is attributed to BOTH endpoints (N1 regression):
# variant values keep each condition's own point category but swap order
e1 = row(cond="C1", series="S1", reported="500", precision="1")
e2 = row(cond="C2", series="S1", reported="520", precision="1")
rows23 = [e1, e2]
prim23 = {row_id_of(e1): ecd_summary(500.0), row_id_of(e2): ecd_summary(520.0)}
var23 = {(row_id_of(e1), "sensitivity_0.7"): ecd_summary(530.0),
         (row_id_of(e2), "sensitivity_0.7"): ecd_summary(515.0)}
conds, _ = judge(rows23, prim23, variants=var23)
check("stage E order flip flags both endpoints",
      conds["P1/C1"]["status"] == "INCONCLUSIVE"
      and "sensitivity_flip" in conds["P1/C1"]["codes"]
      and conds["P1/C2"]["status"] == "INCONCLUSIVE"
      and "sensitivity_flip" in conds["P1/C2"]["codes"], str(conds))

# 24 — batch trend evidence needs a primary-primary trend check (N9):
# the series' two primaries are reported-tied; only a primary-secondary
# pair is non-tied, so trend_ok must stay false and the batch not PASS
t1 = row(paper="P1", cond="C1", series="S1", reported="500", precision="10")
t2 = row(paper="P1", cond="C2", series="S1", reported="505", precision="10")
t3 = row(paper="P1", cond="C3", series="S1", reported="700", role="secondary")
t4 = row(paper="P2", cond="C1", series="S9", statistic="intercept", reported="480")
rows24 = [t1, t2, t3, t4]
prim24 = {row_id_of(t1): ecd_summary(500.0), row_id_of(t2): ecd_summary(505.0),
          row_id_of(t3): ecd_summary(700.0), row_id_of(t4): lbar_summary(478.0)}
conds, batch = judge(rows24, prim24)
check("no batch PASS on secondary-only trend evidence",
      batch["verdict"] != "PASS", str(batch))
# control: untie the primaries and the same shape passes
t2b = row(paper="P1", cond="C2", series="S1", reported="600", precision="10")
rows24b = [t1, t2b, t3, t4]
prim24b = dict(prim24)
prim24b[row_id_of(t2b)] = ecd_summary(600.0)
conds, batch = judge(rows24b, prim24b)
check("batch PASS with primary-primary trend evidence",
      batch["verdict"] == "PASS", str(batch))

# 25 — round-3 N-2 regression: a whitespace-padded 'indeterminate' sub90
# value must still fire the population_mismatch cap (registration stores
# the stripped form and the judge strips before comparing — a padded
# literal must never fail open into a PASS)
r25 = [row(sub90=" indeterminate ")]
conds, _ = judge(r25, {row_id_of(r25[0]): ecd_summary(505.0)})
c = conds["P1/C1"]
check("padded indeterminate sub90 still caps (round-3 N-2)",
      c["status"] == "INCONCLUSIVE" and "population_mismatch" in c["codes"], str(c))

# 26 — v53 endpoint rule: a reversal against a SECONDARY partner is
# recorded on the secondary only; the primary's status is untouched
# (secondary trends never support or damage the verdict)
r26 = [row(cond="C1", reported="100"), row(cond="C2", reported="105", role="secondary")]
conds, _ = judge(r26, {row_id_of(r26[0]): ecd_summary(110.0),
                       row_id_of(r26[1]): ecd_summary(95.0)})
check("primary unaffected by secondary-partner reversal (v53)",
      conds["P1/C1"]["status"] == "PASS"
      and "trend_reversed" not in conds["P1/C1"]["codes"]
      and conds["P1/C2"]["status"] == "FAIL"
      and "trend_reversed" in conds["P1/C2"]["codes"], str(conds))

# 27 — v53 endpoint rule: secondary-secondary reversal fails both
# endpoints (record-only; neither is a primary)
r27 = [row(cond="C1", reported="100", role="secondary"),
       row(cond="C2", reported="110", role="secondary")]
conds, _ = judge(r27, {row_id_of(r27[0]): ecd_summary(115.0),
                       row_id_of(r27[1]): ecd_summary(105.0)})
check("secondary-secondary reversal fails both (v53)",
      conds["P1/C1"]["status"] == "FAIL" and conds["P1/C2"]["status"] == "FAIL"
      and "trend_reversed" in conds["P1/C1"]["codes"]
      and "trend_reversed" in conds["P1/C2"]["codes"], str(conds))

# 28 — v55 pair calibration-interval check (Codex r54 case): the joint
# perturbations preserve the order, but opposing per-condition endpoints
# reverse it, so both endpoints are calibration_sensitive; with tiny u
# the same pair passes clean
r28a = row(cond="CA", reported="500"); r28a["_u"] = 0.05
r28b = row(cond="CB", reported="510"); r28b["_u"] = 0.05
rows28 = [r28a, r28b]
conds, _ = judge(rows28, {row_id_of(r28a): ecd_summary(500.0, u=0.05),
                          row_id_of(r28b): ecd_summary(510.0, u=0.05)})
check("v55 opposing calibration endpoints cap both endpoints",
      conds["P1/CA"]["status"] == "INCONCLUSIVE"
      and conds["P1/CB"]["status"] == "INCONCLUSIVE"
      and "calibration_sensitive" in conds["P1/CA"]["codes"]
      and "calibration_sensitive" in conds["P1/CB"]["codes"], str(conds))
r28c = row(cond="CA", reported="500"); r28c["_u"] = 0.001
r28d = row(cond="CB", reported="510"); r28d["_u"] = 0.001
conds, _ = judge([r28c, r28d], {row_id_of(r28c): ecd_summary(500.0, u=0.001),
                                row_id_of(r28d): ecd_summary(510.0, u=0.001)})
check("v55 tight u leaves the pair PASS",
      conds["P1/CA"]["status"] == "PASS" and conds["P1/CB"]["status"] == "PASS",
      str(conds))

# 29 — v57 gate-aware envelope (Codex r55 counterexample): grains sitting
# just above the 90 nm gate drop out at the lower admissible scale, so
# opposing per-condition errors reverse the trend although both joint
# perturbations and the fixed-population intervals preserve it
def _grains(spec):
    out = []
    for ecd, cnt in spec:
        out += [{"ecd_nm": ecd, "touches_border": False, "used": True}] * cnt
    return out
r29a = row(cond="CA", reported="130", precision="10"); r29a["_u"] = 0.01
r29b = row(cond="CB", reported="150", precision="10"); r29b["_u"] = 0.01
conds, _ = judge([r29a, r29b],
                 {row_id_of(r29a): ecd_summary(120.0, n=109, u=0.01,
                      grains=_grains([(90.5, 50), (145.0, 59)])),
                  row_id_of(r29b): ecd_summary(140.0, n=139, u=0.01,
                      grains=_grains([(90.5, 40), (160.0, 99)]))})
check("v57 gate-aware envelope caps the gate-jump reversal",
      conds["P1/CA"]["status"] == "INCONCLUSIVE"
      and conds["P1/CB"]["status"] == "INCONCLUSIVE"
      and "calibration_sensitive" in conds["P1/CA"]["codes"]
      and "calibration_sensitive" in conds["P1/CB"]["codes"], str(conds))

# 30 — an A2-capped partner is excluded from trend pairs: its reversal
# against a clean primary leaves the primary untouched (spec 4.3, the
# pair set is conditions holding stage-B candidates)
r30 = [row(cond="C1", reported="500"), row(cond="C2", reported="600")]
conds, _ = judge(r30, {row_id_of(r30[0]): ecd_summary(650.0),
                       row_id_of(r30[1]): ecd_summary(550.0)},
                 diagnostics={"P1/C1": {"cap": True}})
check("A2-capped partner cannot trend-fail a primary",
      conds["P1/C1"]["status"] == "INCONCLUSIVE"
      and "population_mismatch" in conds["P1/C1"]["codes"]
      and conds["P1/C2"]["status"] == "PASS"
      and "trend_reversed" not in conds["P1/C2"]["codes"], str(conds))

# 31 — v58: A2 caps are primary-only. A trend/record secondary with a
# coarse printed value ("500" at precision 100) still gets its trend
# evaluated (tie rule governs), while the same numbers as a primary cap.
s31a = row(cond="C1", role="secondary", reported="500", precision="100")
s31b = row(cond="C2", role="secondary", reported="900", precision="100")
conds, _ = judge([s31a, s31b], {row_id_of(s31a): ecd_summary(480.0),
                                row_id_of(s31b): ecd_summary(880.0)})
check("v58 secondary escapes the rounding cap into trend evaluation",
      conds["P1/C1"]["status"] == "PASS" and conds["P1/C2"]["status"] == "PASS"
      and "rounding_dominated_note" in conds["P1/C1"]["codes"], str(conds))
p31 = row(cond="C1", role="primary", reported="500", precision="100")
conds, _ = judge([p31], {row_id_of(p31): ecd_summary(480.0)})
check("v58 primary with the same numbers still caps",
      conds["P1/C1"]["status"] == "INCONCLUSIVE"
      and "rounding_dominated" in conds["P1/C1"]["codes"], str(conds))

# 32 — v59 exact pooled envelope: panel b has one grain straddling the
# gate, so its N varies 19-20 with scale. The loose independent-extrema
# bound for the pooled condition is [152.4, 177.6] and would flip
# against the partner (lo 174.3); the exact joint envelope
# [152.9, 171.5] preserves the reported order. (Panel a carries 11
# grains so every pooled branch stays at N >= 30: with 10, the pooled
# total would dip to 29 on one branch and the v66 B2 reportability
# rule would cap the condition before the trend property is tested.)
x32a = row(cond="C1", panel="a", reported="150", precision="10"); x32a["_u"] = 0.05
x32b = row(cond="C1", panel="b", reported="150", precision="10"); x32b["_u"] = 0.05
y32 = row(cond="C2", reported="210", precision="10"); y32["_u"] = 0.05
conds, _ = judge([x32a, x32b, y32],
                 {row_id_of(x32a): ecd_summary(100.0, n=11, u=0.05,
                      grains=_grains([(100.0, 11)])),
                  row_id_of(x32b): ecd_summary(194.55, n=20, u=0.05,
                      grains=_grains([(91.0, 1), (200.0, 19)])),
                  row_id_of(y32): ecd_summary(183.0, n=40, u=0.05)})
check("v59 exact pooled envelope does not manufacture a flip",
      conds["P1/C1"]["status"] == "PASS"
      and conds["P1/C2"]["status"] == "PASS", str(conds))

# 33 — v59 pooled vanish semantics: panel a (one 92 nm grain) can empty
# at an extreme scale, but panel b (three 200 nm grains) never does, so
# the pooled population never empties. The envelope must be the finite
# product range with can_vanish False -- a per-panel vanish pre-check
# once short-circuited this into a whole-condition vanish.
def _env_summ(ecd_list, u=0.05):
    return {"grains": [{"ecd_nm": e, "touches_border": False, "used": True}
                       for e in ecd_list],
            "config": {"d_expected_nm": 300}, "calibration": {"u": u}}
r33a = row(cond="C1", panel="a"); r33b = row(cond="C1", panel="b")
c33 = {"meta": r33a, "rows": [r33a, r33b]}
env33 = _condition_calibration_envelope(
    c33, {(row_id_of(r33a), "primary"): _env_summ([92.0]),
          (row_id_of(r33b), "primary"): _env_summ([200.0, 200.0, 200.0])})
check("v59 pooled envelope: one panel vanishing does not vanish the pool",
      env33 is not None and env33[2] is False
      and abs(env33[0] - 165.35714285714286) < 1e-6
      and abs(env33[1] - 210.52631578947367) < 1e-6, str(env33))

# 34 — v60 secondary record separation: both secondaries FAIL
# numerically (ratios 0.70) while their ordering conforms exactly --
# the record must carry both facts independently.
t34a = row(cond="C1", role="secondary", reported="400", precision="1")
t34b = row(cond="C2", role="secondary", reported="1300", precision="1")
conds, _ = judge([t34a, t34b], {row_id_of(t34a): ecd_summary(280.0),
                                row_id_of(t34b): ecd_summary(910.0)})
check("v60 secondary record separates numerical FAIL from trend conform",
      conds["P1/C1"]["status"] == "FAIL"
      and conds["P1/C1"].get("trend_conform") == "conform"
      and conds["P1/C2"]["status"] == "FAIL"
      and conds["P1/C2"].get("trend_conform") == "conform", str(conds))

# 35 — v60 envelope exactness flag: a pooled condition whose candidate
# product exceeds the budget falls back to the outer bound and must
# say so (exact False); the small case stays exact.
def _env_summ_u(ecd_list, u):
    return {"grains": [{"ecd_nm": e, "touches_border": False, "used": True}
                       for e in ecd_list],
            "config": {"d_expected_nm": 300}, "calibration": {"u": u}}
_many = [87.0 + 0.2 * i for i in range(30)]
r35 = [row(cond="C1", panel=pn) for pn in ("a", "b", "c")]
c35 = {"meta": r35[0], "rows": r35}
env35 = _condition_calibration_envelope(
    c35, {(row_id_of(r), "primary"): _env_summ_u(_many, 0.3) for r in r35})
check("v60 pooled fallback reports exact False",
      env35 is not None and len(env35) == 4 and env35[3] is False, str(env35))
check("v60 small pooled envelope reports exact True",
      len(env33) == 4 and env33[3] is True, str(env33))

# 36: v61 stage B2 -- the Codex r59 counterexample. Independent
# per-panel calibration errors move the pooled mean to ratio 1.217
# (outside the band) while the nominal interval, priors and both
# common-direction endpoints all stay inside; B2 must cap it.
_u59 = 4 * (2 ** 0.5) / 60
rows = []
for panel, pairs in (("a", [(97.0, 132), (173.0, 34)]),
                     ("b", [(95.0, 11), (202.0, 89)])):
    r = row(panel=panel, reported="161.75", precision="0.01")
    r["_u"] = _u59
    rows.append(r)
prim = {}
for r, pairs in zip(rows, ([(97.0, 132), (173.0, 34)],
                           [(95.0, 11), (202.0, 89)])):
    grains = [{"ecd_nm": e, "touches_border": False, "used": True}
              for e, k in pairs for _ in range(k)]
    mean = sum(e * k for e, k in pairs) / sum(k for _, k in pairs)
    prim[row_id_of(r)] = ecd_summary(mean, n=len(grains), grains=grains,
                                     u=_u59)
conds36, _ = judge(rows, prim)
c36 = conds36["P1/C1"]
check("36 stage B2 caps the independent-calibration escape",
      c36["status"] == "INCONCLUSIVE"
      and "calibration_sensitive" in c36["codes"],
      str(c36))

# 37: B2 control -- benign population far from the gate, envelope well
# inside the band: PASS stands
rows = [row(panel="a", reported="210"), row(panel="b", reported="210")]
for r in rows:
    r["_u"] = 0.01
prim = {}
for r, e in zip(rows, (200.0, 220.0)):
    grains = [{"ecd_nm": e, "touches_border": False, "used": True}] * 100
    prim[row_id_of(r)] = ecd_summary(e, n=100, grains=grains, u=0.01)
conds37, _ = judge(rows, prim)
c37 = conds37["P1/C1"]
check("37 stage B2 leaves an in-band envelope PASS",
      c37["status"] == "PASS", str(c37))

# 38: v62 B2 denominators -- the Codex r60 counterexample. The nominal
# interval is inside the band and envelope/printed = 1.19634 also
# passes, but against the reported interval's lower edge the envelope
# maximum is 586.21/485 = 1.20867: B2 must cap it.
_r38 = row(reported="490", precision="10")
_r38["_u"] = 0.01
_g38 = ([{"ecd_nm": 587.51, "touches_border": False, "used": True}] * 100
        + [{"ecd_nm": 90.2, "touches_border": False, "used": True}] * 3)
_m38 = (100 * 587.51 + 3 * 90.2) / 103
prim = {row_id_of(_r38): ecd_summary(_m38, n=103, grains=_g38, u=0.01)}
conds38, _ = judge([_r38], prim)
c38 = conds38["P1/C1"]
check("38 B2 uses the reported-interval denominators",
      c38["status"] == "INCONCLUSIVE"
      and "calibration_sensitive" in c38["codes"], str(c38))

# 39/40: FAIL-side B2 with the same denominators -- a FAIL whose
# envelope reaches the band only via the reported interval's edge is
# capped (39); with a farther reported value the FAIL stands (40)
def _case3940(reported):
    r = row(reported=reported, precision="10")
    r["_u"] = 0.01
    grains = ([{"ecd_nm": 372.0, "touches_border": False, "used": True}]
              * 100
              + [{"ecd_nm": 90.5, "touches_border": False,
                  "used": True}] * 3)
    mean = (100 * 372.0 + 3 * 90.5) / 103
    return [r], {row_id_of(r): ecd_summary(mean, n=103, grains=grains,
                                           u=0.01)}
rows39, prim39 = _case3940("465")
conds39, _ = judge(rows39, prim39)
check("39 FAIL-side B2 caps via the reported interval edge",
      conds39["P1/C1"]["status"] == "INCONCLUSIVE"
      and "calibration_sensitive" in conds39["P1/C1"]["codes"],
      str(conds39["P1/C1"]))
rows40, prim40 = _case3940("470")
conds40, _ = judge(rows40, prim40)
check("40 FAIL stands when the envelope cannot reach the band",
      conds40["P1/C1"]["status"] == "FAIL", str(conds40["P1/C1"]))

# 41: B2 must not crash on a missing precision (stage B guards with
# p or 0.0; B2 uses the same guard) -- benign in-band case stays PASS
rows = [row(panel="a", reported="210", precision=""),
        row(panel="b", reported="210", precision="")]
for r in rows:
    r["_u"] = 0.01
prim = {}
for r, e in zip(rows, (200.0, 220.0)):
    grains = [{"ecd_nm": e, "touches_border": False, "used": True}] * 100
    prim[row_id_of(r)] = ecd_summary(e, n=100, grains=grains, u=0.01)
conds41, _ = judge(rows, prim)
check("41 B2 tolerates a missing precision",
      conds41["P1/C1"]["status"] == "PASS", str(conds41["P1/C1"]))

# 42/43: the intercept fixed-population interval is an outer bound
# for multi-panel conditions (per-panel u pooled at the maximum) --
# a flip it shows is unresolved there (42), demonstrated for
# single-panel conditions (43) (spec 4.3, v63)
def _int_pair(panels_per_cond):
    rows = []
    prim = {}
    for cond, rep, val, us in (("C1", "100", 100.0, (0.001, 0.1)),
                               ("C2", "105", 104.0, (0.001, 0.001))):
        for i in range(panels_per_cond):
            r = row(cond=cond, panel=f"p{i}", statistic="intercept",
                    reported=rep, aggregation="multi_field_mean_of_means")
            r["_u"] = us[min(i, len(us) - 1)]
            rows.append(r)
            prim[row_id_of(r)] = lbar_summary(val)
    return rows, prim
rows42, prim42 = _int_pair(2)
conds42, _ = judge(rows42, prim42)
check("42 multi-panel intercept bound flip is unresolved",
      conds42["P1/C1"]["status"] == "INCONCLUSIVE"
      and "calibration_unresolved" in conds42["P1/C1"]["codes"]
      and "calibration_sensitive" not in conds42["P1/C1"]["codes"],
      str(conds42["P1/C1"]))
rows43 = []
prim43 = {}
for cond, rep, val in (("C1", "100", 100.0), ("C2", "105", 104.0)):
    r = row(cond=cond, panel="p0", statistic="intercept",
            reported=rep, aggregation="multi_field_mean_of_means")
    r["_u"] = 0.1 if cond == "C1" else 0.001
    rows43.append(r)
    prim43[row_id_of(r)] = lbar_summary(val)
conds43, _ = judge(rows43, prim43)
check("43 single-panel intercept interval flip is demonstrated",
      conds43["P1/C1"]["status"] == "INCONCLUSIVE"
      and "calibration_sensitive" in conds43["P1/C1"]["codes"],
      str(conds43["P1/C1"]))

# 44 — v65 B2 branch-awareness (Codex r63 counterexample): 270 grains
# at 90.1 nm + 30 at 200 nm (mean 101.09), reported 150.0 (p=0.1),
# u=0.10. Stage B interval [0.612, 0.749] is a definite FAIL. The
# attainable branches under calibration are [181.8, 199.8] (only the
# large grains survive the 90 nm gate) and [101.0, 112.3] (all 300) --
# NEITHER reaches the acceptance band [120, 180], so B2 must not
# rescue through the min-max hull [101.0, 199.8].
_g44 = ([{"ecd_nm": 90.1, "touches_border": False, "used": True}] * 270
        + [{"ecd_nm": 200.0, "touches_border": False, "used": True}] * 30)
_r44 = row(reported="150", precision="0.1")
_r44["_u"] = 0.10
conds, batch = judge([_r44], {row_id_of(_r44): ecd_summary(
    101.09, n=300, grains=_g44, u=0.10)})
check("44 B2 disjoint branches do not rescue a definite FAIL",
      conds["P1/C1"]["status"] == "FAIL", str(conds["P1/C1"]))

# 45 — v65 B2 rescue-positive control: same population, reported 190
# (stage B FAIL), but the large-grain branch [181.8, 199.8] DOES reach
# the band [152, 228] in ratio terms -> INCONCLUSIVE, demonstrated.
_r45 = row(reported="190", precision="0.1")
_r45["_u"] = 0.10
conds, batch = judge([_r45], {row_id_of(_r45): ecd_summary(
    101.09, n=300, grains=_g44, u=0.10)})
check("45 B2 attainable branch rescues to INCONCLUSIVE",
      conds["P1/C1"]["status"] == "INCONCLUSIVE"
      and "calibration_sensitive" in conds["P1/C1"]["codes"],
      str(conds["P1/C1"]))

# 46 — v65 B2 PASS-side: same population against reported 101 is a
# stage B PASS, but the large-grain branch sits at ratio ~1.8-2.0,
# far outside the band -> INCONCLUSIVE (calibration_sensitive).
_r46 = row(reported="101", precision="1")
_r46["_u"] = 0.10
conds, batch = judge([_r46], {row_id_of(_r46): ecd_summary(
    101.09, n=300, grains=_g44, u=0.10)})
check("46 B2 PASS candidate with out-of-band branch is inconclusive",
      conds["P1/C1"]["status"] == "INCONCLUSIVE"
      and "calibration_sensitive" in conds["P1/C1"]["codes"],
      str(conds["P1/C1"]))

# 47 — v65 B2 non-fire control: uniform 150 nm grains, u=0.10, single
# attainable branch well inside the band -> PASS stands.
_r47 = row(reported="150", precision="1")
_r47["_u"] = 0.10
conds, batch = judge([_r47], {row_id_of(_r47): ecd_summary(
    150.0, n=120, u=0.10)})
check("47 B2 single in-band branch leaves PASS standing",
      conds["P1/C1"]["status"] == "PASS", str(conds["P1/C1"]))

# 48 — v66 B2 reportability (Codex r64 counterexample): 29 grains at
# 90.1 nm + 1 at 200 nm, reported 180.0. Stage B FAILs; the branch
# that reaches the band has N=1, which has no reportable mean under
# section 2.3, so it must NOT rescue -> FAIL stands (v65 code rescued
# to INCONCLUSIVE).
_g48 = ([{"ecd_nm": 90.1, "touches_border": False, "used": True}] * 29
        + [{"ecd_nm": 200.0, "touches_border": False, "used": True}])
_r48 = row(reported="180", precision="0.1")
_r48["_u"] = 0.10
conds, batch = judge([_r48], {row_id_of(_r48): ecd_summary(
    93.7633, n=30, grains=_g48, u=0.10)})
check("48 B2 branch below reporting threshold does not rescue FAIL",
      conds["P1/C1"]["status"] == "FAIL", str(conds["P1/C1"]))

# 49 — v66 B2 PASS-side reportability: 29 grains at 200 nm + 2 at
# 90.1 nm, reported 193. Stage B PASSes and every branch mean stays
# in band, but the N=29 branch is below the reporting threshold --
# under that calibration the condition reports insufficient_grains,
# not a PASS -> INCONCLUSIVE (calibration_sensitive).
_g49 = ([{"ecd_nm": 200.0, "touches_border": False, "used": True}] * 29
        + [{"ecd_nm": 90.1, "touches_border": False, "used": True}] * 2)
_r49 = row(reported="193", precision="1")
_r49["_u"] = 0.10
conds, batch = judge([_r49], {row_id_of(_r49): ecd_summary(
    192.9097, n=31, grains=_g49, u=0.10)})
check("49 B2 PASS with unreportable branch is inconclusive",
      conds["P1/C1"]["status"] == "INCONCLUSIVE"
      and "calibration_sensitive" in conds["P1/C1"]["codes"],
      str(conds["P1/C1"]))

# 50 — v66 diagnostic failure caps a primary (Codex r64): the
# diagnostic run terminated without labels (a gate-dependent
# termination such as foreground_empty) while the primary produced
# a passing number.
# Null ratios must not leave the condition uncapped.
_r50 = row(reported="500")
conds, batch = judge([_r50], {row_id_of(_r50): ecd_summary(505.0)},
                     diagnostics={"P1/C1": {
                         "cap": False, "diagnostic_failed": True,
                         "diagnostic_failure_reasons": ["foreground_empty"]}})
check("50 failed diagnostic caps primary as population_mismatch",
      conds["P1/C1"]["status"] == "INCONCLUSIVE"
      and "population_mismatch" in conds["P1/C1"]["codes"],
      str(conds["P1/C1"]))

# 51 — v66 diagnostic failure on a secondary is a note, not a cap
# (the v58 secondaries rule applies to this cap too).
_r51 = row(role="secondary", reported="500")
conds, batch = judge([_r51], {row_id_of(_r51): ecd_summary(505.0)},
                     diagnostics={"P1/C1": {
                         "cap": False, "diagnostic_failed": True,
                         "diagnostic_failure_reasons": ["foreground_empty"]}})
check("51 failed diagnostic on secondary records a note only",
      conds["P1/C1"]["status"] == "PASS"
      and "population_mismatch_note" in conds["P1/C1"]["codes"],
      str(conds["P1/C1"]))

# 54 -- v69 B2 vanish on a FAIL candidate (Codex r66): 30 grains at
# 92 nm, reported 180.0, u=0.10. Stage B FAILs, but at scale 1/1.1
# every grain drops below the 90 nm gate -- the population the FAIL
# rests on can vanish inside the calibration envelope, so the spec's
# vanish rule (stated for candidates generally) makes it
# INCONCLUSIVE (calibration_sensitive), not FAIL.
_g54 = [{"ecd_nm": 92.0, "touches_border": False, "used": True}] * 30
_r54 = row(reported="180", precision="0.1")
_r54["_u"] = 0.10
conds, batch = judge([_r54], {row_id_of(_r54): ecd_summary(
    92.0, n=30, grains=_g54, u=0.10)})
check("54 B2 FAIL with vanishing population is inconclusive",
      conds["P1/C1"]["status"] == "INCONCLUSIVE"
      and "calibration_sensitive" in conds["P1/C1"]["codes"],
      str(conds["P1/C1"]))

# 55 -- v69 trend record (Codex r66): two secondaries whose reported
# values are TIED evaluate no ordering pair at all -- both records
# must be not_evaluated (the old rule reported conform merely
# because the series held two candidates).
_r55 = [row(cond="C1", reported="500", role="secondary"),
        row(cond="C2", reported="500", role="secondary")]
conds, batch = judge(_r55, {row_id_of(_r55[0]): ecd_summary(480.0),
                            row_id_of(_r55[1]): ecd_summary(520.0)})
check("55 tied secondaries have no trend evaluation",
      conds["P1/C1"]["trend_conform"] == "not_evaluated"
      and conds["P1/C2"]["trend_conform"] == "not_evaluated",
      str(conds))

# 56 -- v69 trend record, corrected at r67: a secondary whose
# ordering CONFORMS in every run but whose numerical CATEGORY flips
# in a variant (105 -> 150 against a reported 100, still below the
# partner's 210) keeps trend_conform=conform -- a category flip is
# not ordering evidence (spec 4.3). (The original r66-era version of
# this case used a variant of 700, which reverses the pair order and
# belongs to case 58.)
_r56 = [row(cond="C1", reported="100", role="secondary"),
        row(cond="C2", reported="200", role="secondary")]
_p56 = {row_id_of(_r56[0]): ecd_summary(105.0),
        row_id_of(_r56[1]): ecd_summary(210.0)}
_v56 = {(row_id_of(_r56[0]), "sensitivity_0.7"): ecd_summary(150.0)}
conds, batch = judge(_r56, _p56, variants=_v56)
check("56 category flip alone does not make a trend non_conform",
      conds["P1/C1"]["status"] == "INCONCLUSIVE"
      and "sensitivity_flip" in conds["P1/C1"]["codes"]
      and conds["P1/C1"]["trend_conform"] == "conform"
      and conds["P1/C2"]["trend_conform"] == "conform",
      str(conds))

# 58 -- v70 trend record (Codex r67): a variant run that REVERSES
# the pair order (105 -> 700 against the partner's 210) is ordering
# evidence -- both endpoints record non_conform even though the
# nominal ordering conforms.
_r58 = [row(cond="C1", reported="100", role="secondary"),
        row(cond="C2", reported="200", role="secondary")]
_p58 = {row_id_of(_r58[0]): ecd_summary(105.0),
        row_id_of(_r58[1]): ecd_summary(210.0)}
_v58 = {(row_id_of(_r58[0]), "perturb_plus"): ecd_summary(700.0)}
conds, batch = judge(_r58, _p58, variants=_v58)
check("58 variant order reversal marks both trends non_conform",
      conds["P1/C1"]["trend_conform"] == "non_conform"
      and conds["P1/C2"]["trend_conform"] == "non_conform",
      str(conds))

# 59 -- v70 B2 pooled empty-panel attainable state (Codex r67):
# panels A (30 @ 92 nm) and B (30 @ 200 nm), both u=0.10, reported
# 220. Nominal pooled mean 146 FAILs, but the attainable state
# "A empty, B nominal" pools to 200 (ratio 0.909, N=30) -- the FAIL
# must not stand.
_g59a = [{"ecd_nm": 92.0, "touches_border": False, "used": True}] * 30
_g59b = [{"ecd_nm": 200.0, "touches_border": False, "used": True}] * 30
_r59a = row(cond="C1", panel="a", reported="220", precision="1")
_r59b = row(cond="C1", panel="b", reported="220", precision="1")
_r59a["_u"] = 0.10
_r59b["_u"] = 0.10
conds, batch = judge([_r59a, _r59b],
                     {row_id_of(_r59a): ecd_summary(92.0, n=30, grains=_g59a, u=0.10),
                      row_id_of(_r59b): ecd_summary(200.0, n=30, grains=_g59b, u=0.10)})
check("59 pooled FAIL rescued by an attainable empty-panel state",
      conds["P1/C1"]["status"] == "INCONCLUSIVE",
      str(conds["P1/C1"]))

# 57 -- v69 trend record: an evaluated reversal marks both secondary
# endpoints non_conform.
_r57 = [row(cond="C1", reported="100", role="secondary"),
        row(cond="C2", reported="200", role="secondary")]
conds, batch = judge(_r57, {row_id_of(_r57[0]): ecd_summary(210.0),
                            row_id_of(_r57[1]): ecd_summary(105.0)})
check("57 evaluated reversal marks secondaries non_conform",
      conds["P1/C1"]["trend_conform"] == "non_conform"
      and conds["P1/C2"]["trend_conform"] == "non_conform",
      str(conds))


# 60 -- v71 pooled reportability (Codex r68): production summaries
# suppress a sub-30 panel block, but the panel statistic exists in
# the grain list -- two N=20 panels pool to a reportable N=40, while
# a single N=20 panel stays stage-A no_result.
def _suppressed_summary(mean, n, u=0.02):
    grains = [{"ecd_nm": mean, "touches_border": False, "used": True}] * n
    s = ecd_summary(mean, n=n, grains=grains, u=u)
    for pop in ("border_excluded", "border_included"):
        s["ecd"][pop] = {"status": "insufficient_grains", "mean": None,
                         "median": None, "sd": None, "N": n, "N_all": n}
    return s


_r60a = row(cond="CP", panel="a", reported="500", precision="1")
_r60b = row(cond="CP", panel="b", reported="500", precision="1")
conds, batch = judge([_r60a, _r60b],
                     {row_id_of(_r60a): _suppressed_summary(500.0, 20),
                      row_id_of(_r60b): _suppressed_summary(500.0, 20)})
check("60 pooled sub-floor panels report on the pooled total",
      conds["P1/CP"]["status"] == "PASS", str(conds["P1/CP"]))
_r60c = row(cond="CS", reported="500", precision="1")
conds, batch = judge([_r60c],
                     {row_id_of(_r60c): _suppressed_summary(500.0, 20)})
check("60 single sub-floor panel is stage-A no_result",
      conds["P1/CS"]["status"] == "INCONCLUSIVE"
      and "no_result" in conds["P1/CS"]["codes"], str(conds["P1/CS"]))


# 61 -- v72 variant reportability (Codex r69 CRITICAL): the 1.4x
# variant drops the small grain and falls to N=29 -- a variant that
# becomes no-result is flip evidence; its reconstructed mean (500)
# must not silently agree with the primary category.
_g61 = ([{"ecd_nm": 500.0, "touches_border": False, "used": True}] * 29
        + [{"ecd_nm": 100.0, "touches_border": False, "used": True}])
_s61 = ecd_summary(486.667, n=30, grains=_g61)
_s61v = ecd_summary(None, n=0, grains=_g61[:29])
_r61 = row(cond="CV", reported="486.7", precision="0.1")
conds, batch = judge([_r61], {row_id_of(_r61): _s61},
                     variants={(row_id_of(_r61), "sensitivity_1.4"): _s61v})
check("61 sub-floor variant is flip evidence, not agreement",
      conds["P1/CV"]["status"] == "INCONCLUSIVE"
      and "sensitivity_flip" in conds["P1/CV"]["codes"],
      str(conds["P1/CV"]))

# 62 -- v72 envelope breakpoint right side (Codex r69 CRITICAL):
# 30 grains at 500.000585 nm + 3 at 88.977545 nm below the 90 nm gate;
# just above their breakpoint the N=33 population (mean 467.95) is
# attainable and inside the band, so the FAIL candidate cannot stand
import math as _m62
_e_big = 2 * _m62.sqrt(196350 / _m62.pi)
_e_small = 2 * _m62.sqrt(6218 / _m62.pi)
_g62 = ([{"ecd_nm": _e_big, "touches_border": False, "used": True}] * 30
        + [{"ecd_nm": _e_small, "touches_border": False, "used": False}] * 3)
_s62 = ecd_summary(_e_big, n=30, grains=_g62, u=0.02)
_r62 = row(cond="CB", reported="392.0", precision="0.1")
conds, batch = judge([_r62], {row_id_of(_r62): _s62})
check("62 attainable branch above the breakpoint rescues the FAIL",
      conds["P1/CB"]["status"] == "INCONCLUSIVE"
      and "calibration_sensitive" in conds["P1/CB"]["codes"],
      str(conds["P1/CB"]))


# 63 -- v73 pooled fallback outer bound (Codex r70 CRITICAL): four
# pooled panels, combinations explode past the exact budget, and
# panel a (1000 grains at 92 nm) can vanish at its low scale while
# b-d shed their sub-gate grains, leaving a pooled 181.8 nm -- inside
# the band. The fallback must remain an outer bound over subset
# states, so the FAIL candidate cannot stand.
def _s63(mean, n, grains, u=0.10):
    blk = {"status": "ok", "mean": mean, "median": mean, "sd": 40.0, "N": n}
    return {"status": "ok",
            "ecd": {"border_excluded": blk, "border_included": blk},
            "lbar": {"status": "ok", "lbar_nm": 480.0, "segment_total": 120,
                     "line_length_total": 57600.0},
            "grains": grains, "config": {"d_expected_nm": 300},
            "calibration": {"u": u}}

def _g63(ecd, used=True):
    return {"ecd_nm": ecd, "touches_border": False, "used": used}

_small63 = [90.1 + 0.1 * k for k in range(60)]
_rows63, _sums63 = [], {}
for _panel, _grains, _mean, _n in (
        ("a", [_g63(92.0)] * 1000, 92.0, 1000),
        ("b", [_g63(200.0)] * 300 + [_g63(e) for e in _small63],
         65583.0 / 360.0, 360),
        ("c", [_g63(200.0)] * 300 + [_g63(e) for e in _small63],
         65583.0 / 360.0, 360),
        ("d", [_g63(200.0)] * 300 + [_g63(e) for e in _small63],
         65583.0 / 360.0, 360)):
    _r = row(cond="CB2", panel=_panel, reported="220.0", precision="0.1")
    _r["_u"] = 0.10
    _rows63.append(_r)
    _sums63[row_id_of(_r)] = _s63(_mean, _n, _grains)
conds, batch = judge(_rows63, _sums63)
check("63 pooled fallback keeps subset states attainable",
      conds["P1/CB2"]["status"] == "INCONCLUSIVE"
      and "calibration_unresolved" in conds["P1/CB2"]["codes"],
      str(conds["P1/CB2"]))

# 65 — v76 pooled zero-contribution panel (Codex r73): panel a holds
# 40 accepted grains at 500 nm; panel b is labelled but its gated
# population is empty. Pooled judging reports on the pooled total --
# the empty panel contributes zero objects, exactly as the
# calibration envelope treats it -- instead of ending the condition
# as a no-result.
z65a = row(cond="C1", panel="a")
z65b = row(cond="C1", panel="b")
conds, _ = judge([z65a, z65b],
                 {row_id_of(z65a): ecd_summary(500.0, n=40),
                  row_id_of(z65b): ecd_summary(None, n=0)})
check("v76 pooled empty panel contributes zero and the condition judges",
      conds["P1/C1"]["measured"] == 500.0
      and conds["P1/C1"]["status"] == "PASS", str(conds["P1/C1"]))

# 66 — v77 terminated panel != empty population (Codex r74 CRITICAL):
# a panel whose analysis terminated (top-level status is a no-result
# reason) ends the condition as INCONCLUSIVE/no_result under every
# aggregation -- the v76 zero-contribution rule covers only panels
# that ANALYZED with an empty gated population.
z66a = row(cond="C1", panel="a")
z66b = row(cond="C1", panel="b")
s66b = ecd_summary(None, n=0)
s66b["status"] = "no_grains_detected"
conds, _ = judge([z66a, z66b],
                 {row_id_of(z66a): ecd_summary(500.0, n=40),
                  row_id_of(z66b): s66b})
check("v77 terminated ECD panel ends the condition as no_result",
      conds["P1/C1"]["status"] == "INCONCLUSIVE"
      and "no_result" in conds["P1/C1"]["codes"], str(conds["P1/C1"]))
i66a = row(cond="C2", panel="a", statistic="intercept",
           population="all_labels")
i66b = row(cond="C2", panel="b", statistic="intercept",
           population="all_labels")
s66i = lbar_summary(None, segments=0, status="insufficient_intercepts")
s66i["status"] = "no_grains_detected"
conds, _ = judge([i66a, i66b],
                 {row_id_of(i66a): lbar_summary(480.0),
                  row_id_of(i66b): s66i})
check("v77 terminated intercept panel ends the condition as no_result",
      conds["P1/C2"]["status"] == "INCONCLUSIVE"
      and "no_result" in conds["P1/C2"]["codes"], str(conds["P1/C2"]))

# 67 — v77 envelope fallback with a zero-gated panel (Codex r74): the
# combination budget overflows (three populated panels with many gate
# breakpoints), one panel never passes the gate at any scale, and the
# fallback must return a finite outer bound instead of mixing None
# into min/max.
def _env_summ67(ecd_list, u=0.3):
    return {"grains": [{"ecd_nm": e, "touches_border": False,
                        "used": True} for e in ecd_list],
            "config": {"d_expected_nm": 300}, "calibration": {"u": u}}
_straddle = [87.0 + 0.2 * i for i in range(30)]
r67 = [row(cond="C1", panel=pn) for pn in ("a", "b", "c", "d")]
c67 = {"meta": r67[0], "rows": r67}
env67 = _condition_calibration_envelope(
    c67, {(row_id_of(r67[0]), "primary"): _env_summ67(_straddle),
          (row_id_of(r67[1]), "primary"): _env_summ67(_straddle),
          (row_id_of(r67[2]), "primary"): _env_summ67(_straddle),
          (row_id_of(r67[3]), "primary"): _env_summ67([10.0, 12.0])})
check("v77 envelope fallback tolerates a zero-gated panel",
      env67 is not None and env67[0] is not None
      and env67[1] is not None and env67[3] is False, str(env67))

# 68 — v78 'partial' is a completed analysis (Codex r75 CRITICAL,
# Kiro HIGH): the core returns status "partial" when any block is
# below its floor. Two individually sub-floor ECD panels (N=20 each,
# partial) pool to a reportable 40 and must judge; an intercept
# comparison whose ECD blocks are insufficient is still a completed
# run and judges on Lbar.
p68a = row(cond="C1", panel="a")
p68b = row(cond="C1", panel="b")
s68a = ecd_summary(500.0, n=20); s68a["status"] = "partial"
s68b = ecd_summary(500.0, n=20); s68b["status"] = "partial"
conds, _ = judge([p68a, p68b],
                 {row_id_of(p68a): s68a, row_id_of(p68b): s68b})
check("v78 partial panels pool and judge",
      conds["P1/C1"]["measured"] == 500.0
      and conds["P1/C1"]["status"] == "PASS", str(conds["P1/C1"]))
i68 = row(cond="C2", statistic="intercept", population="all_labels")
s68i = lbar_summary(480.0); s68i["status"] = "partial"
conds, _ = judge([i68], {row_id_of(i68): s68i})
check("v78 partial intercept run judges on Lbar",
      conds["P1/C2"]["status"] == "PASS", str(conds["P1/C2"]))

# 75 — v82 endpoint breakpoint (Codex r79 CRITICAL): five small grains
# enter the gate exactly at the upper admissible scale s_hi. The
# 60-grain branch must keep its supremum (about 222.2 nm), so the
# admissible reversal against C2 (214 nm) caps both conditions; with
# the endpoint probe missing, the branch collapsed to 212.1 nm and
# the pair passed.
_u75 = 0.099971608
_small75 = 90.0 / (1.0 / (1.0 - _u75))
_g75a = ([{"ecd_nm": 200.011855, "touches_border": False, "used": True}] * 60
         + [{"ecd_nm": _small75, "touches_border": False, "used": False}] * 5)
_g75b = [{"ecd_nm": 214.0, "touches_border": False, "used": True}] * 40
r75a = row(cond="C1", series="S1", reported="200", precision="1")
r75b = row(cond="C2", series="S1", reported="214", precision="1")
s75a = ecd_summary(200.011855, n=60, grains=_g75a, u=_u75)
s75b = ecd_summary(214.0, n=40, grains=_g75b, u=0.001)
conds, batch = judge([r75a, r75b],
                     {row_id_of(r75a): s75a, row_id_of(r75b): s75b})
check("v82 endpoint-breakpoint reversal caps both conditions",
      conds["P1/C1"]["status"] == "INCONCLUSIVE"
      and "calibration_sensitive" in conds["P1/C1"]["codes"]
      and conds["P1/C2"]["status"] == "INCONCLUSIVE"
      and batch["verdict"] != "PASS", str(conds))

print()
if FAILURES:
    print(f"{len(FAILURES)} JUDGE TEST(S) FAILED: {FAILURES}")
    sys.exit(1)
print("ALL JUDGE DECISION-TABLE TESTS PASSED")
