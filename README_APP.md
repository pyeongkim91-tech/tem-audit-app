# TEM Object Audit — Desktop App

A PySide6 desktop GUI that lets other researchers run the frozen
`tem_object_audit` particle-size analysis end-to-end: configure a dataset,
run the analyzer, inspect results, and perform the Stage-4 visual audit —
manually, or with AI assistance (API key, or a locally logged-in AI CLI).

**The measurement method is frozen.** The app never modifies
`vendor/tem_object_audit.py` and never edits segmentation thresholds or
acceptance gates. It only collects dataset *identity*, runs the analyzer
as a subprocess, displays outputs, and writes the audit ledger
(`review_actions.csv`) in the analyzer's exact schema.

## Setup

```bash
cd tem-audit-app
python3 -m venv .venv
.venv/bin/pip install -r requirements-gui.txt
```

On Linux, Qt may also need system GL libraries (e.g. `libegl1`, `libgl1`,
`libxkbcommon0`) — install them with your OS package manager if the app
fails to start with a platform-plugin error.

## Run

```bash
.venv/bin/python run_app.py
```

## Workflow (tabs, left side)

1. **데이터셋 / 설정** — pick the dataset folder (the one containing the
   `STEM/` subfolder of `<prefix>-<field>.bmp` + `.txt` JEOL sidecars),
   then load an existing config JSON or start from the template and edit
   identity fields only: dataset name, instrument, conditions
   (prefix → code/label/color), `data_height_px`, `scale_bar_nm`,
   `primary_magnification`, `bmp_shape`, expected field count, field
   exclusions, representative fields, cross-magnification pair.
   The frozen method (segmentation chain + acceptance gates) is shown in
   a read-only panel, with the reason it cannot be edited.
   Save the config with "다른 이름으로 저장...".
2. **실행** — config / dataset / output folder (defaults are carried over
   from tab 1), bootstrap iterations and seed, then **분석 실행**. The
   analyzer runs as a subprocess; its output streams into the log and it
   can be cancelled. After the Stage-4 audit, tick
   **감사 반영 재실행 (--actions)** to re-run with the ledger applied.
3. **결과** — browse a run output folder: QC overlay gallery
   (`01_OBJECT_AUDIT/qc_overlays`), any result table
   (`02_RESULTS/tables/*.csv`, raw cell text), and figures
   (`03_FIGURES/*.png`).
4. **감사** — the Stage-4 audit screen (below).

## Stage-4 audit (감사 탭)

Loads the run's riskiest **accepted** objects from
`01_OBJECT_AUDIT/risk_atlas/accepted_object_risk_ranking.csv` (the
analyzer's own risk ranking; falls back to the accepted-particles table),
sorted by risk — aspect ratio descending, solidity ascending — and shows
one review card per object. Card crops are cut from the source BMP field
(manifest path) around the object centroid with a center crosshair and an
ECD circle; if the BMP is unreachable, the crop falls back to the run's
QC overlay, mirroring the analyzer's own risk-atlas crops.

Decide per object:

- **수동 (manual)** — 유지 (keep) / force_reject buttons + a reason field.
  Progress (reviewed / total, force_reject count) is shown at the bottom.
- **AI 자동감사 (API)** — provider (OpenAI / Anthropic), model, and API
  key. The key is stored **only** in a per-user settings file
  (QStandardPaths AppLocalDataLocation — e.g. `%LOCALAPPDATA%` on Windows,
  `~/Library/Application Support` on macOS) and sent only to the chosen
  provider. (A pre-1.0 `app_settings.json` next to the app is still read
  as a fallback until the first save migrates it.) Each unreviewed card
  gets an AI verdict + reason as a **suggestion**; with "제안 자동 적용"
  on, suggestions are applied directly, otherwise each card asks for
  per-card confirmation (제안 적용 / 무시).
- **AI 자동감사 (CLI 계정)** — if a `claude` or `codex` CLI is found on
  PATH (already installed and logged in with your own account), the same
  discriminator prompt is run through it — no API key needed. If no CLI
  is found, the mode is disabled with an explanation.

The AI prompt encodes the RUNBOOK Stage-4 discriminator verbatim in
substance (merged doublet = two bright cores / visible neck-valley,
AR ≳ 1.6, ECD ≳ 1.4× condition median; genuine cuboids are kept — low
circularity alone is not a reject) and demands a JSON-only verdict.

**review_actions.csv 저장** writes only the force_reject decisions
(columns `action,image_key,y,x,reason,review_actor` — the analyzer's
exact schema, targeting objects by centroid) to
`<out>/01_OBJECT_AUDIT/review_actions.csv`. Then re-run from the 실행 tab
with the ledger applied ("저장하고 실행 탭에서 감사 반영 재실행" does the
saving and pre-fills the run tab). Decisions already present in an
existing ledger are loaded back onto the cards when a run is opened.

## Integrity notes

- `vendor/` is read-only for this app: the analyzer, its README/RUNBOOK
  and the reference configs are byte-identical to the source pipeline.
- Same config + same ledger → identical numbers (the analyzer is
  deterministic given config + ledger; GUI runs use the same defaults,
  bootstrap 20000 / seed 20260723, unless changed in the 실행 tab).
- The GUI adds one cache of its own (object crops) under the OS cache
  directory; it never writes into the dataset folder, and the only file
  it writes into a run folder is `review_actions.csv`.
- API keys never leave this machine except to the provider you selected.

## Tests

```bash
.venv/bin/python tests/test_units.py          # ledger schema, verdict parsing, prompt, CLI detect
.venv/bin/python tests/make_fixture.py        # synthetic 4-field dataset
.venv/bin/python tests/run_e2e.py             # analyzer + ledger write-back loop on the fixture
QT_QPA_PLATFORM=offscreen .venv/bin/python tests/smoke_offscreen.py   # window + per-tab screenshots
```

See `BUILD_REPORT.md` for the verification results of this build.
