# Literature Validation Candidates — Automatic Grain-Size Feature (Top-View SEM)

Survey date: 2026-10-24. Purpose: candidate papers for validating the new automatic
grain-size module (top-view SEM of polycrystalline thin films, halide perovskites first)
against published grain-size values. NOTE: this survey does not define acceptance.
The binding decision procedure is the feature spec's §4.3 (comparison interval from
calibration and reported precision, staged PASS/BOUNDARY/FAIL/INCONCLUSIVE, plus
condition-trend reproduction; no per-paper tuning). Any ±20% figure mentioned in
older drafts refers only to the containment band used inside that procedure.

Conventions used in this file:

- Every fact below was checked on the actual full-text page listed under "Verified URL"
  on 2026-10-24. Anything that could not be confirmed on the page is marked UNVERIFIED.
- "Scale bar" is only marked confirmed when the figure caption or text states it.
  Many journals print scale bars inside the image without mentioning them in the
  caption; those cases are marked UNVERIFIED here and must be confirmed visually
  when the figures are downloaded in the next stage.
- Reported values are quoted as printed in the paper. Where a paper's "grain size"
  definition (ECD / intercept / manual diameter) is known, it is noted, because the
  module's output must be compared against the paper's own definition.

---

## Candidate 1 — RSC Advances 2016, flash evaporation (required candidate)

- **Citation:** Haitao Xu, Yanglin Wu, Fuzong Xu, Jiabin Zhu, Chaowei Ni, Wenzhen Wang,
  Feng Hong, Run Xu, Fei Xu, Jian Huang, Linjun Wang, "Grain growth study of perovskite
  thin films prepared by flash evaporation and its effect on solar cell performance",
  *RSC Advances* 6 (2016), 48851-48857.
  DOI: 10.1039/C6RA07549E.
  (Author list verified via the FAO AGRIS bibliographic record and a citing paper's
  reference list; the author names did not render in the RSC page fetch.)
- **Open access:** Yes. *RSC Advances* is a fully open-access journal; full HTML is
  freely readable at the publisher.
- **Material / process:** MAPbI3, flash evaporation.
- **SEM figure:** Fig. 2 — (a) film grown at 10 Pa (rod-like grains, approx. 85 nm in
  length, with voids); (b)-(f) films grown at 5×10⁻³ Pa with MAI:PbI2 molar ratios
  1.5 / 1.7 / 1.9 / 2.0 / 2.1; (g) plot of average grain size versus MAI:PbI2 ratio.
- **Scale bar:** Caption does not state scale bars — UNVERIFIED.
- **Reported grain sizes:** Average grain size increases approximately linearly from
  0.2 μm to approx. 1 μm as the MAI:PbI2 ratio rises from 1.5 to 2.1 (at 5×10⁻³ Pa);
  the abstract states grain sizes larger than 500 nm are achievable with a high
  MAI:PbI2 ratio.
- **Measurement method:** Not stated in the article text (no software or counting
  method named) — UNVERIFIED.
- **Trend value:** Strong — five ratio conditions plus a pressure contrast, and Fig. 2g
  is a published average-size-vs-condition curve. Because the method is unstated, this
  paper suits trend/shape validation, not absolute-value anchoring.
- **Verified URL:** https://pubs.rsc.org/en/Content/ArticleHtml/2016/RA/c6ra07549e

## Candidate 2 — Small Science 2023, hot gas blowing (HGB)

- **Citation:** Minsung Han, Junseop Byeon, Jihun Jang, Changnyeong Hur, Gabseok Seo,
  Mansoo Choi, "Hot Gas-Blowing Assisted Crystallinity Management of Bar-Coated
  Perovskite Solar Cells and Modules", *Small Science* 3(9) (2023), article 2300069.
  DOI: 10.1002/smsc.202300069 (verified on the PubMed record). PMCID: PMC11935980;
  PMID: 40212978.
- **Open access:** Yes, CC BY 4.0; full text in PMC.
- **Material / process:** FA-based perovskite, bar-coated, hot N2 gas blowing at
  25 / 75 / 125 °C (HGB25 / HGB75 / HGB125).
- **SEM figure:** Fig. 1C-E, top-view SEM. Caption verified: "Scale bars: 500 nm."
  Fig. 1F-H are the corresponding grain-size histograms.
