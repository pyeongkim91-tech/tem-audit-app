# RELEASE_ANALYZER_NOTES — Windows-risk audit of vendor/tem_object_audit.py

Read-only audit performed 2026-10-23 for the Windows+macOS public release
(Paper 2 attachment). **The VM vendor copy was NOT modified** and stays
frozen (sha256 `0e618f268107da49188ee657b8aab0b02d33e958a0e2828ec587dfae12e0bdf5`).
Each item below gives the location, the failure mode on (Korean) Windows,
and a *minimal suggested patch for the release-repo copy only*. Line
numbers refer to the frozen 1,062-line file.

Severity: MEDIUM = a plausible user hits a broken run or broken output;
LOW = edge case, cosmetic, or future-only.

---

## 1. Config JSON: UTF-8 BOM from Windows editors crashes startup — MEDIUM

- **Location:** `load_config()`, line 60 —
  `json.loads(Path(path).read_text(encoding="utf-8"))`.
- **Failure mode:** a user who hand-edits the config JSON in Windows
  Notepad (older versions save "UTF-8" *with* a BOM) gets a file starting
  with U+FEFF. `json.loads` rejects it (`JSONDecodeError: Expecting
  value: line 1 column 1`) and the analyzer dies before doing anything.
  GUI-saved configs are BOM-free, so this only bites hand editors — a
  realistic release audience.
- **Minimal release patch:** `read_text(encoding="utf-8-sig")` (accepts
  both BOM and BOM-free UTF-8; identical parse otherwise).

## 2. Audit ledger read: Excel-saved cp949 ledger can crash the run — MEDIUM

- **Location:** `main()`, line 956 —
  `actions = pd.read_csv(actions_path).dropna(how="all")`.
