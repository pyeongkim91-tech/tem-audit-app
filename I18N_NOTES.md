# i18n implementation notes (v1.1.0, spec FEATURE_SPEC v132 §1)

Working notes for the §3 step-5 implementation. The spec is the
authority; this file records how its rules land on the current code
and the judgment calls made where the code predates the spec.

## Baseline state (2026-11-03)
- GUI strings are hardcoded Korean throughout (main_window,
  config_editor, audit_view, grain_view, results_view). Per §1.1
  they become English source strings; the ko catalog reproduces
  today's Korean UI.
- Window title is already "TEM Object Audit". Nav (QListWidget)
  items become the frozen English set Dataset / Run / Results /
  Audit / Grain; the ko catalog maps "Dataset" to "데이터셋 / 설정"
  so the current Korean label survives unchanged.
- Settings live in ai_audit.load_settings/save_settings (JSON via
  audit_app/__init__ paths). The `locale` key joins that dict;
  every writer must round-trip the whole dict (the §1.2 coexistence
  gate tests both write orders against the AI settings keys).

## Judgment calls (recorded, reversible by spec amendment)
1. QStatusBar.showMessage is used by main_window for template
   status messages, which §1.4's first bullet counts as a
   translation surface ("템플릿 상태 메시지"), although the sink
   registry enumeration does not name it. Treated as a translated
   sink; templates via trt(), data (paths) as %1 arguments.
2. FROZEN_METHOD_TEXT (config_editor) is app-authored prose shown
   in a read-only QPlainTextEdit. QPlainTextEdit is the raw-sink
   widget, but this content is chrome, not data: it becomes ONE
   translated template (multi-line literal in a trt() call). The
   lint carries a per-file exception entry with this reason.
3. Language combo items are self-names (English / 한국어 /
   简体中文 / 日本語) — proper nouns shown in their own script,
   never catalog keys. Lint exception with this reason.
4. Table header labels that are config-schema key names
   (dataset_name:, image_key, ...) stay as-is in the English source
   (they name data fields, and the ko catalog may gloss them);
   mixed labels are translated templates keeping the key name.
5. QFileDialog filter strings ("JSON (*.json)") are raw (they are
   match patterns with a display prefix); captions are translated
   per the registry (argument inspection, v66). Native dialogs
   remain OS-locale surfaces (§1.1).

## Error display
- grain_core.ERROR_CODES is the core registry (frozenset in
  grain_core). The GUI maps codes to templates in
  audit_app/error_text.py (code -> English template with %1 slots);
  every code must have a template in every locale catalog (gate).
  Unknown code at runtime = fail-closed hard error in the GUI with
  the code + origin logged (spec 1.4), never a generic fallback.

## Order of work
1. i18n.py foundation (done 2026-11-03) + run_app wiring + locale
   combo in ConfigEditor + round-trip tests. DONE.
2. Module sweeps: main_window -> config_editor -> results_view ->
   audit_view -> grain_view (+ ai_audit display strings). DONE
   2026-11-03.
3. AST lint (tests/test_i18n_lint.py) with the sink registry and
   per-file exception list. DONE 2026-11-03 (0 problems,
   mutation-verified).
4. Catalogs: extraction + ko/zh_CN/ja + lrelease; the
   zero-untranslated gate. DONE 2026-11-03 (289/289 each).
5. §6 i18n gates: locale round-trip + AI-settings coexistence,
   same-verdict smoke across locales.

## Implementation outcome (2026-11-03, VM side)
- Sweeps done for all five GUI modules + runner log lines.
  ai_audit's exception texts (API/CLI error details) were converted
  to English: they are data-class details that reach the UI only as
  template arguments, never as dialog bodies.
- Extraction is NOT pyside6-lupdate: it recognizes only tr()/
  translate() call names, while the codebase factory is trt().
  tools/extract_i18n.py AST-scans trt()/tr() literal calls
  (context = enclosing class) and regenerates the .ts files,
  preserving existing translations. Inventory: 289 messages,
  9 contexts. tools/fill_translations.py holds the translations
  (ko frozen-method text is recovered from git HEAD verbatim).
- Catalogs compiled: ko/zh_CN/ja each 289 finished, 0 unfinished;
  .qm 33-36 KB each (~106 KB total, inside the section 1 size
  expectation). Catalog gate lives in tests/test_i18n_units.py
  (coverage + placeholder parity + zero unfinished).
- Error frames: GrainView._error_frames() maps every
  grain_core.ERROR_CODES member to a trt() template with the core
  message as the %1 detail; the lint asserts exact coverage.
  Unknown code -> fail-closed box + stderr diagnostic (spec 1.4).
- ai_audit.save_settings now merges against the on-disk file:
  a key missing from the caller's dict keeps its disk value, so
  neither writer (AI panel, language combo) can erase the other's
  keys even with a stale in-memory dict. Both write orders pass
  the coexistence round-trip (tests/test_i18n_units.py).
- Lint (tests/test_i18n_lint.py): 0 problems on the swept tree;
  mutation-verified (injected Korean literal and f-string sink
  argument are both caught). Exceptions are exact-literal entries
  with reasons (schema labels, filters, stylesheets, file data,
  internal error details shown only as %1 data).
- Frozen build: release/packaging/tem-audit.spec now bundles
  audit_app/translations as data next to the package.
- Still open (needs a Qt-capable machine — the VM lacks libEGL):
  offscreen GUI smoke per locale (nav labels, tab titles, dialog
  rendering, placeholder-in-argument cases) and the full existing
  suites after the sweeps. Those run with the cross-PC phase on
  the Macs.

## Additional judgment calls
5. ReviewCard's title is the one rich-text surface: the template
   carries the <b> markup and the data arguments (image_key,
   condition) are HTML-escaped before substitution — the spec's
   "separately specified argument escaping" case.
6. QStatusBar.showMessage and QLabel instances that receive data
   arguments are set to PlainText where constructed (csv_info,
   preview, load_info, cli_status, ai_status, suggestion/state
   labels, grain stats label).
