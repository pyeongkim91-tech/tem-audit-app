# Batch 2 design — new acquisition strategy for literature validation

Drafted 2026-11-03. Status: DESIGN, awaiting user approval of scope
(especially §6, author contact). Nothing in this document relaxes any
criterion frozen in the spec: the estimator compatibility table (§4.1),
the verdict procedure (§4.3), and the closure predicate are carried
over unchanged. What changes is only WHERE candidates come from and
WHAT counts as method evidence.

## 1. Relation to batch 1
Batch 1 never created a preliminary registration, so there is nothing
to abandon in the attempts accounting; batch 2 starts as a fresh
lineage (genesis). Batch 1's records (LITERATURE_CANDIDATES.md,
METHODS_CHECK_batch1.md, EXPANSION_CANDIDATE_REGISTER.md,
RERUN_SCREENING_batch1.md) are background evidence, cited but not
incorporated as batch-2 inclusion evidence. Batch 2 gets its own
protocol-freeze commit → search → preliminary registration sequence,
identical in structure to batch 1.

## 2. Why batch 1 failed — failure taxonomy (21 full-text methods checks)
1. **Estimator never stated** (majority): HGB, AIP Adv. 2022, RSC spray
   2015, EES nanogel, EPJ PV 2024, ammonia-borane, PeLET, Slimani 2024.
   The paper reports numbers but nowhere says how they were obtained.
2. **Right family, unconfirmable convention**: ACS AEM 2025 (names
   ASTM-E112 intercept; SI contains no procedure), PZT irradiation
   (ImageJ particle area, but area convention unstated, values are
   set-level aggregates, set A fails coverage).
3. **Documented but incompatible**: JMCC 2025 (boundary-intersection
   counting on 20 random lines), SCPA (no test lines in Fig. S1,
   sampling undocumented), Molecules CsPbI2Br (Feret-mean), JPCL 2025
   (lateral dimensions, SI silent).
Conclusion: general web search over journal full texts is an
exhausted acquisition channel for this estimand pair. The binding
constraint is the field's reporting practice, not search effort.

## 3. Frozen (unchanged from batch 1)
- Estimator compatibility table and area-convention condition (§4.1).
- Closure predicate: ≥2 primary papers, ≥3 primary conditions, ≥1
  multi-condition primary series with an evaluable non-tied trend
  pair, ≥1 ECD primary condition AND ≥1 intercept primary condition.
- Two-phase registration, diagnostics, attempts log, TSA anchoring,
  verdict solely by batch finalize (§4.2-§4.4).
- Pre-exclusions (ECD reported < 90 nm or > 2 µm, scale bar < 30 px,
  §2.1 eligibility), full-condition registration completeness.

## 4. New acquisition strategies
### Strategy A (primary) — papers with public analysis artifacts
Target papers that deposit, in a public repository (Zenodo, Figshare,
OSF, GitHub, journal data package): the source SEM images AND the
analysis outputs (per-grain area tables / ImageJ Results / analysis
scripts). The estimator is then confirmed from the artifacts
themselves, not from prose. Requirements for primary inclusion:
- artifacts are openly downloadable and hashable at registration;
- the deposited per-grain data or script determines the estimator
  unambiguously (area column → ECD; line/segment records → intercept);
- printed values in the paper match the deposited data's aggregates
  (recompute at methods-check time; mismatch → exclude with reason);
- figure panels used for measurement are the deposited source images
  or byte-identical to the published figure panels.

### Strategy B (secondary) — author clarification for near-misses
Only for batch-1 near-misses where the values and estimator family
are already right and a specific documentable fact is missing:
- ACS AEM 2025: the intercept procedure (line count, directions,
  placement, endpoint rule) — values already printed per condition.
- HGB 2023: the estimator behind the published histograms.
- AIP Adv. 2022: the estimator behind Table I.
Rules: the author's reply is evidence only if the full reply text is
filed in the registration package with sender and date; the confirmed
procedure sentence is quoted in the register exactly as batch-1
quotes were. No reply within the waiting window (§6) → the batch-1
disposition stands. A reply that contradicts the frozen estimand
(e.g. reveals boundary-intersection counting) → exclude, recorded.

### Strategy C (exploratory) — method-reporting venues
Search restricted to venues whose editorial format forces method
detail: data/methods journals (Scientific Data, Data in Brief,
MethodsX), microscopy journals, and journals with enforced data
availability + methods checklists. Same screening and methods-check
rules; this is a source-order addition, not a criteria change.

## 5. Evidence grades (new; recorded per condition in the register)
- E1: published text (main/SI) states the estimator — batch-1 standard.
- E2: public analysis artifacts determine the estimator (§4A checks).
- E3: author reply on file (§4B rules).
Grades never change the compatibility decision, only its provenance;
the validation report lists the grade of every primary condition.
A batch whose primaries are all E3 is reported as such.

## 6. Author-contact operations (needs explicit user approval)
- Targets: corresponding authors of the three §4B papers only.
- One short email per paper: who we are (SNU PNEL), what we are
  validating and why, the single specific question (procedure
  details), and a statement that the reply may be quoted in a
  methods-validation report. Draft text is approved by the user
  before any send; sending is done by the user or explicitly
  approved per message.
- Waiting window: 3 weeks from send, one reminder at 2 weeks.
- Replies are filed verbatim (headers included) in the batch-2
  evidence folder; no reply is paraphrased into evidence.

## 7. Search protocol (to be frozen verbatim before execution)
- Sources in order: (1) repository search — Zenodo, Figshare, OSF,
  GitHub code/data search; (2) Crossref/OpenAlex with data-availability
  terms; (3) venue-restricted web search for Strategy C.
- Query families: perovskite film + grain size + {dataset, "data
  availability", "ImageJ" results, "Analyze Particles" data, zenodo,
  figshare} and intercept variants. Exact strings are written into
  the batch-2 protocol document at freeze time, not here.
- Screening in returned order; every screened candidate enters the
  batch-2 candidate register with include/exclude reason (method
  evidence only), same as batch 1.
- Budget: 25 full-text/artifact methods checks. Stop when the closure
  predicate is met pool-side, or the budget is exhausted → record
  the shortfall; no criterion is relaxed.

## 8. Honest outlook
Strategy A depends on a small population: perovskite papers that
deposit per-grain data exist but are rare. Strategy B depends on
author goodwill; realistic reply rates are low, and a reply can also
confirm incompatibility. This design is the strongest acquisition
plan available without touching the criteria, but it may still end
with zero primaries. That outcome, if it comes, is recorded the same
way batch 1's was. A different fallback — validating against
expert-annotated measurements instead of published values — changes
the meaning of the validation and is NOT part of this design; it
would need its own user decision.

## 9. Decisions needed from the user
1. Adopt strategies A + C (repository/venue search) — no external
   contact involved.
2. Adopt strategy B (author email) — requires approving the draft
   text and the send step separately.
3. Budget of 25 methods checks and the 3-week author window.
