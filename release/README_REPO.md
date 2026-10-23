# TEM Object Audit

Object-audited particle-size-distribution (PSD) analysis for TEM/STEM
images — a desktop app that pairs a **frozen** classical segmentation
pipeline with an explicit, per-object **visual audit stage**, so every
number it reports can be traced back to inspected evidence.

> Screenshot placeholder: `docs/screenshot_audit.png` (audit tab)

## What it is

The analyzer measures nanocrystal size distributions from JEOL STEM BMP
fields (scale bar recovered from each image; metadata from the JEOL
`.txt` sidecars). Segmentation is classical and fixed — Gaussian
background flattening → Otsu → hysteresis thresholding → EDT
peak/watershed — followed by explicit acceptance gates on every detected
object (area, equivalent diameter, circularity, solidity, local contrast,
local SNR, border contact). Because watershed segmentation can merge two
touching crystals into one oversized object, the riskiest accepted
objects are then reviewed in a **Stage-4 visual audit**: a human reviewer
— or, optionally, a vision AI — confirms each object as a genuine single
particle or rejects it as a merged doublet. Decisions are written to a
ledger (`review_actions.csv`) and the analyzer is re-run with that
ledger, producing the audited PSD, field-level statistics, and figures,
together with QC overlays, risk atlases, and a SHA-256 manifest.

## Install and run

### Windows

**Prebuilt (recommended):** download `TEMObjectAudit` (Windows) from the
GitHub Releases page, unzip, and run `TEMObjectAudit.exe`. No Python
installation is needed. User settings are stored under
`%LOCALAPPDATA%`, so the app also works from read-only install locations.

**From source:**

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-gui.txt
python run_app.py
```

### macOS

**Prebuilt:** download `TEMObjectAudit` (macOS) from the GitHub Releases
page, unzip, and open the app.

**From source:**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-gui.txt
python run_app.py
```

Python 3.12 is required for the from-source route. Datasets are folders
containing a `STEM` subfolder of `<prefix>-<field>.bmp` files with
matching JEOL `.txt` sidecars; a dataset is described by an
identity-only config JSON (template: `vendor/config_TEMPLATE.json`).

## Workflow

1. **데이터셋 / 설정 (Dataset / Config)** — point the app at a dataset
   folder and edit its identity config (conditions, magnification,
   scale, exclusions). Measurement parameters are *not* editable here.
2. **실행 (Run)** — run the analyzer; logs stream into the app.
3. **결과 (Results)** — browse QC overlays, result tables, and figures.
4. **감사 (Audit)** — review the riskiest accepted objects and save the
   ledger, then re-run with the ledger applied.

## Audit modes

- **Manual** — per-object keep / force_reject decisions with reasons.
- **AI via API key** — OpenAI or Anthropic vision models judge each
  object crop; verdicts arrive as suggestions (auto-apply is optional).
  The key is stored only in a per-user settings file on your machine.
- **AI via local CLI** — if a `claude` or `codex` CLI is installed and
  logged in on your machine, the audit runs through your own account —
  no API key needed. Verdicts use the same discriminator rules
  (two cores / neck → merged doublet; uniform cuboids are genuine).

In all modes only the decisions change; the measurement itself is never
re-tuned per dataset.

## Integrity note — the method is frozen

The measurement method (segmentation thresholds and acceptance gates) is
fixed in `vendor/tem_object_audit.py` and is identical for every dataset;
the GUI edits only dataset identity and cannot change a threshold.
Every run records its config, a SHA-256 image manifest, run parameters,
per-object measurements with rejection reasons, and the audit ledger, so
a reported distribution can be re-derived and inspected object by
object.

## Citation

This software accompanies the following paper — please cite it if you
use TEM Object Audit in published work:

> Kim, H. et al. *<Paper 2 title — placeholder>*. (manuscript in
> preparation / journal, year). DOI: <placeholder>

Archived releases are citable via Zenodo: DOI <placeholder>.
GitHub's "Cite this repository" button uses `CITATION.cff`.

## License

MIT — see `LICENSE`. Copyright (c) 2026 Hwapyeong Kim.
