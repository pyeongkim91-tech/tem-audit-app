# tem_object_audit

Reproducible, integrity-grade TEM particle-size-distribution (PSD) analysis for
STEM/TEM nanocrystal fields. Benchmarked from the codex `OBJECT_AUDITED_PSD_v1`
pipeline (2026-07-23 JEM-2100F CsPbBr₃) and its independent review.

**What it is:** one analyzer (`tem_object_audit.py`, frozen measurement method) +
a per-dataset identity config (`configs/*.json`) + a mandatory audit/review workflow
(`RUNBOOK.md`). Same config + same audit ledger → identical numbers, every time.

## Use

1. Read **`RUNBOOK.md`** first — the method's integrity is the Stage 4–6 audit loop.
2. Copy `configs/_TEMPLATE.json` → `configs/<dataset>.json`, fill in identity only
   (conditions, exclusions, scale bar, magnification). Do **not** edit thresholds.
3. First pass (creates outputs + empty ledger):
   ```bash
   python tem_object_audit.py --config configs/<dataset>.json \
     --dataset-root "<STEM folder>" --out "<dataset>_OBJECT_AUDITED_PSD_v1"
   ```
4. Do the **AI self-visual-audit** (Stage 4): inspect `01_OBJECT_AUDIT/risk_atlas/*`,
   force_reject merged doublets into `01_OBJECT_AUDIT/review_actions.csv`.
5. Re-run with `--actions <out>/01_OBJECT_AUDIT/review_actions.csv`.
6. Do the **independent review** (Stage 6): verify SHA integrity, reproduce means,
   robustness, visual-QA figures; write `REVIEW_of_<run>.md`.

## Files

| path | role |
|---|---|
| `tem_object_audit.py` | analyzer — FROZEN method, config-driven identity |
| `RUNBOOK.md` | the SOP to follow end-to-end (read this) |
| `configs/_TEMPLATE.json` | copy per dataset |
| `configs/20260723_JEM2100F.json` | worked example (the benchmark dataset) |
| `requirements.txt` | python deps |

## The frozen method (never tune per-dataset)

background σ=28 px → otsu → hysteresis (0.84·otsu / 1.05·otsu) → border removal →
EDT `peak_local_max` (2.7 nm spacing, 1.2 nm core) → intensity+distance watershed
(compactness 0.001). Accept iff area≥42 px, 3.0≤ECD≤14.0 nm, circularity≥0.58,
solidity≥0.84, local-contrast≥0.045, local-SNR≥1.15, not border-touching.

Provenance: every BMP/TXT is SHA256-logged in the manifest; raw data and segmentation
masks are never modified by the audit — only object accept/reject flags change.
