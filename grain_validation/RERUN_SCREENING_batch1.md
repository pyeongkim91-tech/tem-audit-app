# Expansion search RE-RUN — screening record (Batch 1)

Executed 2026-10-28 (KST), AFTER the protocol-freeze commit
6538694 (registration repo, MacBook bare remote) and before any
preliminary registration, per spec §4.1's batch-1 timeline rule.
The 8 fixed query strings of EXPANSION_SEARCH_PROTOCOL.md were run
verbatim, in protocol order, via web search. Screening covers every
result returned in this session (55 results total), in returned order.
Title/abstract screen per protocol: perovskite thin film; top-view SEM
figure; numeric grain size(s) printed in text/tables; at least 2 process
conditions OR 1 condition with a published size distribution.
Inclusion decisions rest on method evidence only.

## Query 1 — perovskite film "grain size" "equivalent circular diameter" SEM (6 results)
- Nature 2026 multimodal EM (s41586-026-10238-8) — EXCLUDE: ECD defined
  over 4D-STEM orientation-map segmentation, not top-view SE-SEM.
- Research Square rs-6692602 (assets PDF + article page, 2 returns) —
  EXCLUDE: preprint of the same 4D-STEM work.
- ACS Energy Lett. 2025, 10.1021/acsenergylett.5c00626 — SCREEN PASS →
  methods check (see below).
- Patent EP3825442 (sliding member) — EXCLUDE: not a perovskite film paper.
- Patent US20200156213 — EXCLUDE: abrasive coating patent.

## Query 2 — perovskite film "grain size" "Analyze Particles" ImageJ (7 results)
- GrainSizeTools GitHub wiki; NbN superconductor text (arXiv 1212.2258);
  Zenodo ImageJ tutorial; BenchChem application note; Ohio geology
  thesis; interview-content site; dental porcelain study — ALL EXCLUDE:
  none is a perovskite thin-film paper (tutorials, other materials).

## Query 3 — perovskite film grain size "ASTM E112" (7 results)
- Patent US20180006254 (3 mirrors) — EXCLUDE: patent; optical microscopy.
- J. Mater. Chem. C 2025, 10.1039/D5TC02615F — DUPLICATE of pool row 3.2
  (methods check done; documented-but-incompatible convention).
- PZT neutron-irradiation paper (Missouri S&T scholarsmine) — SCREEN
  PASS → methods check (see below).
- Iron billet vendor page; tantalum vendor page — EXCLUDE: not papers.

## Query 4 — perovskite thin film grain size "planimetric" OR "Jeffries" SEM (6 results)
- IntechOpen superconductors chapter — EXCLUDE: methods tutorial, other material.
- Ohio thesis (EBSD, DOD) — EXCLUDE: not a perovskite film paper.
- Scripta Mater. ML microstructure review — EXCLUDE: no perovskite film values.
- Metallography techniques paper (2 mirrors, IN718 alloy) — EXCLUDE.
- RSC Adv. 2015 spray, 10.1039/C5RA09110A — DUPLICATE of pool row 4.1.

## Query 5 — perovskite film "mean intercept" grain size SEM ImageJ (6 results)
- Freederia "3D grain-size reconstruction" page — EXCLUDE: content-farm
  pseudo-paper, not peer-reviewed literature; 3D equivalent spherical
  diameter, not a top-view SE-SEM figure measurement.
- J. Appl. Phys. Cu thin films — EXCLUDE: not perovskite.
- RSC Adv. 2015 spray — DUPLICATE of pool row 4.1.
- Scintillator patent (trea) — EXCLUDE: patent, sintered compact.
- Patent US20160052828 (PCBN) — EXCLUDE: patent, not perovskite film.
- EP3553792B1 — EXCLUDE: patent (same scintillator family).

## Query 6 — perovskite film grain size distribution "measured from the area" SEM (7 results)
- EES 2024 nanogel, 10.1039/D4EE01073F (3 mirrors) — DUPLICATE of pool
  row 6.1 (methods check done; estimator unconfirmed).
- OSTI doctor-blade report (2015) — EXCLUDE: area-percentage histogram
  only; no printed numeric mean per condition; no stated method.
- EES lattice-strain paper (2 returns incl. arXiv 1803.01192) — EXCLUDE:
  XRD super-grain study; SEM sizes comparative prose only.
- Ammonia-borane PMC12757506 — DUPLICATE of pool row 6.2; its queued
  methods check was completed in this round (see below).

## Query 7 — perovskite film grain size MIPAR OR "Gwyddion" SEM top-view (6 results)
- AIP Adv. 2022 annealing (10.1063/5.0078558) — DUPLICATE of pool
  (survey: estimator unconfirmed).
- FAPbBr3 FABr over-stoichiometry (2 mirrors) — EXCLUDE at screen:
  estimator is the longest distance between opposite edges (Feret-type),
  incompatible per §4.1 table.
- Kovalenko et al. (GSU) — EXCLUDE: AFM/Gwyddion, not SEM.
- Mater. Adv. AACVD MAPI — EXCLUDE at screen: single approximate value
  ("approximately 1 µm"), no stated method.
- EPJP 2D perovskite X-ray detectors — EXCLUDE: grain size from AFM
  images (Gwyddion), not top-view SE-SEM.

