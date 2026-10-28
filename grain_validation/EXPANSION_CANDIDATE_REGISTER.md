# Expansion Search Candidate Register — Batch 1

Companion to EXPANSION_SEARCH_PROTOCOL.md (pre-registered before this search ran).
Search executed 2026-10-24 (KST) via web search, queries in protocol order, candidates
screened in returned order. Inclusion/exclusion reasons are method-evidence based only.
No candidate figure has been measured. Status values: `methods-check` (queued for
full-text estimator verification), `excluded` (with reason), `duplicate` (already in
starting set or screened earlier in this search).

## Query 1 — "equivalent circular diameter"
| # | Candidate | Status | Reason |
|---|-----------|--------|--------|
| 1.1 | Nature 2026 / Research Square multimodal EM (4D-STEM orientation mapping) | excluded | ECD defined but modality is 4D-STEM orientation mapping, not top-view SE-SEM |
| 1.2 | Patents EP3825442, TW201341338A (ceramics) | excluded | Not perovskite film papers |

## Query 2 — "Analyze Particles"
| # | Candidate | Status | Reason |
|---|-----------|--------|--------|
| 2.1 | NbN superconductor paper | excluded | Not a perovskite film paper |
| 2.2 | RSC Adv 2016 (Xu et al., 10.1039/C6RA07549E) | duplicate | Already in starting set (trend-only, method unstated) |
| 2.3 | GitHub wiki / BenchChem / AI-content sites | excluded | Not primary literature |

## Query 3 — "ASTM E112"
| # | Candidate | Status | Reason |
|---|-----------|--------|--------|
| 3.1 | ACS Appl. Energy Mater. 2025, 10.1021/acsaem.5c01652 (Yousuf et al., "Enhancing Long-Term Operational Stability of Pseudohalide-Based Wide-Bandgap Perovskite Solar Cells", 8(15):11479-11489) | methods-check DONE 2026-10-24 — estimator convention UNCONFIRMABLE → trend/secondary only | OPEN ACCESS (CC BY 4.0). Main text names the "ASTM-E112 grain intercept method" and prints target 245→432 / control 217→227 nm (wet→annealed), target coverage "complete surface coverage with no detectable pinholes". BUT the SI (read in full via the figshare viewer) contains NO intercept procedure at all — no line placement, no counting rule, no line/grain counts; its only method sentence (Fig. S3 caption) says sizes "were estimated from the SEM images by ImageJ software" with Gaussian-fitted distributions. Under spec §4.1 the intercept branch requires the sampling/convention to be confirmable; it is not → cannot be a numeric intercept primary, and the ImageJ description is too unspecified for an ECD primary either. Measurable panels identified for trend use: main Fig. 1 (a) control-wet (b) target-wet (c) control-annealed (d) target-annealed, caption scale bar 500 nm, "Top-view SEM images"; SI Fig. S1 (wet pair) / S2 (annealed pair) with 1 µm bars; Fig. S3 = distributions for all 4 conditions. SEM instrument not stated anywhere |
| 3.2 | J. Mater. Chem. C 2025, 10.1039/D5TC02615F | methods-check DONE 2026-10-24 — convention documented but NOT compatible with the frozen segment-count estimand → trend/secondary only | Main text documents procedure verbatim: ASTM E112, 20 random reference lines, scale from bar, counted grain-boundary intersections, mean lineal intercept; 4 conditions (0/3/7/10% CsHCOO); Fig. 1 caption scale bar 1 µm; values printed in prose (0.1 nm): 354.5 / 593.1 / 472.5 / 428.9 nm (non-monotonic, peak at 3%); films compact with densely packed grains. Not a primary: counting unit is boundary intersections (E112 l = L/P), not the frozen segment count (L/segments, SCPA-anchored §2.4), and sampling is 20 random lines, not the frozen 2-direction full-width grid. The pool's best-documented trend record |
| 3.3 | OSTI / ACS AEM CH2I2 manuscripts | excluded | ASTM E112-13 named but values only as prose "~300/~400 nm" (no precision-derivable verbatim numerals); ACS paywall |
| 3.4 | Cu–Cu bonding (PMC11387068), nanoporous gold (arXiv) | excluded | Not perovskite film papers |
| 3.5 | Patent US20180006254 | excluded | Patent, not a paper |

