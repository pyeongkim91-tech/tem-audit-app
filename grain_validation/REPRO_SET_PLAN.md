# Verdict reproduction set — build plan v2 (cross-PC gate, spec §6)

Status: PLAN v2 (2026-11-03), revised after an independent
plan review returned PLAN-NOT-READY (1 CRITICAL, 5 MAJOR,
6 MINOR — all adopted; reviewer citations spot-verified against
grain_cli.py before adoption). Frozen requirement: spec v132 §6
cross-PC bullet — the reproduction set is a NAMED, MANDATORY
part of the cross-PC gate; without it the gate cannot pass.
Per-case status/code/verdict must match EXACTLY on all three
PCs (Mac mini, MacBook Pro, LG Gram). Under the 2026-10-28 cap
disposition this set is also the arbiter of the residual risk
in the v129-v132 input-preservation changes.

## Identity model
Each PC builds its OWN synthetic package (packages are not
byte-identical across PCs: TSA tokens and git hashes differ).
What must match exactly: per-case outcome (finalize status,
the full ordered refusals list for refusal cases,
per-condition verdicts, batch verdict) and the
platform-neutral identity layer (core hash, config hash,
env-lock package set). Numeric fields follow the §6 symmetric
relative-difference rule (≤ 0.001) where both sides exist.
A refusal verdict record is {"status": "DEVELOPMENT",
"verdict": null, "refusals": [...]} — it carries NO conditions
or batch fields; the runner maps them to null and compares the
refusals list as a whole, order included. Several cases fire
MORE THAN ONE refusal string; the expected list per case is
pinned from the VM reference run and then required to match
exactly on the other PCs.

## Stage flow (as the code actually requires it)
1. attempts --init: create the attempts log at its DEFAULT
   path — the SIBLING of the package dir
   (attempts_log_path: dirname(pkg)/attempts.jsonl; spec §4.2
   fixes the log OUTSIDE the package directory). The log's
   first entry is the lineage head carrying the
   previous_batch / previous_results_commit keys. diagnose
   auto-appends from here on.
2. Preliminary registration = TWO commits: a content commit,
   then a record commit that adds only the preliminary_commit
   field. Push both to the remote.
3. diagnose (on the preliminary).
4. Closing commit: byte-identical to the preliminary except
   the enumerated transitions (incl. the manifest bindings of
   step 6). Push.
