# Batch 1 methods verification — registration groundwork (2026-10-24)

Checked against FEATURE_SPEC §2.9/§4.1 estimator compatibility table. Facts only;
eligibility consequences follow the table mechanically.

## HGB — Small Science 2023 (10.1002/smsc.202300069, PMC11935980)
- Main text (verified 2026-10-24 on PMC full text): "we calculated the grain size
  from SEM images using ImageJ software and acquired a statistical histogram with
  respect to the blowing gas temperature." No estimator (ECD/Feret/intercept), no
  area convention, no grain count stated anywhere in the main text.
- SI (SMSC-3-2300069-s001.pdf, via EBI BioStudies mirror, 13 pp. of figures):
  contains NO grain-size method detail at all (checked full text extraction).
- => Estimator UNCONFIRMED. Under the compatibility table HGB cannot be an ECD
  numeric primary; usable as trend/secondary only.
- Coverage: main text states the HGB125 film shows "nonuniform coverage with
  voids and pinholes"; SI cross-section caption repeats "In HGB125, large grains
  are formed but voids are present." => HGB125 fails the full-coverage
  eligibility for primary measurement; exclusion reason is documented from the
  paper itself, pre-measurement.
- Distribution: histograms published in Fig. 1F-H => distribution_evidence =
  published; reported means 537.7 / 841.5 / 932.7 nm (verbatim, 0.1 nm precision).
- Scale bar: caption verified "Scale bars: 500 nm" (all three panels).
- Acquisition: caption/text say SEM surface images; instrument named in
  Experimental section (to quote at registration).

## AIP Advances 2022 (10.1063/5.0078558)
- Main text (verified 2026-10-24 on the publisher page): "We estimated the grain
  size values from SEM images… The SEM images were analyzed using ImageJ
  software." No estimator, no area convention, no count. => Estimator
  UNCONFIRMED; trend/secondary only under the table.
- Acquisition evidence is strong: "microstructures of the top surfaces…
  observed under a field emission gun scanning electron microscope (JSM 7000F)".
- Coverage problems documented by the paper itself: 80 °C "rough films with
  pinhole-like defects"; 170 °C grains with "voids between them" and "defects
  (void and cracks) along the grain boundaries"; 150 °C "large and irregularly
  shaped plate-like grains". Several conditions likely fail full-coverage
  eligibility at registration.
- Reported values: Table I (493.1 ± 135.4 / 515 ± 154.5 / 677 ± 206.2 /
  808 ± 228.3 / 1616 ± 457.3 nm). Prose says "493.0" where the table says
  493.1 — registration cites Table I as the designated source.
- Scale bar: Fig. 2 caption states none — visual check of the figure file is
  still required at download.

## SCPA — Nanomaterials 2022 (10.3390/nano12193352)
- SI method text confirmed verbatim on the article page (2026-10-24):
  "Figure S1: Estimation of average grain size of the as-prepared perovskite
  thin-films. Using ImageJ and a scale set to 1 µm, the average grain size was
  determined by dividing line length by number of grains."
- Spec §2.4 explicitly anchors the module's frozen intercept definition
  (plain segment count, both end runs counted) to this SCPA definition
  ("배치 앵커 논문 SCPA"). => SCPA qualifies as the intercept primary anchor,
  subject to registration-time visual confirmations: Fig. S1 line sampling and
  the Fig. 2 scale bar (caption states none; SI implies a 1 µm scale;
  bar_label_verbatim is read from the figure itself at registration).
- Values (main text, verbatim order matters): 256 / 317 / 510 / 635 nm for
  CPA / SCPA-1 / SCPA-3 / SCPA-2 — i.e. SCPA-2 (25 min) = 635 is the peak and
  SCPA-3 (35 min) = 510: the series is NON-monotonic in annealing time.
- Coverage: text claims SCPA films have "full surface coverage" and are
  "pinhole-free"; the CPA film is described with "some gaps at the
  boundaries" in the UV-vis discussion — CPA eligibility is decided from the
  actual Fig. 2a panel at registration, not from prose.
- Reported precision: integers ("256") => trailing-zero derivation applies
  (precision 1 nm for 256/317/510/635 — no trailing zeros except 510 → 10 nm).

## Interim conclusion (2026-10-24)
Both survey favourites for ECD (HGB, AIP) are estimator-unconfirmed, so neither
can anchor an ECD numeric primary. Batch-1 closure needs at least one ECD
primary PASS, so unless SCPA or another surveyed candidate documents an
area-based method, the pool must be expanded under the pre-registered search
protocol, targeting papers that document the estimator explicitly
(equivalent-circular-diameter / Analyze Particles area / ASTM E112
planimetric or intercept with endpoint rules).