## Query 4 — "planimetric" / "Jeffries"
| # | Candidate | Status | Reason |
|---|-----------|--------|--------|
| 4.1 | RSC Adv. 2015 spray deposition, 10.1039/C5RA09110A | excluded (primary); trend/secondary retained | METHODS CHECK DONE 2026-10-24 (full text read): the paper never states how grain sizes were estimated — no software, no estimator, no grain count; only "the relevant grain size distributions were estimated as listed in Table 1". Estimator UNCONFIRMED → cannot be an ECD numeric primary. Printed Table 1 values 321±101 / 542±158 / 759±200 / 1139±451 nm; distributions published in Fig. 2e-h. Paper documents incomplete coverage for 5.6 and 9.0 wt% and full coverage for 11.3 and 15.0 wt% — low-concentration conditions also fail full-coverage eligibility. FESEM Hitachi S-4800 named; Fig. 2 caption states no scale-bar value (bars are in the images; visual check at download) |
| 4.2 | ACS Omega MAPbI3 degradation | excluded | Abstract screen: no printed numeric grain-size values ("several hundred nanometers") |
| 4.3 | EPJ Photovoltaics 2024 (10.1051/epjpv/2024017, Riesebeck et al.) | methods-check DONE 2026-10-24 — NO method stated anywhere → excluded from primary, weak trend value | Full text read: the grain-size analysis (Table 2, from Fig. 6 top-view SEM) is reported with no procedure at all — no software, no estimator, no sampling; the characterization section never mentions grain-size analysis. Textured-substrate artifacts (dendritic structures on sinusoidal/pyramidal, macroscopic holes on the diffusor) further limit eligibility; only the planar reference is a clean film. Without a stated statistic the numbers cannot anchor even a strong trend record |

## Query 5 — "mean intercept"
| # | Candidate | Status | Reason |
|---|-----------|--------|--------|
| 5.1 | RSC Adv. 2015 spray (10.1039/C5RA09110A) | duplicate | See 4.1 |
| 5.2 | RSC Adv. 2016 (10.1039/C6RA07549E) | duplicate | Starting set, trend-only |
| 5.3 | JMCC 2021 FAPbI3 | duplicate | Starting set ("~1300 vs ~400 nm", 50 grains by ImageJ, OA licence unverified) |
| 5.4 | ResearchGate figure page, MDPI encyclopedia | excluded | Not primary literature |

## Query 6 — "measured from the area"
| # | Candidate | Status | Reason |
|---|-----------|--------|--------|
| 6.1 | EES 2024 nanogel, 10.1039/D4EE01073F | excluded (primary); trend/secondary retained | METHODS CHECK DONE 2026-10-24 (main text + full ESI read): values printed in main text — NG-60 1820 / NG-100 1625 / CTRL 1375 / NG-200 1270 nm, sourced to ESI Fig. S8 distributions. Neither main text nor ESI states how the distributions were obtained (no software, no estimator, no counting rule; Fig. S8 caption is title-only; ImageJ appears in the ESI only for the adhesive-tape area fraction). Estimator UNCONFIRMED → cannot be an ECD numeric primary. Top-view confirmed verbatim (Fig. 3 caption "Top view SEM images", scale bars 200 nm); SEM ZEISS Ultra-55 (ESI). Eligibility risks documented in the paper itself: control film shows "large gaps between the grains"; NG-60/NG-100 show small pinholes in the bridging nanofilms at triple junctions. Note: measurable panels for any trend use would be the Fig. S8 source images, not the 200 nm-bar Fig. 3 close-ups |
| 6.2 | PMC ammonia-borane perovskite paper (PMC12757506) | methods-check DONE 2026-10-28 (full text read) — estimator UNCONFIRMED → trend/secondary only | No grain-size method stated anywhere (no software, no estimator); distributions in Fig. S16 only; values 1.59 / 2.26 / 1.70 / 2.15 µm — two conditions also exceed the 2 µm ECD pre-exclusion. Top-view SEM Hitachi S-4800 at 5 kV confirmed |
| 6.3 | EES lattice-strain paper | excluded | Super-grain XRD study; SEM sizes only comparative prose |

## Query 7 — "MIPAR" / "Gwyddion"
| # | Candidate | Status | Reason |
|---|-----------|--------|--------|
| 7.1 | pv-magazine lamination news (284→350 nm) | excluded | News article, not primary literature |
| 7.2 | RSC Adv. 2015 spray | duplicate | See 4.1 |
| 7.3 | Solution-grown monocrystalline films (Adv. Mater. 2016) | excluded | Monocrystalline, no grain boundaries to measure |
| 7.4 | JMCA vapor-deposition review | excluded | Review article |
| 7.5 | TSC-additive FA0.8Cs0.2PbI3 (Thin Solid Films) | excluded | Prose-only sizes ("several hundred nm", "several µm"); paywall |
| 7.6 | Colloidal-size MAPbI3 (J. Alloys Compd.) | excluded | Medians 500 vs 300 nm in prose; estimator undocumented in screen; paywall |
| 7.7 | JPCL 2025 MAFA grain-size/stability (10.1021/acs.jpclett.5c02728) | methods-check DONE 2026-10-28 — convention unspecified/incompatible → trend/secondary only | Main text: Gwyddion processing + ImageJ "lateral grain dimensions" — not an area-based estimator, no intercept sampling documented. Ultrahigh-resolution SEM, SE detector, 5-10 kV confirmed verbatim. SI read 2026-10-28 (ACS Figshare, MD5-verified): Fig. S1 top-view SEM for 6 MACl conditions, but no measurement method and no numeric values anywhere in the SI |