- **Failure mode:** the natural way for a Windows user to inspect/edit
  `review_actions.csv` is Excel, which on a Korean-locale machine saves
  CSV as cp949. If any `reason` text is non-ASCII (e.g. a Korean reason),
  pandas' UTF-8 read raises `UnicodeDecodeError` and the run aborts.
  (It aborts early — the ledger is read before the per-field loop — and
  ASCII-only ledgers such as the GUI's own output are unaffected.)
- **Minimal release patch:** `pd.read_csv(actions_path, encoding="utf-8-sig")`
  fixes BOM; to also tolerate Excel/cp949 edits, wrap in a try/except
  `UnicodeDecodeError` and retry with `encoding="cp949"`. Document
  "edit the ledger as UTF-8" either way.

## 3. Output CSVs: Korean Excel garbles UTF-8 files without a BOM — MEDIUM

- **Location:** every `to_csv` without an `encoding` argument — lines
  952 (manifest), 959 (empty ledger), 978 (per-field particles), 988,
  990-991 (accepted), 995 (field summary), 997 (condition summary), 998
  (sensitivity), 1002-1003 (tests), 1005 (risk ranking).
- **Failure mode:** the files themselves are fine — pandas writes UTF-8
  by default for path targets on every OS. The failure is consumer-side:
  Excel on Korean Windows assumes cp949 for `.csv`, so any Korean text
  (e.g. a Korean `condition_label`) opens as mojibake. This is the
  single most likely "the tool is broken" report from a Korean Windows
  user.
- **Minimal release patch:** add `encoding="utf-8-sig"` to the `to_csv`
  calls. The BOM makes Excel detect UTF-8; pandas/Python readers accept
  `utf-8-sig` transparently, and the analyzer's own re-reads (item 2)
  keep working.

## 4. JEOL sidecar read: no encoding → locale-dependent decode — LOW

- **Location:** `read_metadata()`, line 142 —
  `path.read_text(errors="replace")`.
- **Failure mode:** without an explicit encoding, `read_text` uses the
  locale encoding — cp949 on Korean Windows, UTF-8 on macOS/Linux. In
  practice JEOL sidecars are ASCII (`$KEY value`, numeric values), which
  decodes identically everywhere, so parsing is safe today; only a
  hypothetical non-ASCII comment byte would be replaced differently per
  OS. Listed for completeness, not because a failure is expected.
- **Minimal release patch:** `path.read_text(encoding="utf-8", errors="replace")`.

## 5. Matplotlib fonts: Arial-first list, no CJK fallback — LOW (future)

- **Location:** `configure_plotting()`, lines 93-106 —
  `font.sans-serif: ["Arial", "DejaVu Sans"]`.
- **Assessment:** Arial ships with both Windows and macOS, and every
  string the figures currently render is ASCII (condition codes,
  numbers, axis labels), so output is identical cross-platform today.
  The risk is future-only: if a Korean condition *label* ever reaches a
  legend/annotation, CJK glyphs are missing from both listed fonts →
  tofu boxes + `findfont` warnings.
- **Minimal release patch (optional):** extend the list to
  `["Arial", "Malgun Gothic", "AppleGothic", "Noto Sans CJK KR", "DejaVu Sans"]`.

## 6. Windows long paths (MAX_PATH): deep output trees — LOW-MEDIUM

- **Location:** environmental; relevant code is the output tree
  (`ensure_dirs()`, lines 112-127) plus dataset paths stored in outputs.
- **Failure mode:** with long dataset folder names (Korean names count
  one char each, but lab paths are often deeply nested), a full path
  under `<out>/01_OBJECT_AUDIT/…` can exceed the legacy 260-character
  Windows limit when long-path support is off (OS `LongPathsEnabled`
  policy gates it even though the Python 3.12 installer is
  long-path-aware). Symptom: `OSError`/`FileNotFoundError` on mkdir or
  file write partway through a run.
- **Release handling:** no in-code fix is reliable from library code;
  document in the README: "on Windows, keep the `--out` folder path
  reasonably short (e.g. directly under a drive or home folder)".

## 7. File-discovery case sensitivity differs by OS — LOW

- **Location:** `inventory()`, lines 179-181 —
  `dataset_root / "STEM"` and `sorted(stem_dir.glob("*.bmp"), ...)`.
- **Failure mode:** NTFS lookups are effectively case-insensitive, so on
  Windows a folder named `stem` or files ending `.BMP` are found; on
  macOS/Linux (case-sensitive) the same dataset yields an empty
  inventory and a downstream expected-count error. Not a Windows
  breakage — a cross-OS inconsistency in what counts as a valid dataset.
- **Minimal release patch (optional):** match the STEM directory and the
  `.bmp`/`.BMP` extensions case-insensitively, or keep the strict
  convention (already prescribed by the RUNBOOK) and say so in the
  release README.

## 8. Inventory sort crashes on any stray BMP — not Windows-specific

- **Location:** `inventory()`, line 181 — the sort key
  `tuple(int(x) for x in p.stem.split("-"))` runs over *all* `*.bmp`
  files before the `\d+-\d+` regex filter inside the loop.
- **Failure mode:** one stray file (e.g. `scale.bmp` dropped into
  `STEM/`, plausible for Explorer users) raises `ValueError` and aborts
  the whole inventory, on every OS.
- **Minimal release patch (optional hardening):** filter by the regex
  first, then sort the survivors. Flagged here only because release
  users are more likely to keep extra files in dataset folders.

## 9. PIL contact-sheet/atlas font: `ImageFont.load_default()` — LOW (cosmetic)

- **Location:** lines 490 (`make_contact_sheet`) and 855
  (`make_risk_atlases`).
- **Assessment:** captions/titles are ASCII and render on all OSes, but
  the default bitmap font's size/rendering varies slightly by Pillow
  build, so contact sheets are not pixel-identical across platforms.
- **Minimal release patch (optional):** load a bundled TTF at a fixed
  size (e.g. DejaVu Sans, which ships with matplotlib) instead of
  `load_default()`.

## 10. Manifest stores absolute, machine-local paths — all OSes (documentation)

- **Location:** `inventory()`, line 197 — `"bmp_path": str(bmp.resolve())`.
- **Assessment:** `image_manifest.csv` therefore points at the dataset
  as it existed on the analysis machine. Moving an output tree to
  another machine/OS breaks those paths (the GUI's audit crops then
  fall back to the QC overlays). Not a Windows defect; worth one line
  in the release README ("manifest paths are machine-local").

## Checked and OK (no action)

- **`np.savez_compressed`** (lines 972-976): zip-of-`.npy` with fixed
  dtype endianness — portable. There is **no `np.load`** anywhere in the
  analyzer, so no `allow_pickle` concern.
- **Multiprocessing/threads:** none — no Windows spawn/fork pitfalls.
- **Path handling:** `pathlib` throughout; no string `"/"` joins found.
- **PIL/BMP:** `Image.open(...).convert("L"/"RGB")` is platform-neutral;
  8-bit JEOL BMPs decode identically on Windows/macOS/Linux.
- **Plotting backend:** no `plt.show()` — `savefig` only, so no
  interactive backend is required under a windowed (PyInstaller) host.
- **Console output:** the progress `print()` (lines ~980-984) interpolates
  only `image_key` (`\d+-\d+`) and condition codes — ASCII in practice,
  so a cp949 console/pipe code page cannot corrupt it. If a future
  config used Korean condition codes, `PYTHONUTF8=1` is the environment
  remedy (negligible).
- **Config write-back** (`run_parameters.json`, lines 1056-1058) already
  specifies `encoding="utf-8"`.
