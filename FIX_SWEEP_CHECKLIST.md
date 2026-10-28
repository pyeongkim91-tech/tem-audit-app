# One-pass fix checklist (r115 onwards)

Rule (user, 2026-10-28): the review token budget is the bottleneck.
A fix pass must close the whole defect FAMILY at every call site, so
the confirmation round is a formality. Point fixes are prohibited:
for every finding, census the pattern across the codebase first,
fix all instances, and record the census in the commit message.

Recurring families (from rounds r91-r114) and their census patterns:

1. Unguarded reads — any `gc.file_sha256(` / `open(` / `os.path.getsize`
   in grain_cli.py / grain_view.py whose failure should be a problem
   or a sentinel, not an exception or a silent equality. Census:
   grep `file_sha256(` and check each site's error contract.
2. Exception escapes — every helper called from cmd_diagnose /
   cmd_batch / cmd_finalize must return problems, never raise
   TypeError / AttributeError / PermissionError / ValueError on
   malformed input (JSON docs, manifest members, CSV fields).
   Census: trace each cmd_* call graph for `.get(` derefs on
   unvalidated containers and arithmetic on unvalidated values.
3. Container shapes — before any `.get(` / indexing / iteration:
   isinstance checks for dict / list / str on manifest members AND
   their nested fields, loaded JSON documents, summary / grains
   records, ledger rows. Census: grep `manifest.get(`,
   `.get("...")` chains, `json.load` / `_load_json` results.
4. Sentinel collisions — None must not mean two things in one
   comparison (missing file vs unreadable vs JSON null vs absent
   field). Presence must be asserted before equality.
   Census: grep `!= ` / `== ` comparisons involving hash or
   document values that can be None.
5. Stale-output lifecycle — every command writing into an existing
   directory invalidates prior artifacts at its entry (before any
   fallible load), publishes atomically, and writes the certifying
   artifact last. Census: every `_write_json` / direct `open(...,
   "w")` writer and every cmd entry point.
6. Enforcement completeness — a frozen rule applies at EVERY
   instance: bindings (image / roi / calibration / second
   calibration), guarded hashes (registration, finalize, attempts,
   eligibility), direction and precision rules (all rows, both
   phases). Census: for each rule, list its enforcement sites from
   the spec text and diff against the code.
7. GUI state lifecycle — cached review state and display surfaces
   are invalidated together whenever the authenticating artifacts
   are. Census: every self.* field set by load_run / _run_analysis
   and every early return between invalidation and reload.
8. Error codes — every GrainError code raised exists in
   grain_core.ERROR_CODES. Census: grep `GrainError("` and diff
   against the registry.
9. Tests — behavioral, with the reviewer's exact payloads; a source
   tripwire is never the only coverage for a guard; vacuous checks
   (out-of-domain fixtures, wrong-reason assertions) are defects.
   New families get a regression case before the fix ships.

Pre-submission self-audit: run this census, run both suites and
the GUI E2E on both Macs, and only then spend a review round.