## Query 8 — "grain size was determined" + area
| # | Candidate | Status | Reason |
|---|-----------|--------|--------|
| 8.1 | Molecules 2021 CsPbI2Br (PMC8199945) | excluded (primary) | Estimator documented verbatim: mean of longest and shortest diameters over 250 grains — a Feret-mean estimand, neither ECD nor intercept; incompatible with both primary families. Values 267→422 nm (23→35 °C) then 272 nm (45 °C). Possible trend-only use only if §4.3 comparability is satisfied at registration; not counted toward primary closure |
| 8.2 | Adv. Electron. Mater. 2021 PeLET | methods-check DONE 2026-10-24 (full text, NTU open PDF) — EXCLUDED from primary | Single condition only (one co-evaporated MAPbI3 film, Fig. 1a top-view SEM); grain size given once as "mean grain size of ≈100 nm" (approximate, no precision-derivable numeral, no series). "Film grain size was determined from the top-view SEM images using ImageJ" — estimator unspecified. Cannot anchor any primary series; at most a single-point secondary record — low value, not pursued |
| 8.3 | SCPA Nanomaterials 2022 | duplicate | Starting set; DEMOTED to trend/secondary 2026-10-24 (Fig. S1 has no test lines; sampling undocumented) |
| 8.4 | Uniandes inter-lab report | excluded | Not a journal paper; intercept L/NGB documented but out of scope |

## Methods-check queue (returned order -- the protocol forbids
reordering; reconciled 2026-10-28, r122)
Completed checks (in returned order; all demoted or excluded, none
primary): 3.1 ACS AEM 2025 (Query 3, DONE 2026-10-24), 3.2 JMCC 2025
(Query 3, DONE 2026-10-24), 4.1 RSC Adv. 2015 spray (Query 4, DONE
2026-10-24), 4.3 EPJ Photovoltaics 2024 (DONE 2026-10-24), 6.1 EES
2024 nanogel (Query 6, DONE 2026-10-24), 8.2 Adv. Electron. Mater.
2021 PeLET (DONE 2026-10-24). Remaining queue, in returned order:
6.2, then 7.7, then any rows the freeze re-run adds -- only while
stop rule (a) is unmet and the 40-check budget lasts. This draft's
history is preserved in the rows themselves; the queue above is the
one the freeze re-run starts from. (2026-10-28: queue exhausted —
6.2 and 7.7 DONE, re-run additions checked; see the RE-RUN UPDATE in
the state section below.)

## State after screening + 6 expansion checks
- RE-RUN UPDATE 2026-10-28: the freeze re-run is complete
  (RERUN_SCREENING_batch1.md). The queue is exhausted: 6.2 and 7.7 are
  DONE (above), and the re-run added two screen-passed candidates —
  ACS Energy Lett. 2025 ML (excluded: ECD is an ML feature over a
  compiled dataset, no per-condition printed values) and the PZT
  neutron-irradiation paper (excluded from primary: area-based
  estimator family, but only set-level aggregate values, unstated area
  convention, set A second-phase surface fluorite). Expansion
  full-text checks now total 10 of 40; with the 11 batch-1 survey
  checks, 21 methods checks, ZERO confirmed numeric primaries (ECD 0,
  intercept 0). No candidates remain in either run of the frozen
  queries. The §4.1 closure predicate cannot be met; batch 1 does not
  start; the shortfall stands for the user's decision. No criterion
  has been relaxed.
- Intercept primary: NONE confirmed (SCPA demoted 2026-10-24 -- see row 8.3 and the batch-1 methods check). The two
  intercept candidates were checked 2026-10-24 and demoted for different reasons: 3.2 JMCC's convention IS documented
  (boundary-intersection counting on 20 random lines) but is not compatible with the frozen segment-count estimand,
  while 3.1 ACS AEM's convention is UNCONFIRMABLE -- its SI states no intercept procedure at all (sizes "estimated
  from the SEM images by ImageJ").
- ECD primary: none confirmed. Both printed-value candidates with plausible area
  estimators (4.1 spray, 6.1 EES) failed at the estimator-documentation step — neither
  paper states how its grain sizes were obtained. Remaining ECD routes within the
  pre-registered protocol: deeper screening of the 8 fixed queries' returned results
  (the draft screening covered the returned lists as served; the freeze re-run re-screens every returned result per the protocol's retrieval boundary) and the remaining queue (6.2, 7.7). Stop rule (a)
  is not met; 6 of the 40 full-text methods checks consumed under this protocol (the batch-1 survey checks are
  recorded separately in METHODS_CHECK_batch1.md). No criterion has been
  relaxed.