## Addendum (2026-10-24) — Candidate 4, Nanomaterials 2024 (Slimani et al., PMC11314414)
Full text read (PMC). The only method statement is the Fig. 4 caption: "Grain size
distributions extracted from the SEM images using ImageJ (V1.53)." No estimator
(area / diameter / intercept), no counting rule, no grain count anywhere in the paper.
Estimator UNCONFIRMED → not an ECD numeric primary. Only one printed value
("The maximum average size of 795 nm is achieved with 80 °C annealing"); the other
means exist only inside the Fig. 4f-j histogram panels (digitized values are
secondary-only under the spec). The paper documents "high pinhole densities" for the
50 °C film → that condition also fails full-coverage eligibility. Scale bars 3 µm
(caption). Usable as trend/secondary material only.

## Expansion check — ACS AEM 2025 (10.1021/acsaem.5c01652), SI read 2026-10-24
SI read in full via the article page's figshare viewer (direct ACS download was
Cloudflare-blocked). Findings:
- No intercept procedure anywhere in the SI: no line placement, counting rule,
  endpoint convention, line or grain counts. The SI's only method sentence is in
  the Fig. S3 caption: sizes estimated from SEM images by ImageJ, distributions
  fitted with Gaussian curves.
- Determination under spec 4.1: the intercept branch requires the paper's
  sampling/convention to be confirmable against the frozen segment-count
  definition. "ASTM-E112" as a bare label in the main text, with an SI that
  instead describes ImageJ estimation, does not confirm it. NOT an intercept
  numeric primary; the ImageJ description is likewise too unspecified for an
  ECD primary. Trend/secondary only.
- Panels for trend use: main Fig. 1 (a) control-wet 217, (b) target-wet 245,
  (c) control-annealed 227, (d) target-annealed 432 nm; caption "Top-view SEM
  images", scale bar 500 nm. SI Fig. S1 (wet pair) and S2 (annealed pair),
  1 µm bars; Fig. S3 distributions for all four conditions.
- SEM instrument/conditions: not stated in the SI.

## Expansion check — JMCC 2025 (10.1039/D5TC02615F), full text read 2026-10-24
Read via the publisher HTML (the live-browser route had hit Cloudflare/429; the
server-side fetch worked). Method documented in the Results text: ASTM E112,
20 reference lines superimposed randomly, line length from the scale bar,
grain-boundary intersections counted, mean lineal intercept reported.
Printed values: 354.5 (0%), 593.1 (3%), 472.5 (7%), 428.9 (10%) nm.
Fig. 1 caption gives the 1 µm scale bar and the ASTM E112-10 attribution;
films described as compact with densely packed grains (7/10% have additional
small grains on/near boundaries, per the paper).
Determination: NOT an intercept numeric primary under spec 4.1 — the counting
unit (boundary intersections, E112 l = L/P) differs systematically from the
module's frozen segment count (L/segments, SCPA-anchored), and the sampling
(20 random lines) is not the frozen 2-direction full-width grid. It is the
pool's best-documented trend/secondary record.

## SCPA follow-up (2026-10-24, article page + SI listing)
- Fig. 2 scale bars CONFIRMED visually on the article page: all four panels
  carry a drawn white scale bar labeled 1 um (SEM info strip also reads
  1.00um); the caption itself does not state the value. Registration will use
  bar_label_verbatim from the drawn bar.
- SEM instrument: Hitachi S-4800 (Methods 4.3).
- Fig. S1's own visual content (panels, test-line count/directions/placement)
  is still unverified: the SI ships as a ZIP that the browser cannot open and
  MDPI direct download is Akamai-blocked from both the VM and the Mac mini.
  Europe PMC mirror (PMC9565253) supplementary-files download in progress.
  This visual decides whether SCPA's sampling is compatible with the frozen
  2-direction full-width rule (its counting rule, segment count, already
  matches the frozen estimand verbatim).

## SCPA Fig. S1 visual — DETERMINATION (2026-10-24)
SI PDF obtained via the Europe PMC supplementary-files mirror (PMC9565253;
MDPI direct was Akamai-blocked). Figure S1 is a summary chart (mean grain size
vs condition with SEM thumbnails) — it draws NO test lines, and neither the
caption, the Methods, nor any SI text states the number of lines, their
directions, their placement, the number of fields, or endpoint handling.
What IS documented: the counting rule (line length / number of grains —
segment count, matching the frozen estimand) and the ImageJ scale set (1 um).
Spec 4.1's intercept branch requires the sampling geometry (directions,
placement, sampling) to be confirmable as compatible with the frozen
2-direction full-width rule, and demotes to trend-only if ANY element is
unconfirmed. SCPA's sampling is unconfirmed -> SCPA is TREND/SECONDARY only.
Consequence: batch 1 currently has NO numeric primary in either estimator
branch. The closure predicate cannot be met from the present pool; the
expansion continues inside the pre-registered protocol (post-freeze re-run +
low-priority queue: ammonia-borane PMC, JPCL 2025, EPJ PV), with ~30 of the
40 methods-check budget remaining. No criterion is relaxed.
