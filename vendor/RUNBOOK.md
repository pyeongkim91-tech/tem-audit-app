# TEM Object-Audited PSD — RUNBOOK (agent-executable SOP)

Benchmarked from the codex `OBJECT_AUDITED_PSD_v1` pipeline (2026-07-23 JEM-2100F
CsPbBr₃ run) and its independent review. Follow this end-to-end whenever asked to
"analyze this TEM dataset". The **integrity comes from the audit + review loop**
(Stages 4–6), not the segmentation alone — do not skip them.

Golden rule: **the measurement method is frozen.** Never tune thresholds to make a
result look better. Only the per-dataset *identity* (conditions, exclusions, scale,
magnification) changes, and it lives in a config JSON — never in the code.

---

## 0. Preconditions

- Raw fields are `<conditionPrefix>-<fieldNo>.bmp` (e.g. `2-5.bmp`) each with a
  matching `<...>.txt` JEOL sidecar containing `CM_MAG` (magnification) and
  `CM_ACCEL_VOLT`. Every BMP carries an embedded scale bar (bright horizontal run).
- Python env with: `numpy pandas scipy scikit-image matplotlib pillow` (see
  `requirements.txt`). On this machine use the scratchpad `pyscf_env`.
- A dataset config JSON. Copy `configs/_TEMPLATE.json`, fill identity fields only.

## 1. Inventory  (`Stage 1`, automatic)

`inventory()` walks the STEM folder, parses each `.txt`, records **SHA256 of every
BMP and TXT**, reads magnification, and splits fields into the **primary** set
(`CM_MAG == primary_magnification`) vs off-magnification cross-checks. Fields listed
in `field_exclusions` are kept but flagged `analysis_included = False`.
→ `00_CONFIG_AND_MANIFEST/image_manifest.csv`. Verify the SHA list; it is the
data-integrity anchor for the whole run.

## 2. Segmentation + acceptance  (`Stage 2`, automatic, FROZEN)

Per field, on the `data_height_px` rows above the annotation band:
1. background flatten (gaussian, σ=28 px) → normalize → `threshold_otsu`.
2. hysteresis foreground: low = 0.84·otsu, high = min(1.05·otsu, 0.98).
3. border-touching components removed at the marker stage.
4. EDT distance transform → `peak_local_max` markers, min spacing 2.7 nm, min core
   radius 1.2 nm; components with no peak are back-filled by their deepest point.
5. intensity+distance watershed (`elevation = -(0.62·smoothed + 0.38·distance_norm)`,
   compactness 0.001).
6. per-object measurement: ECD, feret, major/minor, aspect, solidity, circularity,
   and **local ring contrast/SNR** (object mean − background-ring mean).

**Acceptance filter (frozen — do not change):**

| gate | reject if |
|---|---|
| area | < 42 px |
| ECD | < 3.0 nm or > 14.0 nm |
| circularity | < 0.58 |
| solidity | < 0.84 |
| local contrast | < 0.045 |
| local SNR | < 1.15 |
| border | touches image edge |

## 3. Outputs  (`Stage 3`, automatic)

- `01_OBJECT_AUDIT/qc_overlays/<key>__QC.png` — green=accept, red=reject, N in title.
- `01_OBJECT_AUDIT/quadrants/` — 4 zoom crops per field for detail audit.
- `01_OBJECT_AUDIT/risk_atlas/<COND>__accepted_risk_atlas_p*.png` — the riskiest
  **accepted** objects (high aspect / low solidity / low circularity), cropped and
  marked. **This is the primary audit surface.**
- `01_OBJECT_AUDIT/contact_sheets/`, `02_RESULTS/tables/*.csv`,
  `02_RESULTS/label_masks/*.npz`, `03_FIGURES/Figure_01..03`.

## 4. AI self-visual-audit  (`Stage 4`, MANUAL — you do this)

codex closed the segmentation gap with a human visual audit; the current standard is
that **the agent performs it itself**. Watershed cannot always split two touching NCs
whose merged envelope is smooth enough to pass solidity/circularity — those become one
**oversized merged doublet**. Find and reject them:

1. Open every `risk_atlas` montage (all conditions) and read the flagged (orange `+`)
   object in each tile. Also scan the `qc_overlays` for dense fields.
2. For each, decide single vs merged using the **discriminator**:
   - genuine single (incl. **cuboidal**, low circ but uniform bright square, AR≈1.1–1.4)
     → keep. *Low circularity alone is NOT a reject — cuboids are real.*
   - **merged doublet** = two bright cores / a visible neck-valley under one contour,
     AR≳1.6, ECD ≳ 1.4× the condition median → `force_reject`.
3. Write each rejection to `01_OBJECT_AUDIT/review_actions.csv` with columns
   `action,image_key,y,x,reason,review_actor`, targeting the object by its centroid
   (`y`,`x` in pixels — read from the object's `centroid_y_px/centroid_x_px` in
   `02_RESULTS/tables/<key>__particles.csv`). Centroid targeting is label-stable.
4. Take as long as needed. Log what you inspected. Do **not** reject to hit a number.

## 5. Re-run with the audit ledger  (`Stage 5`)

Re-invoke the pipeline with `--actions review_actions.csv`. `apply_actions()` flips the
targeted objects to rejected, and every table / figure / overlay regenerates. This is a
minimal-touch pass — segmentation masks and raw data are untouched.

## 6. Independent review  (`Stage 6`, MANUAL — second pass, adversarial)

Treat the result as someone else's and try to break it:
- **Data integrity**: re-hash 2–3 BMPs; confirm they still match `image_manifest.csv`.
- **Ledger applied**: `review_actions.csv` has the intended rows; accepted N dropped by
  exactly that many; the rejected objects are gone from `accepted_particles_*`.
- **Numbers reproduce**: recompute per-condition mean ECD from the accepted table; it
  must equal the reported summary.
- **Robustness**: mean must be stable to shape filtering (drop AR>1.5 → Δmean ≤ ~0.25 nm).
  If dropping high-AR moves the mean a lot, segmentation is contaminating the estimate.
- **Visual QA** every figure (PNG @600 dpi and PDF): legend / labels / scale bar / axis
  range / no overlap; overlays reflect the rejections.
- Write the verdict to `REVIEW_of_<run>.md`: what is trustworthy, which specific objects
  are mis-measured, what the binding limitation is (often selection bias, not pixels).

## 7. Package  (`Stage 7`)

Standard tree the pipeline already writes:
`00_CONFIG_AND_MANIFEST/ 01_OBJECT_AUDIT/ 02_RESULTS/ 03_FIGURES/ 04_DOCUMENTATION/ 05_LOGS/`
Add `04_DOCUMENTATION/RESULTS_AND_DISCUSSION_KR.md`, `README_KR.md`,
`ANALYSIS_AND_QA_LOG_KR.md`. Keep only the **final** version of any data product
(supersede, don't accumulate old numbers).

---

## Command

```bash
python tem_object_audit.py \
  --config   configs/<dataset>.json \
  --dataset-root "/path/to/<...>/STEM_or_dataset_root" \
  --out      "/path/to/<dataset>_OBJECT_AUDITED_PSD_v1" \
  --actions  "<out>/01_OBJECT_AUDIT/review_actions.csv"   # after Stage 4
```

First run: omit `--actions` (an empty ledger is created). Do Stage 4, then re-run with
`--actions`. Reproduction check: same config + same ledger → identical numbers.

## Why each guard exists (lessons carried from the 2026-07-23 review)

- **Cuboidal ≠ merged.** L15/L20 low-circularity objects are genuine cubes; rejecting on
  circularity would delete real particles. Discriminate by cores/neck, not circ alone.
- **AR is not a clean error flag.** In contaminated fields, high-AR is dominated by small
  slivers, not big merges; the two nearly cancel, so the *mean* is robust even though a
  few individual objects are grossly mis-sized. Reject the individual doublets for a clean
  tail/CV, but expect the mean not to move.
- **The binding limitation is usually selection bias** (purification loss + contamination
  → many faint small particles rejected), not pixel error. Say so; recommend clean
  re-synthesis + low-density grids + higher-resolution re-check rather than re-measuring.
- **Never accumulate old numbers.** Supersede stale versions; archive only the final.