- **Reported grain sizes (histogram means):** HGB25 = 537.7 nm; HGB75 = 841.5 nm;
  HGB125 = 932.7 nm.
- **Measurement method (quoted):** "we calculated the grain size from SEM images using
  ImageJ software and acquired a statistical histogram with respect to the blowing gas
  temperature." (Whether the ImageJ measurement was ECD or intercept is not further
  specified.)
- **Trend value:** Three conditions, monotonic increase with blowing temperature.
- **Verified URL:** https://pmc.ncbi.nlm.nih.gov/articles/PMC11935980/
  Figure 1 image file: https://cdn.ncbi.nlm.nih.gov/pmc/blobs/2ca0/11935980/56c0b74705b0/SMSC-3-2300069-g001.jpg

## Candidate 3 — AIP Advances 2022, annealing-temperature series

- **Citation:** O. V. Oyelade, O. K. Oyewole, Y. A. Olanrewaju, R. Ichwani, R. Koech,
  D. O. Oyewole, S. A. Adeniji, D. M. Sanni, J. Cromwell, R. A. Ahmed, K. Orisekeh,
  V. C. Anye, W. O. Soboyejo, "Understanding the effects of annealing temperature on
  the mechanical properties of layers in FAI-rich perovskite solar cells",
  *AIP Advances* 12(2) (2022), 025104. DOI: 10.1063/5.0078558.
- **Open access:** Yes. *AIP Advances* is an open-access journal; full text free at
  the publisher.
- **Material / process:** FAI-rich double-cation perovskite film, annealed at
  80 / 100 / 130 / 150 / 170 °C.
- **SEM figure:** Fig. 2(a)-(e), top-view SEM for the five annealing temperatures.
- **Scale bar:** Caption does not state a scale bar — UNVERIFIED.
- **Reported grain sizes (Table I, mean ± SD):** 80 °C: 493.1 ± 135.4 nm;
  100 °C: 515 ± 154.5 nm; 130 °C: 677 ± 206.2 nm; 150 °C: 808 ± 228.3 nm;
  170 °C: 1616 ± 457.3 nm.
- **Measurement method (quoted):** "The SEM images were analyzed using ImageJ
  software (ImageJ, National Institutes of Health, Bethesda, MD, USA)."
- **Trend value:** Best quantified trend in this survey — five-point monotonic
  series with standard deviations, spanning a 3.3x range.
- **Verified URL:** https://pubs.aip.org/aip/adv/article/12/2/025104/2818999/Understanding-the-effects-of-annealing-temperature

## Candidate 4 — Nanomaterials 2024, residual strains

- **Citation:** Moulay Ahmed Slimani, Luis Felipe Gerlein, Ricardo Izquierdo,
  Sylvain G. Cloutier, "Impact of Residual Strains on the Carrier Mobility and
  Stability of Perovskite Films", *Nanomaterials* 14(16) (2024), 1310.
  DOI: 10.3390/nano14161310 — DOI string UNVERIFIED (inferred from the article
  number and figure filenames; PMCID PMC11314414 and PMID 39120415 verified).
- **Open access:** Yes, CC BY; full text in PMC and at MDPI.
- **Material / process:** CH3NH3PbI3−xClx (MAPbI3-xClx), annealed at
  50 / 70 / 80 / 90 / 110 °C.
- **SEM figure:** Fig. 4a-e, top-view SEM per temperature. Caption verified:
  "The scale bars correspond to 3 μm. (f–j) Grain size distributions extracted from
  the SEM images using ImageJ (V1.53). The blue lines show the Gaussian distribution
  that describes the data."
- **Reported grain sizes:** The text reports a maximum average grain size of 795 nm
  at 80 °C. The numeric means for the other temperatures appear only inside the
  histogram panels Fig. 4f-j and would have to be read off the figure at the
  validation stage.
- **Measurement method:** ImageJ V1.53, from SEM images (per the Fig. 4 caption).
- **Trend value:** Five conditions with a NON-monotonic trend (maximum at 80 °C) —
  useful as a check that the module reproduces a peak rather than a monotone.
