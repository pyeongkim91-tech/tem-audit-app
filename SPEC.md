# SPEC — TEM Object Audit Desktop App (PySide6)

Goal: a desktop GUI that lets other researchers run the user's frozen TEM particle-size
analysis (vendor/tem_object_audit.py) end-to-end: configure a dataset, run the analyzer,
inspect results, and perform the Stage-4 audit — manually, or with AI assistance
(API key, or the user's locally logged-in AI CLI). The measurement method stays frozen:
the GUI never edits thresholds and never modifies vendor/tem_object_audit.py.

## Facts (verified from the analyzer source and RUNBOOK)
- Analyzer CLI: `python tem_object_audit.py --config C --dataset-root D --out O [--actions A] [--bootstrap N] [--seed S]`.
- Config JSON = dataset identity ONLY (template: vendor/config_TEMPLATE.json; worked example: vendor/config_20260723.json).
  Fields: dataset_name, instrument, conditions[] {prefix, code, label, color}, data_height_px,
  scale_bar_nm, bmp_shape, primary_magnification, expected_field_count,
  field_exclusions {image_key: reason}, representative_fields {code: image_key}, cross_magnification_pair.
- Dataset preconditions: fields named `<conditionPrefix>-<fieldNo>.bmp` + matching `.txt` JEOL
  sidecar with CM_MAG and CM_ACCEL_VOLT; each BMP has an embedded scale bar (bright horizontal run);
  analysis uses the rows above the annotation band (data_height_px).
- Run outputs under <out>/: 00_CONFIG_AND_MANIFEST/, 01_OBJECT_AUDIT/{qc_overlays, quadrants,
  risk_atlas, contact_sheets}, 02_RESULTS/{tables/*.csv, label_masks/*.npz}, 03_FIGURES/Figure_01..03.
- Audit write-back: `01_OBJECT_AUDIT/review_actions.csv`. The analyzer reads it with pandas and
  applies rows by (image_key, y, x): columns at least `image_key`, `action`, `y`, `x`, `reason`.
  action value `force_reject` sets acceptance override with the reason. Read the analyzer code
  (apply_actions / final pass, ~line 390-430 of vendor/tem_object_audit.py) and match the schema EXACTLY,
  including header. Re-running with `--actions <that csv>` produces the audited final numbers.
- Frozen segmentation (for the read-only method panel): gaussian σ=28 px background → otsu →
  hysteresis 0.84/1.05 → border removal → EDT peak_local_max (2.7 nm spacing, 1.2 nm core) →
  watershed (compactness 0.001). Gates: area ≥42 px, ECD 3.0-14.0 nm, circularity ≥0.58,
  solidity ≥0.84, local contrast ≥0.045, local SNR ≥1.15, not border-touching.
- Audit discriminator (RUNBOOK Stage 4): merged doublet = two bright cores or a visible neck-valley
  under one contour, AR ≳1.6, ECD ≳1.4× condition median → force_reject. Genuine single incl.
  cuboidal (uniform bright square, AR 1.1-1.4) → keep. Low circularity alone is NOT a reject.

## App structure (~/workspace/tem-audit-app/)
- `.venv/` with PySide6 + vendor requirements (numpy pandas scipy scikit-image matplotlib pillow).
- `run_app.py` entry point; package `audit_app/` with modules:
  - `main_window.py` — QMainWindow, left tab list: 데이터셋/설정, 실행, 결과, 감사, (AI 설정 inside 감사 or its own section).
  - `config_editor.py` — dataset root picker; load/save config JSON; conditions table editor;
    identity fields only; a read-only panel summarizing the frozen method (not editable, with a note why).
  - `runner.py` — QProcess wrapper: builds the analyzer command (using the venv python + vendor path),
    streams stdout/stderr into a log view, supports cancel, and "감사 반영 재실행" (--actions) mode.
  - `results_view.py` — QC overlay gallery (thumbnails from 01_OBJECT_AUDIT/qc_overlays, click = full view),
    CSV table viewer for 02_RESULTS/tables/*.csv, figure viewer for 03_FIGURES/*.png.
  - `audit_view.py` — the audit screen (see below).
  - `ai_audit.py` — AI clients: (a) OpenAI chat completions with data-URI image, (b) Anthropic messages
    with base64 image block, both via urllib, key from settings; (c) CLI mode: detect claude/codex via
    shutil.which, invoke with prompt + image path, parse verdict. All return {decision: keep|force_reject,
    reason: str}. Include a mock client for tests. Verdict parsing must be defensive (extract JSON from text).
  - `actions_io.py` — read/write review_actions.csv in the analyzer's exact schema.
- UI language: Korean labels, English technical terms. Window title: "TEM Object Audit".

## Audit screen requirements
- Load a completed run's output folder. Build review cards for the riskiest ACCEPTED objects:
  find the per-object table the analyzer writes (inspect outputs/code) for accepted objects with
  (image_key, y, x, ECD, aspect ratio, solidity, circularity); sort by risk (AR desc, solidity asc);
  show each card with a crop of the object (crop from the source BMP field using the object coordinates
  and the run's scale, or from the QC overlay if BMP access is impractical — document the choice).
- Mode selector: 수동 / AI 자동감사 (API) / AI 자동감사 (CLI 계정).
  - 수동: per card, 유지 / force_reject buttons + reason text field; progress (n reviewed / total).
  - AI (API): provider select (OpenAI/Anthropic), API key field (password echo; stored in a local
    settings JSON next to the app with a visible "로컬에만 저장" note), model field; "AI 감사 실행"
    fills each card with the AI verdict + reason as a SUGGESTION; a toggle "제안 자동 적용" decides
    whether suggestions are applied directly or await per-card confirmation.
  - AI (CLI): if claude and/or codex CLI is found on PATH, offer it; run the same discriminator prompt
    through it per object; same suggestion/confirm flow. If none found, disable with an explanation label.
- "review_actions.csv 저장" writes only force_reject rows (image_key, action, y, x, reason) to
  <out>/01_OBJECT_AUDIT/review_actions.csv; then "감사 반영 재실행" in the 실행 tab uses it.
- The AI prompt must encode the discriminator rules above verbatim in substance, and demand a
  JSON-only answer {"decision": "keep"|"force_reject", "reason": "..."}.

## Tests / verification (report honestly, no faking)
1. Offscreen smoke: QT_QPA_PLATFORM=offscreen, construct the main window, screenshot each tab to PNG.
2. Unit: actions_io round-trip — write a CSV, re-read it the way the analyzer does (pandas, same columns).
3. Unit: ai_audit mock — verdict parsing from a canned JSON-ish response.
4. End-to-end attempt: synthesize a minimal dataset (2 fields: BMPs with bright squares/circles on dark
   background + bright scale-bar run in the annotation band, .txt sidecars with CM_MAG equal to the
   config's primary_magnification, data_height_px set accordingly) and run the analyzer through runner.py
   headlessly. If the analyzer rejects the fixture, record the exact error in BUILD_REPORT.md and stop —
   do not patch the analyzer or fake outputs.

## Deliverables
- Working app code, requirements-gui.txt, README_APP.md (setup + run instructions, audit modes, integrity notes).
- BUILD_REPORT.md: implemented features, test results (with the actual outputs), known limitations, TODOs.
- Do NOT modify anything under vendor/. Do not commit or push anywhere.
