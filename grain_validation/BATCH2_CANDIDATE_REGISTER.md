# Batch 2 candidate register (expansion screening under BATCH2_PROTOCOL)

Protocol frozen 2026-11-03 (freeze commit 6047810 on the batch
remote, refs/heads/batch2-main) BEFORE any query ran. Screening
2026-11-03. Every returned result of every frozen query, in
returned order. Batch-1 pool papers are duplicates, not new
candidates. Methods-check budget: 25 (batch 2 protocol).

## Query A1 — perovskite "grain size" dataset zenodo (5 results)
| # | Candidate | Status | Reason |
|---|-----------|--------|--------|
| A1.1 | JMCA 2023 carbazole SAM CsSnPb (10.1039/D3TA01276J) | checked — UNCONFIRMED, trend/secondary only | Manuscript+SI read in full (Zenodo 10123948): no measurement method anywhere; PEDOT:PSS film has pinholes (coverage fail). See METHODS_CHECK_batch2.md |
| A1.2 | SSVD CsFAPbI3 (Zenodo 6335001) | excluded | Values printed only as approximations (~358, ~333, ~455 nm ...) — no precision-derivable numerals |
| A1.3 | Nat. Commun. ML relaxor dielectrics | excluded | Bulk ceramic dielectrics, not thin films |
| A1.4 | Triple-cation Gua/Cs (Zenodo 18788808) | excluded | Prose range 200-400 nm only, no per-condition values |
| A1.5 | LaNiMnO6 double perovskite (Zenodo 15704585) | excluded | Sol-gel bulk oxide, not a thin film |

## Query A2 — "data availability" ImageJ (6 results)
| # | Candidate | Status | Reason |
|---|-----------|--------|--------|
| A2.1 | KNN thin films JMCC 2025 (D5TC02808F) | excluded | Estimator documented at screen and incompatible: "average grain size was determined by ImageJ measuring the length of grains in different directions" — length measurement, neither area nor intercept |
| A2.2 | CsPbBr3-xIx Zn-halide (MDPI Solar 2025, 2673-9941/6/4/39) | checked — UNCONFIRMED, trend/secondary only | Intercept named but no procedure detail anywhere; values are prose approximations/charts. See METHODS_CHECK_batch2.md |
| A2.3 | SCPA Nanomaterials 2022 | duplicate | Batch-1 pool (trend/secondary) |
| A2.4 | Inkjet FASnPbI3 (ACS AMI 2024) | excluded | Single approximate value (~680 nm); estimator only via citation |
| A2.5 | TAA FASnI3 (Solar RRL) | checked — UNCONFIRMED, trend/secondary only | Identification confirmed (Zhong et al., 10.1002/solr.202200088). CORRECTION: printed values are 197 / 305 nm, not the 291/520 recorded at screen (screening error). "Calculated by software (ImageJ)" only; Reference film has many pinholes. See METHODS_CHECK_batch2.md |
| A2.6 | Dual-interface flexible PSC (NSF PAR 10416352) | checked — EXCLUDED | One approximate value (~310 nm) shared by both conditions; no per-condition numerals. See METHODS_CHECK_batch2.md |

## Query A3 — figshare SEM (7 results)
| # | Candidate | Status | Reason |
|---|-----------|--------|--------|
| A3.1 | NH4SCN triple-cation (Nanoscale Res. Lett. 2019, PMC6718693) | checked — UNCONFIRMED, trend/secondary only | Nano Measurer named but the paper defines no estimator; values are "about" approximations. See METHODS_CHECK_batch2.md |
| A3.2 | RSC Adv. 2015 spray | duplicate | Batch-1 pool 4.1 |
| A3.3 | OABr ResearchGate figure page | excluded | Not the paper; AFM-based mean (Table S2) |
| A3.4 | SnO2 annealing (Nanomaterials 2025, 15, 807) | excluded | Histogram axis is "Length (nm)" — length-based distribution evident at screen; estimator unstated |
| A3.5 | MCF grain regrowth GuSCN (D4QM00474D) | checked — UNCONFIRMED, trend/secondary only | Main+SI read in full (user-supplied PDFs): "grain size was calculated" only, no method anywhere; 35 mM film has holes. See METHODS_CHECK_batch2.md |
| A3.6 | Perovskite QD annealing (Crystals 2022) | excluded | Quantum dots, single value 60.2 nm (below 90 nm pre-exclusion) |
| A3.7 | Freederia MAPbI3 spin-coating | excluded | Content-farm record, not a paper |

## Query A4 — "Analyze Particles" (6 results)
All excluded: BenchChem protocol note (not a paper), OSA news,
vendor page, Nano Lett. 2D ferroelectric (out of scope, DLS sizes),
RSC spray (duplicate), MRS Bulletin news. No paper depositing
Analyze Particles outputs was returned.