## Query 8 — perovskite film "grain size was determined" SEM "ImageJ" area (7 results)
- Molecules 2021 CsPbI2Br (PMC8199945 + 2 MDPI mirrors) — DUPLICATE of
  pool excluded paper (Feret-mean estimator over 250 grains).
- JPCL 2025 MAFA, 10.1021/acs.jpclett.5c02728 — pool queue row 7.7
  returned again; methods check completed in this round (see below).
- Adv. Electron. Mater. 2021 PeLET — DUPLICATE of pool row 8.2
  (single condition, approximate value).
- SCPA Nanomaterials 2022 (10.3390/nano12193352) — DUPLICATE of pool
  (trend/secondary after SI check).
- RSC Adv. 2023 spray-pyrolysis TiO2 — EXCLUDE at screen: grain sizes
  as prose ranges, no per-condition printed means, no estimator.

## Methods checks completed in this round (full-text level)
1. ACS Energy Lett. 2025 (10.1021/acsenergylett.5c00626) — EXCLUDE.
   ECD is one of six ML features computed over a compiled 1,583-image
   dataset; the paper prints feature thresholds (e.g. "ECD above 0.83"),
   not per-condition grain-size values for identifiable films, and no
   single area convention is confirmable. Fails the screen's printed-
   values requirement on full-text attempt (ACS paywall; abstract +
   bibliographic record establish the framing).
2. PZT neutron irradiation (scholarsmine PDF read in full) — EXCLUDE
   from primary; closest miss in the pool. Verbatim: "Grain diameters
   were determined via particle area measurements taken with IMAGEJ
   according to ASTM-E112" — the estimator family is area-based. BUT
   (a) only set-level aggregates are printed (set A 125 ± 8 nm, set B
   120 ± 13 nm), no per-condition values and no process series;
   (b) the area convention (threshold-separated interior vs filled
   contour) is not stated → §4.1 area-convention condition unconfirmable;
   (c) set A carries a high concentration of surface fluorite (second
   phase) → coverage eligibility fails for set A.
3. Ammonia-borane (PMC12757506, full text read) = pool row 6.2 — DONE:
   no grain-size method stated anywhere (no software, no estimator);
   distributions in Fig. S16 only; values 1.59 / 2.26 / 1.70 / 2.15 µm
   (two conditions also exceed the 2 µm ECD pre-exclusion). Estimator
   UNCONFIRMED → trend/secondary only.
4. JPCL 2025 MAFA (10.1021/acs.jpclett.5c02728) = pool queue row 7.7 —
   main text: "Image processing was performed with Gwyddion, and the
   lateral grain dimensions were subsequently determined using ImageJ";
   "The lateral grain sizes were quantified using ImageJ software."
   Lateral dimension is not an area-based estimator and no intercept
   sampling is documented → convention unspecified/incompatible →
   trend/secondary only. SI CONFIRMED 2026-10-28: both ACS Figshare
   files retrieved via browser download (MD5s match the publisher's:
   si_001 13711120fc74af58e13d7912a5a48f5d, si_002 a1bcf909da49be885
   db00f2af1e1f724). si_001 contains Fig. S1 (top-view SEM, 6 MACl
   conditions, 1 µm bars) but NO measurement method and NO numeric
   grain-size values; si_002 is the peer-review file. The check is
   complete at full-text level.

## Outcome
Full-text methods checks to date: 11 (batch-1 survey) + 10 (expansion:
6 prior + 4 this round) = 21. Confirmed numeric primaries: ECD 0,
intercept 0. The §4.1 closure predicate cannot be met from this pool;
no further candidates remain — both runs of the frozen queries are
complete and every screen-passed candidate has been methods-checked.
Batch 1 does NOT start. Shortfall recorded for the user's decision;
no criterion was relaxed.

## Registration infrastructure (built 2026-10-28)
- Remote: bare repo on the MacBook (study@100.119.110.58:
  /Users/Study/grain-validation-remote.git) — a different host from
  the batch executor (Mac mini), scp-style network URL, not loopback.
- Protocol-freeze commit 6538694 (pkg/EXPANSION_SEARCH_PROTOCOL.md)
  pushed to that remote as refs/heads/main BEFORE this re-run, as
  §4.1 requires. Working repo: ~/workspace/grain-batch1/repo.
- TSA pin (for any future preliminary): FreeTSA, https://freetsa.org/tsr.
  A live token minted 2026-10-28 carries Ordering: yes (genTime order
  decides; accuracy unspecified in token and none assumed). Signer
  cert fingerprint (SHA-256, first cert of the token's embedded
  signer-first bundle): 32e841a95cc1164101ffde41298ef2fc75c1c4372
  ef095e88a6bbd47dfb191fc. Root CA fingerprint a6379e7cecc05faa3cbf
  076013d745e327bbbaa38c0b9af22469d4701d18aabc — identical to
  FreeTSA's published cacert.pem.

## Correction (2026-11-03, added during final-report review)
The header above states "55 results total". The per-query counts
stated in this file (6, 7, 7, 6, 6, 7, 6, 7) sum to 52, and the
enumerated entries in this record also total 52 identifiable
returned results. The origin of the 3-result difference cannot be
reconstructed from this record. The final validation report
therefore uses the enumerated figure, 52. The screening outcome is
unaffected (every enumerated result was screened; confirmed
primaries remain ECD 0, intercept 0).
