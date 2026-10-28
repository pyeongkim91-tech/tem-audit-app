# Literature pool expansion — search protocol (pre-registered)

Written 2026-10-24, before any expansion search is run and before any
literature figure is measured. This protocol is embedded verbatim in the
batch-1 preliminary registration package, together with the starting set
(the 10 surveyed candidates in LITERATURE_CANDIDATES.md).

## Timeline honesty note
The starting set's methods check (METHODS_CHECK_batch1.md) was completed
before this protocol was written: HGB and AIP Advances 2022 document no
estimator (trend/secondary only), and SCPA documents the intercept recipe
that spec §2.4 already names as the batch anchor. This protocol's queries,
screening order, and stop rules were fixed without reference to which
papers they will return; they target estimator documentation generically.
No figure from any candidate has been measured at the time of writing.

## Objective
Secure at least one ECD numeric primary whose paper documents an
area-based grain-size estimator compatible with spec §2.9/§4.3 (threshold-
separated particle interiors measured by area, or an explicit equivalent-
circular-diameter definition), plus secure at least one intercept primary meeting section 4.1's confirmed-sampling bar. (Correction 2026-10-28: SCPA was demoted to trend/secondary by the batch-1 methods check -- its Fig. S1 carries no test lines and no sampling details -- so no intercept primary is currently confirmed.)
Target: at least 2 estimator-confirmed ECD primaries if the pool allows.

## Sources (in this order)
1. Crossref / OpenAlex metadata search via web search.
2. Google Scholar (manual queries, results in returned order).
3. Publisher full-text pages and PMC for methods verification.

## Query strings (run all, in this order)
1. perovskite film "grain size" "equivalent circular diameter" SEM
2. perovskite film "grain size" "Analyze Particles" ImageJ
3. perovskite film grain size "ASTM E112"
4. perovskite thin film grain size "planimetric" OR "Jeffries" SEM
5. perovskite film "mean intercept" grain size SEM ImageJ
6. perovskite film grain size distribution "measured from the area" SEM
7. perovskite film grain size MIPAR OR "Gwyddion" SEM top-view
8. perovskite film "grain size was determined" SEM "ImageJ" area

## Screening (in returned order, no reordering by expected outcome)
- Retrieval boundary (fixed 2026-10-28, r120): for each fixed query,
  screening covers EVERY result the search returns in that session --
  there is no top-N cut and no pagination choice. The register freezes
  exactly the screened set, so the boundary is auditable after the fact.
- Title/abstract screen: perovskite thin film; top-view SEM figure;
  numeric grain size(s) printed in text/tables; at least 2 process
  conditions OR 1 condition with a published size distribution.
- Full-text methods check for every abstract-screened candidate, in
  order: estimator wording, area convention, endpoint/sampling rules for
  intercept, scale-bar statement, coverage statements, distribution
  availability. Verbatim quotes recorded.
- Every screened candidate enters the candidate register with an
  include/exclude decision and the reason, per spec §2.9 (no silent
  drops). Method evidence only — inclusion never depends on the reported
  values' agreement with anything.

## Stop rules
Stop expanding when the first of these holds:
(a) the pool satisfies the full section 4.1 closure predicate's
    pool-side requirements: at least 2 ECD primaries with documented
    area-based estimators, at least 1 intercept primary (any paper
    meeting section 4.1's confirmed-sampling bar), AND at least one
    primary paper contributing 2 or more primary conditions that form
    an evaluable, non-tied trend pair -- a pool of singleton papers
    cannot stop the search (corrected 2026-10-28, r121); or
(b) 40 full-text methods checks are exhausted — then record the shortfall
    in the validation report and proceed with what the pool supports
    (batch closure predicate decides; no criterion is relaxed).

## Inclusion constraints (unchanged from the starting set)
Open access or freely readable full text; scale bar present in the figure
(caption or visually confirmed at download); reported values printed, not
digitized, for primaries; top-view SE-SEM acquisition evidence quotable
from Methods or captions; film (not single crystal, not device stack
cross-section).