- **Verified URL:** https://pmc.ncbi.nlm.nih.gov/articles/PMC11314414/

## Candidate 5 — Nanomaterials 2022, surface-confined grain growth (SCPA)

- **Citation:** "Perovskite-Surface-Confined Grain Growth for High-Performance
  Perovskite Solar Cells", *Nanomaterials* 12(19) (2022), 3352.
  DOI: 10.3390/nano12193352 (verified via the supporting-information link on the
  article page). Authors' full names UNVERIFIED (the page rendered initials only:
  S.S., I.B.S., S.A., I.M.O., et al.).
- **Open access:** Yes, CC BY; full text and SI free at MDPI.
- **Material / process:** MA0.85FA0.15PbI3. Conventional post-annealing (CPA) versus
  surface-confined post-annealing (SCPA-1/2/3), all at 130 °C; annealing times:
  CPA 15 min, SCPA-1 15 min, SCPA-2 25 min, SCPA-3 35 min.
- **SEM figure:** Fig. 2, top-view SEM: (a) CPA, (b)-(d) SCPA-1/2/3.
- **Scale bar:** Caption for the main Fig. 2 does not state a scale bar — UNVERIFIED.
  (The SI method text uses "a scale set to 1 µm" in ImageJ.)
- **Reported grain sizes (from SI Fig. S1):** CPA = 256 nm; SCPA-1 = 317 nm;
  SCPA-2 = 635 nm; SCPA-3 = 510 nm.
- **Measurement method (quoted from the SI description):** "Figure S1: Estimation of
  average grain size of the as-prepared perovskite thin-films. Using ImageJ and a
  scale set to 1 µm, the average grain size was determined by dividing line length
  by number of grains." — i.e., a segment-count intercept rule matching the
  module's frozen estimand. Sampling details (line count, directions,
  placement, fields, endpoint handling) are stated nowhere, so under spec
  §4.1 this candidate is trend/secondary only, not a numeric primary
  (methods check 2026-10-24).
- **Trend value:** Four conditions, 256-635 nm range.
- **Verified URL:** https://www.mdpi.com/2079-4991/12/19/3352
  SI: https://www.mdpi.com/article/10.3390/nano12193352/s1

## Candidate 6 — J. Mater. Chem. C 2021, FAPbI3 grain-size control

- **Citation:** "Grain size control for high-performance formamidinium-based
  perovskite solar cells via suppressing heterogenous nucleation",
  *J. Mater. Chem. C* (2021). DOI: 10.1039/D0TC04833J.
  Authors and volume/pages UNVERIFIED.
- **Open access:** PARTIALLY VERIFIED — the full HTML was freely readable at RSC on
  2026-10-24, but no CC/OA licence statement was found on the page and JMCC is a
  hybrid journal. Formal OA status UNVERIFIED; treat as free-to-read and confirm the
  licence before any redistribution of figures.
- **Material / process:** FAPbI3 (α-FAPbI3) with ED+TAP modifiers, films on glass /
  FTO / PEDOT:PSS / TiO2.
- **SEM figure:** Fig. 1 includes film morphologies and grain-size distributions.
  Caption verified: "The scale bars are 200 nm. (c) The grain size distributions of
  the control and W/ED+TAP films on the TiO2 surface."
- **Reported grain sizes (on TiO2):** control approx. 400 nm; W/ED+TAP approx.
  1300 nm; the abstract reports modified films up to approx. 1.7 μm. Distributions
  also in SI Fig. S3/S13.
- **Measurement method (quoted):** "Among these morphologies, 50 perovskite grains
  were measured by software ImageJ." (Manual measurement of 50 grains.)
- **Trend value:** Two-condition contrast of more than 3x on the same substrate.
- **Verified URL:** https://pubs.rsc.org/en/Content/ArticleHtml/2021/TC/d0tc04833j

## Candidate 7 — RSC Advances 2018, CsPbBr3 heat-spraying

- **Citation:** "Low defects, large area and high stability of all-inorganic lead
  halide perovskite CsPbBr3 thin films with micron-grains via heat-spraying process
  for self-driven photodetector", *RSC Advances* (2018). DOI: 10.1039/C8RA04558E.
  Authors UNVERIFIED.