5. Registration attestation issuance: attestation file + TSA
   token binding the registration (closing) commit and the
   registration index. WITHOUT this, batch itself refuses
   ("registration attestation does not name a
   registration_commit", grain_cli.py:3530).
6. Manifest bindings that must exist by closing (diagnose,
   batch and finalize all check them): core_set_hash,
   config_set, attempts_log_sha256, lock.installed_manifests
   (per-platform-tag installed-file manifests — ALL THREE tags,
   mini/MacBook/Gram, produced during each leg's provisioning
   and bound before closing), g1_report binding per platform,
   remote_url + remote_host, TSA pin (pinned file's FIRST
   certificate fingerprint; FreeTSA signer 32e841a9... from the
   batch-1 record).
7. Package contents: candidate register CSV (source column;
   register ↔ inventory ↔ registration join enforced),
   condition_inventory.csv, preliminary + closing forms of
   registration_index.json, registration CSV whose primary
   rows each carry exactly one DOI (10. prefix).
8. batch: runs the 5 RUN_KINDS per row (primary,
   sensitivity_0.7, sensitivity_1.4, perturb_plus,
   perturb_minus; grain_cli.py:3029).
9. Results commit (descendant of the registration commit) +
   push; results attestation issuance (attestation + token
   binding the results commit and results manifest).
10. finalize: checks ancestry, remote reachability of the
    results commit, both attestations, and TOKEN ORDERING —
    the pair is the REGISTRATION token vs the RESULTS token
    ("registration must precede results", RFC 3161 2.4.2,
    grain_cli.py:5375-5377; token_order_established at :1213).
    There is NO token on the preliminary. The verdict is
    computed from finalize's own re-execution, never from the
    submitted summaries.

## Panels and the happy-path determinism rule (review M4)
- Panels come from ONE reference fixture set (the mini's G1
  fixture output, baseline-pinned bytes), distributed
  byte-identically to all three PCs; per-file hashes are
  verified against the baseline artifact entries before
  registration. (Per-PC separately generated fixtures do NOT
  establish input identity — §6.)
- The verdict is computed from re-executed values, so a PASS
  must be engineered, not hoped for. Recipe: measure the
  chosen panels once with the frozen pipeline (reference
  measurement at build time; the panels are synthetic
  fixtures, so this is not literature peeking) and register
  those measured values as the papers' reported values m,
  with the reported uncertainty u and precision p chosen so
  the comparison interval I sits strictly inside [0.80, 1.20]
  with margin well above the cross-PC drift bound. Register a
  multi-condition series whose measured values are strictly
  monotonic with gaps far above rounding, giving an evaluable
  non-tied trend pair.
- The VM reference run must show the sensitivity kinds
  (gate ×0.7 / ×1.4) and perturb kinds do NOT flip any
  primary verdict; if they do, choose different panels before
  any leg runs. Registered values are then FIXED constants of
  the recipe, identical on all PCs.

## Cases (frozen v71 enumeration, §6)
(a) Happy path ×1: the full stage flow above issues a
    confirmatory verdict record (batch PASS, status
    confirmatory).
(b) Refusals ×7 — each refused by finalize. Defect timing
    matters: batch ALSO checks the attestation and the
    register, so defects for (b)1 and (b)5 are introduced
    AFTER batch completes, immediately before finalize;
    (b)6 likewise. Pinned constructions:
    1. registration attestation absent → delete the
       registration attestation after batch.
    2. preliminary→closing transition violation → closing
       bytes differ beyond the enumerated transitions
       (fires at _closing_transition_problems).
    3. remote unreachable → after the results push, make the
       remote genuinely unreachable (rename the bare repo on
       the remote host). Co-fires the attempts-log
       reachability refusal; expected list pinned from the
       reference run.
    4. attempts log diverges from its closing binding → after
       closing, append to the log WITHOUT committing: the
       prefix rule alone ACCEPTS appends; what fires is the
       closing manifest's attempts_log_sha256 binding and the
       committed-bytes equality (grain_cli.py:571-575,
       979-1000).
    5. candidate register missing → remove the register file
       after batch ("candidate register missing from the
       registration package").
    6. summary vs re-execution mismatch → alter a stored run
       summary AND update the results manifest hash AND
       re-commit the results, so the hash/tree screens pass
       and the re-execution mismatch itself ("re-executed
       labels differ" family) is what fires.
    7. token ordering not established → present a
       registration token re-issued AFTER the results token
       (same attestation fields), so "registration must
       precede results" fails.
(c) Row deviation ×1: one registered image's bytes change
    after closing → that condition is recorded as a deviation
    (image_changed) and ends INCONCLUSIVE at stage C; all
    other conditions verdict normally; the EXPECTED BATCH
    VERDICT IS INCONCLUSIVE (batch PASS requires every
    primary to PASS).

## Tier-2 assigned behaviors (same harness, CLI-level)
Recorded in spec change notes as assigned to this set:
- finalize index/diagnostics guards (v105, v107), results
  manifest/summary guards (v108);
- replay/batch behaviors (v112); finalize repo-refusal
  (v116); diagnose start-entry ordering (v121); finalize
  initial-load boundary (v123); finalize outer boundary
  (v124);
- input preservation (v129-v132): analyze-path alias refusal
  (input_output_alias), batch stale-output overlap refusal,
  case-aliased cleanup refusal, per-variant freeze check
  (registered_input_changed).
GUI-side assigned behaviors (v126-v128 save paths, v130 GUI
alias) stay with the GUI E2E line, not this set.

## Per-PC provisioning + run/compare procedure
Provisioning checks per leg, BEFORE any registration:
1. Impl tree at the frozen commit; baseline tracked+clean.
2. OpenSSL 3.x on PATH (RFC 3161 verification; Gram
   availability UNVERIFIED — check first).
3. ssh hygiene: `ssh -G <remote host>` must show NO proxy
   routing and an effective endpoint that is not the executor
   itself — finalize/batch refuse proxied or self-resolving
   remotes (grain_cli.py:373-380, checked by all three
   commands).
4. git remote configured with the EXACT manifest remote_url,
   and a successful fetch from it demonstrated (reachability
   is judged against that exact URL). NOTE: the executor-side
   mini→MacBook fetch path has never been verified in the
   batch-1/2 work (only VM→MacBook bundle transfer and
   MacBook-local refs) — verify it in provisioning.
5. Produce this leg's installed-file manifest for
   lock.installed_manifests (step 6 above).
Run: the set runner emits one JSON report per PC
{case → status, refusals list, per-condition verdicts, batch
verdict, neutral identity hashes}. Compare across the three
reports: exact for status/refusals/verdicts; ≤0.001 symmetric
relative difference for numerics. Any mismatch = gate
failure, investigated as a defect, not waived.

## Open infrastructure questions (resolve before the runs)
- Remote host per leg: the remote sits on a DIFFERENT host
  than the executor. Batch-1/2 used the MacBook bare repo
  with the mini as executor. The MacBook leg therefore needs
  a bare repo on the mini (or Gram); the Gram leg can use the
  MacBook remote if Gram→MacBook git transport works
  (UNVERIFIED).
- Gram provisioning: impl tree + venv + committed baseline
  do not exist there yet (only the 2026-10-23 app test copy);
  the G1 bootstrap discipline applies; its platform tag for
  installed_manifests must be produced there.
- TSA: FreeTSA is a live external service; each leg mints
  real tokens at build time. If freetsa.org is unreachable
  from a leg, that leg cannot run the happy path — record,
  do not fake.

## Current blocker (2026-11-03)
All three SSH wrapper routes (mm / mb / gram) fail through
the tunnel relay ("Connection closed by UNKNOWN port 65535")
— a shared-path failure, also seen earlier today for mb.
VM-side harness construction proceeds; the three legs wait
for the tunnel to return. (The paired MacBook Air device
channel works and is user-approved as a text-file mirror
fallback, but the impl legs need SSH.)

## Addendum (2026-11-03, build session)
- TSA chain re-verified end-to-end on the VM with the CLI's own
  verifier (helper: grain_validation/repro_tsa.py; bundle asset:
  grain_validation/repro_assets/tsa_pin_bundle.pem): root fp
  a6379e7c..., signer fp 32e841a9... (pin = first cert), token
  verifies, ordering flag True, accuracy unspecified.
- REMOTE RESOLUTION: the declared remote cannot be a local path
  or same-host URL (refused by remote_host_problem by design),
  and the VM's ssh route to the MacBook runs through a
  ProxyCommand relay, which the same check refuses ("remote ssh
  config routes through a proxy"). The designated remote for
  ALL legs and the VM reference run is therefore a private
  GitHub repo over https (host github.com; no ssh-config
  involvement; fetch-based reachability works identically from
  every machine). Creating that repo is a USER action (repo
  creation is never auto-started); until it exists, the happy
  path cannot be exercised anywhere. The harness takes
  remote_url/remote_host as parameters either way.