## Query A5 — halide perovskite SEM github (6 results)
| # | Candidate | Status | Reason |
|---|-----------|--------|--------|
| A5.1 | Inkjet PeLED (Adv. Mater.) | excluded | Approximate sizes only (≈5-8 µm cuboids), PEO-filled voids |
| A5.2 | Matter 2023 defect passivators | checked — UNCONFIRMED, trend/secondary only | Identification confirmed (10.1016/j.matt.2023.12.003); values match screen (160/220/150/235). Main+supplements read in full (user-supplied PDFs): no measurement method stated anywhere. See METHODS_CHECK_batch2.md |
| A5.3 | EES 2019 lattice strain | duplicate | Batch-1 pool 6.3 (XRD super-grains) |
| A5.4 | CVD MAPbSnI3 (Materials 2021) | excluded | Prose range 0.3-1 µm only |
| A5.5 | STAM 2017 combinatorial MBE | checked — UNCONFIRMED, trend/secondary only | Full text read (PMC5439393): "calculated from the SEM images" only; no software/estimator/procedure. See METHODS_CHECK_batch2.md |
| A5.6 | UVC photodetector (Nanomaterials 2022) | excluded | "Average diameter lengths" — length-based at screen |

## Query A6 — supplementary data results table (6 results)
All excluded: oxide ceramics/powders (J. Eur. Ceram. Soc. LaBaYbO3,
La2MMnO6, BZT ceramics, BiFeO3 powder, KNN powder) and an unrelated
tire-wear particle study. No halide thin-film paper returned.

## Zenodo API — q="perovskite grain size" (20), q="perovskite SEM dataset" (20)
Screened in API order. Publications are mostly manuscript copies
already covered or unrelated; datasets are device/JV/bandgap corpora
(Perovskite Database, PV600, transient datasets) with no grain-size
ground truth; intercept software records (MTEX ASTM E1382 tools,
jtgilbert/grain-size) are tools, not papers. "Prior-Guided SEM Image
Segmentation Dataset" (10.5281/zenodo.21263625) carries no published
per-condition grain-size values. No screen-pass.

## Query C1 — "Scientific Data" (6 results)
RSC spray (duplicate), MRS/OSA/Nanotech news items, Light Sci. Appl.
KPFM (grain size given as a descriptive range 200-500 nm, not a
measurement), NPG Asia KBFO (bulk powder). No screen-pass.

## Query C2 — MethodsX (7 results)
| # | Candidate | Status | Reason |
|---|-----------|--------|--------|
| C2.1 | BaCa4Nb4TiO17 ceramic (JAEM) | excluded | Bulk ceramic, ~5.46 µm |
| C2.2 | La0.7Ca0.2Pb0.1CoO3 (AIP Adv. 2020) | excluded | Bulk polycrystalline pellet, single approximate value (~326 nm); not a thin film |
| C2.3 | HGB Small Science 2023 | duplicate | Batch-1 pool (strategy B target, not re-screened) |
| C2.4 | Surface chelation (Nano Convergence 2022, PMC9501477) | checked — UNCONFIRMED, trend/secondary only | Full text read: "calculated by ImageJ" only, no estimator defined. See METHODS_CHECK_batch2.md |
| C2.5 | CaTiO3 seashell powder (BioResources) | excluded | Powder, approximate range |
| C2.6 | 6H polytype (Nat. Commun. 2024, SI) | checked — DOCUMENTED, INCOMPATIBLE (excluded) | SI confirms boundary-INTERSECTION counting (line length / intersections); not the frozen segment estimand. See METHODS_CHECK_batch2.md |
| C2.7 | Sr2FeMoO6 double perovskite | excluded | Bulk, estimator unstated, ResearchGate copy |

## Query C3 — "Data in Brief" (7 results)
RSC spray (duplicate), PeLED (duplicate of A5.1), SrFeCuMo oxide,
LSFM powder, ACS AEM back-contact (AFM-derived means 114/105 nm —
not SE-SEM, groove-confined), LaBaK manganite powder. No screen-pass.

## Query C4 — "ASTM E112" intercept (6 results)
| # | Candidate | Status | Reason |
|---|-----------|--------|--------|
| C4.1-3 | US20180006254 patent (3 mirrors) | excluded | Patent, not a journal paper (also seen in batch 1) |
| C4.4 | JMI 2024 ML photonic curing MAPbI3 | checked — UNCONFIRMED, trend/secondary only | Printed values are segmentation "average grain diameters" with no stated size definition; ASTM comparison undocumented beyond 8 lines in one figure. See METHODS_CHECK_batch2.md |
| C4.5 | Adhyaksa thesis 2018 (UvA) | excluded | Thesis, not a journal paper; EBSD-based, sqrt(area) estimand |

## Methods-check queue (returned order; 11 of 25 budget)
1. A1.1 JMCA 2023 SAM — estimator
2. A2.2 CsPbBr3-xIx — intercept procedure detail (priority)
3. A2.5 TAA FASnI3 — estimator
4. A2.6 Dual-interface — intercept procedure detail
5. A3.1 NH4SCN — Nano Measurer estimand
6. A3.5 MCF regrowth — estimator
7. A5.2 Matter passivators — estimator
8. A5.5 STAM combinatorial — estimator
9. C2.4 Nano Convergence chelation — estimator
10. C2.6 6H polytype SI — intersection-counting confirmation
11. C4.4 JMI 2024 ML — printed-value estimator + convention

## Correction (2026-11-03, added during final-report review)
Two query headers do not match their enumerations in this register:
C3 states 7 results but 6 are identifiable in the entry below it,
and C4 states 6 results but only 5 are identifiable (C4.1-3, C4.4,
C4.5). The header sum for batch 2 is therefore 102 returned results
(62 web + 40 Zenodo), of which 100 are identifiable in this
register. The identity and disposition of the 2 unenumerated
results cannot be reconstructed from this record. No methods-check
queue entry is affected: the queue was built from identifiable
screen-passed candidates only, and all 11 queued checks completed.