- **Open access:** Yes. *RSC Advances* is fully open access.
- **Material / process:** CsPbBr3 films by heat spraying; micron-grain film
  (MG-CsPbBr3-TF) versus nano-grain film (NG-CsPbBr3-TF).
- **SEM figure:** Fig. 3 — (a) SEM of MG-CsPbBr3-TF, (b) its grain-size distribution
  (1-2 μm), (c) cross-section (film thickness approx. 654 nm), (d) SEM of
  NG-CsPbBr3-TF, (e) its grain-size distribution (approx. 40 nm). The abstract
  describes the micron-grain film's grains as 1-5 μm.
- **Scale bar:** Captions do not state scale bars — UNVERIFIED.
- **Measurement method:** The text refers to a "statistical distribution of grain
  size"; no software is named — UNVERIFIED.
- **Trend value:** Extreme two-condition contrast (approx. 40 nm vs 1-2 μm) — a
  coarse but powerful stress test for segmentation across size regimes.
- **Verified URL:** https://pubs.rsc.org/en/Content/ArticleHtml/2018/RA/c8ra04558e

## Candidate 8 — Scientific Reports 2024, CsPbBr3 single-source vapor deposition

- **Citation:** Kuan-Chi Yeh, Chia-Hua Chan, "High brightness and low operating
  voltage CsPbBr3 perovskite LEDs by single-source vapor deposition",
  *Scientific Reports* 14(1) (2024), 3351. DOI: 10.1038/s41598-024-54036-6
  (verified on the PubMed record). PMCID: PMC10858048; PMID: 38336869.
- **Open access:** Yes, CC BY 4.0; full text in PMC.
- **Material / process:** CsPbBr3 by single-source vapor deposition, annealed at
  room temperature / 250 / 300 / 350 / 400 °C.
- **SEM figure:** Fig. 4, top-view (and side-view) SEM. Caption verified: "(a–e)
  Correspond to room temperature, 250 °C, 300 °C, 350 °C, and 400 °C, respectively."
- **Scale bar:** Caption does not state a scale bar — UNVERIFIED.
- **Reported grain sizes:** Room temperature approx. 100 nm; 300-350 °C 1-2 μm;
  400 °C porous, uneven morphology.
- **Measurement method:** No measurement method is stated in the text — UNVERIFIED
  (the values read as visual estimates from the SEM series; use for trend only).
- **Trend value:** Five temperature conditions spanning approx. 100 nm to 1-2 μm.
- **Verified URL:** https://pmc.ncbi.nlm.nih.gov/articles/PMC10858048/

## Candidate 9 — Scientific Reports 2022, Cs2AgBiBr6 double perovskite

- **Citation:** Gnanasampanthan Abiram, Fatemeh Heidari Gourji, Selvakumar Pitchaiya,
  Punniamoorthy Ravirajan, Thanihaichelvan Murugathas, Dhayalan Velauthapillai,
  "Air processed Cs2AgBiBr6 lead-free double perovskite high-mobility thin-film
  field-effect transistors", *Scientific Reports* 12(1) (2022), 2455.
  DOI: 10.1038/s41598-022-06319-z (verified on the PubMed record).
  PMCID: PMC8844394; PMID: 35165320.
- **Open access:** Yes, CC BY; full text in PMC.
- **Material / process:** Cs2AgBiBr6 (lead-free double perovskite), solution-processed,
  air-processed; single sample condition.
- **SEM figure:** Fig. 2b, top-view SEM.
- **Scale bar:** Caption does not state a scale bar — UNVERIFIED.
- **Reported grain size / method (quoted):** "The average grain size of the film was
  also calculated by analysing the statistics of grain size in the SEM images using
  ImageJ software. Accordingly, the calculated result benchmarks the average grain
  size from the surface morphology was found to be 412 (± 44) nm."
  Caution: the same paper's 485 nm figure is an XRD Scherrer crystallite size, not
  the SEM grain size — do not conflate the two when validating.
- **Trend value:** None (single condition) — absolute-value anchor only.
- **Verified URL:** https://pmc.ncbi.nlm.nih.gov/articles/PMC8844394/

## Candidate 10 — RSC Advances 2017, CsPbBr3 PeLED films

- **Citation:** Xing-Juan Ma, Zhi-Qiang Wang, Zi-Yang Xiong, Yue Zhang, Fu-Xing Yu,
  Ping Chen, Zu-Hong Xiong, Chun-Hong Gao, "30-Fold efficiency enhancement achieved
  in the perovskite light-emitting diodes", *RSC Advances* 7(80) (2017), 50571-50577.
  DOI: 10.1039/C7RA09484A.
- **Open access:** Yes, CC BY 3.0 (licence statement verified on the article page).
- **Material / process:** Neat CsPbBr3 film, one-step spin-coating; "modified" film
  dried by pumping-away only, versus "reference" film pumped and annealed at 70 °C
  for 5 min.
- **SEM figure:** Fig. 1d (modified) and Fig. 1e (reference), top-view SEM.
- **Scale bar:** UNVERIFIED.
- **Reported grain sizes:** Average grain size approx. 100 nm (modified) versus
  approx. 110 nm (reference). Quoted text: coverage was "estimated from SEM images
  by using ImageJ software" (91.1% vs 76.3%) — ImageJ is named for the coverage
  estimate; the grain-size measurement method itself is not separately stated —
  UNVERIFIED.
- **Trend value:** Weak (two conditions, only approx. 10% contrast); main use is as a
  small-grain (approx. 100 nm) CsPbBr3 anchor in the user's own material system.
- **Verified URL:** https://pubs.rsc.org/en/content/articlelanding/2017/ra/c7ra09484a

---

## Shortlist — first validation batch (top 3)

1. **Candidate 2 — Small Science 2023 (HGB).** The most complete package: ImageJ
   named in the text, published histogram means for three conditions
   (537.7 / 841.5 / 932.7 nm), scale bars explicitly stated in the caption
   (500 nm), CC BY 4.0 with a direct PMC figure file. Start here.
2. **Candidate 3 — AIP Advances 2022 (annealing series).** ImageJ named, and the only
   candidate with a five-point monotonic trend reported as mean ± SD
   (493.1 nm at 80 °C to 1616 nm at 170 °C) — the strongest test of both the ±20%
   band and trend reproduction across the module's target size range. Only weakness:
   scale-bar presence still to be confirmed from the image itself.
3. **Candidate 5 — Nanomaterials 2022 (SCPA).** Its SI documents a linear-intercept
   counting rule in ImageJ ("dividing line length by number of grains", scale set
   to 1 µm) — the counting rule matches the module's frozen intercept estimand and
   anchors its definition. However, neither the SI nor the paper states line
   count, directions, placement, fields, or endpoint handling (Fig. S1 is a
   summary chart with no test lines drawn), so under spec §4.1 it is
   **trend/secondary only, not a numeric primary** (methods check 2026-10-24).
   Four conditions (256 / 317 / 510 / 635 nm), usable for trend validation.

**Also run in batch 1:** Candidate 1 (RSC Advances 2016 flash evaporation) for
trend/shape validation — Fig. 2g is a published average-size-vs-MAI-ratio curve over
0.2-1 μm — but do not use it as an absolute-value anchor, because its measurement
method is unstated.

Held for batch 2: Candidate 4 (non-monotonic peak test; numeric means must be read
from histogram panels), Candidate 6 (large 400 vs 1300 nm contrast, but licence
status to confirm and only 50 grains counted), Candidates 7-8 (wide-range trend
stress tests; methods unstated), Candidate 9 (single-point 412 nm anchor),
Candidate 10 (approx. 100 nm CsPbBr3 anchor; weak contrast).

## Leads NOT included (search-level only, UNVERIFIED)

- Accepted manuscript of an *Advanced Energy Materials* hysteresis paper
  (MA0.7FA0.3PbI3 with Pb(SCN)2, grain size approx. 140 nm to 1200 nm, "measured by
  ImageJ") hosted at OSTI — attractive range, but the OSTI record could not be
  re-verified on the page during this survey.
- *CrystEngComm* 2016, DOI 10.1039/C6CE02151D (MAPbI3, average grain size 1.4 μm) —
  open-access status doubtful.
- *Solar RRL* 2023, FASnI3 + TAA (291 nm to 520 nm, ImageJ) — seen only via
  ResearchGate; publisher page not verified.
