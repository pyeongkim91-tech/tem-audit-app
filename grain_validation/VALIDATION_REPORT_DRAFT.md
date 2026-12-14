# 문헌 검증 최종 보고서 — 초안 (DRAFT)

- 작성일: 2026-11-03
- 상태: **초안**. 본문 수치는 전부 아래 근거 기록에서 가져왔으며, 기록에 없는 사실은 쓰지 않았다.
- 진행 중 항목: 5절(전략 B 저자 문의)은 2026-11-03에 발송된 문의 3건의 회신을 기다리는 중이며, 회신 창은 2026-11-24에 닫힌다. 회신이 오면 해당 논문의 자리표시자를 채우되, 승격은 회신 전문을 파일로 보관하고 인용과 호환성 판정을 거쳐 반영한 뒤에 한다. 회신 창이 닫힐 때까지 회신이 없으면 배치 2 설계의 규칙대로 배치 1 처분이 그대로 확정되며, 그 상태로도 이 문서를 최종본으로 승격할 수 있다.
- 근거 기록: FEATURE_SPEC_i18n_grain_v132.md (§4가 판정 기준 정본), grain_validation/EXPANSION_SEARCH_PROTOCOL.md, grain_validation/LITERATURE_CANDIDATES.md, grain_validation/methods_check/METHODS_CHECK_batch1.md, grain_validation/EXPANSION_CANDIDATE_REGISTER.md, grain_validation/RERUN_SCREENING_batch1.md, grain_validation/BATCH2_DESIGN.md, grain_validation/BATCH2_CANDIDATE_REGISTER.md, grain_validation/METHODS_CHECK_batch2.md, grain-batch2/BATCH2_PROTOCOL.md, grain-batch2/strategyB_drafts.md, grain-batch2/strategyB_status.md.

## 1. 목적과 범위

이 검증의 목적은 자동 grain size 측정 모듈(top-view SEM, 다결정 박막)의 측정 절차를 하나로 고정한 프로토콜이, 출판된 문헌의 grain size 값을 사전등록된 판정 절차 그대로 재현하는지 확인하는 것이다. 판정 기준은 동결 명세 FEATURE_SPEC_i18n_grain_v132 §4가 정본이다. 논문별 보정(per-paper tuning)은 없으며, 추정량 호환이 확인되지 않은 논문은 수치 비교 분모(primary)에 들어가지 않는다.

검증은 두 배치로 진행했다. 배치 1은 초기 조사 풀 10건에서 시작해 사전등록된 확장 탐색(고정 질의 8개)을 두 차례(1차 탐색과 동결 후 재실행) 돌렸고, 배치 2는 획득 전략을 바꾼 설계(공개 분석 산출물 탐색, 방법 보고 매체 한정 탐색, 저자 문의)로 새 계보를 열었다. 두 배치 모두 검색·방법 확인 경로는 문헌 획득 단계에서 종료됐고(남은 경로는 전략 B 저자 문의뿐이며 회신 창이 열려 있다), **어느 배치도 예비 등록을 만들지 않았으므로 모듈로 문헌 그림을 측정한 기록은 존재하지 않는다.** 이 보고서의 결과는 전부 방법 확인(methods check) 단계의 기록이다.

## 2. 방법

### 2.1 판정 파이프라인 (동결 절차 요약)

1. 후보 스크리닝: 사전등록된 질의 문자열을 고정 순서로 실행하고, 반환된 결과를 반환 순서대로 전수 검토한다. 편입 판정은 방법 증거만으로 한다.
2. 방법 확인: 측정 추정량(estimator)이 확인되고 그 근거를 등록표에 인용할 수 있을 때만 primary가 된다. 확인 경로는 셋이다 — 출판 본문·SI의 진술(E1), 공개 분석 산출물(E2), 파일로 보관된 저자 회신(E3)이며, 등급 정의는 2.3절과 같다. 어느 경로로도 확인할 수 없으면 trend/secondary로 강등한다.
3. 추정량 호환표(§4.1): 면적 기반 등가원직경(ECD)은 면적 규약(임계값 분리 내부 면적, groove 제외)이 확인될 때만 우리 평균 ECD와 호환된다. 절편법은 계수 규칙뿐 아니라 테스트 라인의 방향 구성·배치·샘플링이 우리 2방향(수평·수직) 전폭 규칙과 양립함이 확인될 때만 우리 L̄와 호환된다. 경계 교차점 계수(boundary-intersection counting)는 동결된 segment 계수 추정량과 체계적으로 다른 추정량이라 호환되지 않는다. Feret, 최대직경, 수동 캘리퍼 평균은 호환이 없고, 중앙값·최빈값만 보고한 논문도 수치 primary가 될 수 없다. 취득 방식도 편입 조건이다: primary 이미지는 top-view SE-SEM 취득이라는 증거(검출기·형상을 밝힌 Methods·캡션 문장 인용)가 등록에 있어야 하고, BSE 등 다른 검출기이거나 취득 방식을 확인할 수 없는 이미지는 primary에서 제외한다. 사전 제외도 있다: ECD 보고값이 90 nm 미만이거나 2 µm를 넘는 조건, 스케일바가 30 px 미만인 패널은 추정량 확인 전에 제외한다.
4. 등록-진단-측정-finalize의 2단계 확정 절차(§4.2-§4.4)는 예비 등록이 만들어진 배치에서만 실행된다. 두 배치 모두 그 단계에 도달하지 않았다.
5. 수치 판정 단계(§4.3, 두 배치 모두 미실행): 등록이 마감된 배치에서는 조건마다 측정값을 보고값과 비교한다. 비교 구간은 캘리브레이션 불확도와 보고 정밀도에서 도출하고, 판정은 PASS/BOUNDARY/FAIL/INCONCLUSIVE의 단계로 내리며, 같은 시리즈 안에서는 조건 추세(쌍별 방향)의 재현도 함께 본다. 이 단계가 실행된 배치가 없으므로, 이 보고서에 모듈의 측정 성능에 대한 판정은 없다.

### 2.2 마감 술어 (closure predicate, 동결)

배치가 시작되려면 풀(pool) 쪽에서 다음이 전부 충족돼야 한다.

- primary 논문 2편 이상
- primary 조건 3개 이상
- ECD primary 조건 1개 이상, intercept primary 조건 1개 이상
- 조건이 2개 이상이고 동률이 아닌 평가 가능한 쌍을 1개 이상 가진 primary 시리즈 1개 이상

하나라도 충족되지 않으면 등록을 마감하지 않고 배치는 시작하지 않으며, 부족분을 기록한다. 기준 완화 경로는 프로토콜에 없다.

### 2.3 증거 등급 (배치 2 설계에서 도입)

- E1: 출판 본문(main/SI)이 추정량을 진술
- E2: 공개 분석 산출물이 추정량을 확정
- E3: 회신 전문이 파일로 보관된 저자 답변

등급은 호환 판정을 바꾸지 않고 출처만 기록한다.

## 3. 배치 1 결과

### 3.1 경과

- 초기 조사(2026-10-24): 후보 10건을 전수 조사하고 방법 확인을 수행했다.
- 확장 탐색: 사전등록 프로토콜(EXPANSION_SEARCH_PROTOCOL.md)을 동결 커밋 6538694(2026-10-28, 맥북 bare 원격에 push)로 고정한 뒤, 고정 질의 8개를 재실행해 반환 결과를 전수 스크리닝했다. 건수는 질의별 열거 합인 52건을 쓴다 — 재실행 기록의 머리말은 55건이라고 적었으나 그 파일의 질의별 열거(6, 7, 7, 6, 6, 7, 6, 7)를 합하면 52건이며, 차액 3건의 출처는 기록으로 확정할 수 없어 2026-11-03에 원기록에 정정 주를 덧붙였다.
- 방법 확인 누적: 21건(초기 조사 11건 + 확장 10건)이며, 이 집계는 재실행 기록과 확장 등록부의 기록을 그대로 따른 것이다(초기 조사 11건의 항목별 분해는 기록에 남아 있지 않다). 21건 중 20건은 전문 수준 확인이고, ACS Energy Lett. 2025 1건은 ACS paywall 때문에 전문이 아니라 초록·서지 기록 수준에서 확인했다. 예산은 확장 프로토콜 기준 40건 중 10건 사용.
- 결과: 확정된 수치 primary는 ECD 0건, intercept 0건. 마감 술어를 채울 수 없어 **배치 1은 시작하지 않았다**(예비 등록 미작성, 측정 미실시).

### 3.2 논문별 결과 (방법 확인 완료분)

| 논문 | 보고값 (기록 그대로) | 추정량 확인 결과 | 처분 |
|---|---|---|---|
| HGB, Small Science 2023 (10.1002/smsc.202300069) | 히스토그램 평균 537.7 / 841.5 / 932.7 nm (blowing 25 / 75 / 125 °C) | 본문은 "ImageJ로 계산"만 진술, SI 13쪽 전수 확인에도 방법 세부 없음. 추정량 미확인 | trend/secondary. 전략 B 대상(5절). HGB125는 논문 자체가 void·pinhole을 기록해 full-coverage 적격성도 불충족 |
| AIP Advances 2022 (10.1063/5.0078558) | Table I 493.1 ± 135.4 / 515 ± 154.5 / 677 ± 206.2 / 808 ± 228.3 / 1616 ± 457.3 nm (80-170 °C) | "ImageJ로 분석"만 진술. 추정량 미확인 | trend/secondary. 전략 B 대상(5절). 80 °C(pinhole성 결함)와 170 °C(void·crack)는 논문 자체 기록으로 적격성 문제 |
| SCPA, Nanomaterials 2022 (10.3390/nano12193352) | CPA 256 / SCPA-1 317 / SCPA-2 635 / SCPA-3 510 nm (조건 순서로 재배열한 값이다. 본문의 진술 순서는 CPA / SCPA-1 / SCPA-3 / SCPA-2 순으로 256 / 317 / 510 / 635 nm이며, 조건 순서는 비단조) | 계수 규칙은 동결 추정량과 일치함을 SI 문장으로 확인("line length / number of grains"). 그러나 Fig. S1은 요약 차트라 테스트 라인이 없고, 라인 수·방향·배치·필드 수·끝점 처리가 어디에도 없음 | trend/secondary (샘플링 미확인 시 강등이라는 §4.1 규칙 적용) |
| Slimani et al., Nanomaterials 2024 (PMC11314414) | 최대 평균 795 nm (80 °C)만 인쇄값, 나머지는 히스토그램 패널 내부에만 존재 | Fig. 4 캡션의 "ImageJ (V1.53)"가 유일한 방법 진술. 추정량 미확인 | trend/secondary. 50 °C 조건은 높은 pinhole 밀도가 논문에 기록돼 적격성 불충족 |
| ACS AEM 2025 (10.1021/acsaem.5c01652) | control-wet 217 / target-wet 245 / control-annealed 227 / target-annealed 432 nm | 본문은 ASTM-E112 intercept를 명명하나 SI 전문에 절편 절차가 전혀 없고, SI의 유일한 방법 문장은 ImageJ 추정 + Gaussian 피팅. 규약 확인 불가 | trend/secondary (사례 연구 3.3 참조) |
| JMCC 2025 (10.1039/D5TC02615F) | 354.5 / 593.1 / 472.5 / 428.9 nm (CsHCOO 0 / 3 / 7 / 10%, 비단조) | 절차가 전문에 문서화됨: ASTM E112, 무작위 기준선 20개, 경계 교차점 계수, 평균 선형 절편 | 문서화됐으나 비호환으로 primary 제외. 계수 단위(교차점)와 샘플링(무작위 20개 선)이 동결 추정량·2방향 전폭 규칙과 다름. 풀에서 가장 잘 문서화된 trend 기록 |
| RSC Advances 2015 spray (10.1039/C5RA09110A) | Table 1: 321 ± 101 / 542 ± 158 / 759 ± 200 / 1139 ± 451 nm | 전문 전수 확인에도 추정 방법 진술 없음 | primary 제외, trend/secondary 유지. 저농도 2개 조건은 논문 자체가 불완전 coverage를 기록 |
| EPJ Photovoltaics 2024 (10.1051/epjpv/2024017) | Table 2 값 존재 | 전문 어디에도 grain size 분석 절차가 없음 | primary 제외, trend 가치 약함 |
| EES 2024 nanogel (10.1039/D4EE01073F) | NG-60 1820 / NG-100 1625 / CTRL 1375 / NG-200 1270 nm | 본문·ESI 모두 분포 산출 방법 무진술 | primary 제외, trend/secondary 유지 |
| Adv. Electron. Mater. 2021 PeLET | 단일 조건, 약 100 nm (근사값) | "ImageJ로 결정"만 진술, 추정량 미특정 | primary 제외 (단일 조건 + 정밀도 도출 불가) |
| Ammonia-borane (PMC12757506) | 1.59 / 2.26 / 1.70 / 2.15 µm, 분포는 Fig. S16만 | 방법 진술 전무 | trend/secondary. 2개 조건은 ECD 사전 제외 상한(2 µm) 초과 |
| JPCL 2025 (10.1021/acs.jpclett.5c02728) | MACl 6개 조건 (SI Fig. S1) | Gwyddion 처리 + ImageJ "lateral grain dimensions" — 면적 추정량이 아니고 절편 샘플링도 무문서. SI에도 방법·수치 없음 | trend/secondary |
| ACS Energy Lett. 2025 (10.1021/acsenergylett.5c00626) | 조건별 인쇄값 없음 (ECD는 1,583장 데이터셋의 ML 특성량) | 스크린 통과 후 전문 시도에서 확인 | 제외 (조건별 보고값 요건 불충족) |
| PZT neutron irradiation (Missouri S&T) | set A 125 ± 8 nm, set B 120 ± 13 nm (집합 수준 집계만) | "IMAGEJ 입자 면적 측정, ASTM-E112에 따름"으로 추정량 계열(면적 기반)은 확인 | primary 제외 — 풀에서 가장 아까운 탈락. 조건별 값 없음, 면적 규약 미진술, set A는 표면 fluorite 제2상으로 coverage 적격성 불충족 |
| Molecules 2021 CsPbI2Br (PMC8199945) | 267-422 nm 후 272 nm | 최장·최단 직경 평균(Feret-mean)이 원문으로 문서화됨 | 비호환으로 primary 제외 |

초기 조사 풀의 나머지 후보 6건은 이렇게 기록돼 있다. RSC Advances 2016 flash evaporation, RSC Advances 2018 CsPbBr3, Scientific Reports 2024 CsPbBr3 SSVD, RSC Advances 2017 CsPbBr3 PeLED는 grain size 산출 방법의 진술이 없거나 추정량을 특정할 수 없었다. Scientific Reports 2022 Cs2AgBiBr6는 ImageJ 통계로 계산했다는 진술은 있으나 추정량이 미특정이고 단일 조건이라, trend 값이 아니라 절대값 앵커로만 기록됐다. JMCC 2021 FAPbI3는 50개 grain을 쟀다는 진술만으로 추정량을 확정할 수 없었다. 여섯 건 모두 위 표의 확정 판정을 바꾸지 않는다.

### 3.3 사례 연구

**HGB (Small Science 2023).** 조사 단계에서는 가장 완성도 높은 후보였다 — ImageJ 명시, 히스토그램 평균 3개 조건, 캡션에 scale bar 500 nm 명시, CC BY 4.0. 그러나 본문과 SI 전문 어디에도 개별 grain 크기를 어떻게 쟀는지가 없어 추정량을 확인할 수 없었고, 호환표상 ECD 수치 primary가 될 수 없었다. HGB125 조건은 논문 자체가 nonuniform coverage와 void·pinhole을 진술해, 추정량과 무관하게 적격성에서도 탈락한다. 남은 경로는 저자 확인뿐이라 전략 B 대상이 됐다(5절).

**ACS AEM 2025.** 절편 분기의 후보다. 본문이 ASTM-E112를 명명하고 조건별 값(217 / 245 / 227 / 432 nm)이 인쇄돼 있다. 그러나 SI 전문을 읽으면 절편 절차(라인 배치, 계수 규칙, 끝점 규약, 라인·grain 수)가 전혀 없고, SI의 유일한 방법 문장은 ImageJ 추정과 Gaussian 피팅이다. 라벨만으로 규약을 확인할 수 없다는 §4.1 규칙에 따라 trend/secondary로 강등됐다. 전략 B 대상이 됐다(5절).

**SCPA (Nanomaterials 2022).** 동결 절편 추정량의 앵커 논문이다. 계수 규칙 자체는 SI 문장으로 verbatim 확인됐다. 그러나 Fig. S1 실물을 Europe PMC 미러로 확보해 확인한 결과 요약 차트뿐이라 테스트 라인이 그려져 있지 않고, 샘플링 기하(방향·배치·라인 수·필드·끝점)가 본문·SI 어디에도 없었다. §4.1은 샘플링 요소 중 하나라도 미확인하면 강등이므로, 추정량 앵커로 쓸 수 있어도 수치 primary로는 들어가지 못한다.
## 4. 배치 2 결과

### 4.1 경과

- 설계(2026-11-03 동결, 프로토콜 커밋 6047810): 배치 1과 같은 판정 기준을 유지하되 획득 전략을 바꿨다. 공개 분석 산출물을 찾는 질의(A1-A6 6개), 방법 보고 매체로 한정한 질의(C1-C4 4개), Zenodo API 질의 2개를 돌리고, 확인 경로에는 증거 등급(E1-E3, 2.3절)을 도입했다. 방법 확인 예산은 25건.
- 반환 건수: 웹 질의 10개의 헤더 합계 62건과 Zenodo 40건을 합해 102건이다. 다만 C3은 헤더 7건에 열거가 6건, C4는 헤더 6건에 식별 가능한 결과가 5건이라, 식별 가능한 반환은 100건이다. 어긋난 2건의 정체와 처분은 기록으로 확정할 수 없어 2026-11-03에 등록부에 정정 주를 덧붙였다.
- 방법 확인: 스크리닝을 통과해 큐에 오른 11건을 전부 확인했다(예산 25건 중 11건). 결과는 확정 primary ECD 0건, intercept 0건으로, 마감 술어를 채울 수 없어 **배치 2도 예비 등록을 만들지 않았고** 검색·방법 확인 경로가 문헌 획득 단계에서 종료됐다.

### 4.2 논문별 결과 (방법 확인 완료분)

| ID | 논문 | 보고값 (기록 그대로) | 추정량 확인 결과 | 처분 |
|---|---|---|---|---|
| A2.2 | CsPbBr3-xIx, Solar 2026 (10.3390/solar6040039) | 어닐링 약 280 nm에서 약 820 nm(차트만), 조성 0.82 µm (x=0) → 0.50 µm (x=2), Zn 5% 1.33 µm — 전부 산문 근사 | "linear intercept method in ImageJ" 한 문장이 전부. 라인 수·방향·배치·끝점 규칙 없음, SI 없음 | trend/secondary |
| A2.6 | Dual-interface flexible PSC (NSF PAR 10416352, 원고) | 약 310 nm (양 조건이 하나의 근사값을 공유) | 절편법 + ImageJ, 약 100 grains까지만 진술. 조건별 정밀도 있는 값 자체가 없음 | 제외 (평가 가능한 조건 쌍 없음) |
| C2.6 | 6H polytype, Nat. Commun. 2024 | control 0.762 µm, 3C/6H 1.654 µm | SI Supplementary Note 4에 절차가 전문으로 문서화됨: 직선 위 경계 교차점 계수, 평균 = 라인 길이 / 교차점 수 | 문서화됐으나 비호환으로 primary 제외 (배치 1 JMCC와 같은 사유) |
| A3.1 | NH4SCN triple-cation, Nanoscale Res. Lett. 2019 (PMC6718693) | 약 312.02 / 382.95 nm | Nano Measurer로 계산했다는 진술만 있고 추정량 정의가 없다. 값도 "about" 근사 | trend/secondary |
| C2.4 | Surface chelation, Nanomaterials 2022 (PMC9501477) | 0.650 µm (pristine) → 1.25 µm (PAT-doped), Fig. 2 inset | "ImageJ로 계산"과 ImageJ 일반 설명만. 추정량(면적·절편·직경) 정의 없음 | trend/secondary |
| C4.4 | JMI 2024 ML photonic curing (J. Mater. Inf. 2024;4:35) | TA 161±61, PC03 151±52, PC25 223±84, PC04 313±121 nm | 인쇄값은 AI 분할 모델의 "average grain diameters"인데 크기 정의(면적 규약·직경 공식)가 없다. ASTM E112 비교군도 8개 무작위 라인의 교차점 계수라 호환되지 않음 | trend/secondary |
| A1.1 | JMCA 2023 carbazole SAM (10.1039/D3TA01276J) | 561.8±5.4 / 717.6±13.2 / 729.8±12.8 nm | 승인 원고 20쪽과 SI 25쪽 전수 확인에도 측정 방법 진술이 없다. PEDOT:PSS 조건은 grain 경계 pinhole이 그림에 보여 적격성도 불충족 | trend/secondary |
| A5.5 | STAM 2017 combinatorial MBE (PMC5439393) | 194 / 239 / 252 / 439 / 451 nm | "SEM 이미지에서 계산했다"는 산출 진술만. 소프트웨어·추정량·절차 전무 | trend/secondary |
| A3.5 | MCF grain regrowth, Mater. Chem. Front. 2024 (10.1039/D4QM00474D) | 167 nm (control), 554 nm (25 mM), 952 nm (35 mM); 15 mM는 히스토그램만 | 본문·SI 전수 확인에도 방법 진술 전무. 35 mM는 논문이 hole 관찰을 기록해 적격성도 불충족 | trend/secondary |
| A2.5 | GASCN tin perovskite, Solar RRL 2022 (10.1002/solr.202200088) | 197 nm (Reference), 305 nm (30% GASCN) — 스크리닝 기록의 291/520 nm는 이 논문에 없는 값으로, 방법 확인 단계에서 원기록이 정정됐다 | "ImageJ 소프트웨어로 계산" 한 문장만. 추정량 정의 없음. Reference 막은 pinhole이 많아 적격성도 불충족 | trend/secondary |
| A5.2 | Matter 2023 defect passivators (10.1016/j.matt.2023.12.003) | 160 nm (control), 220 nm (I), 150 nm (IUI), 235 nm ((IUI)3PO) | 본문과 보충 파일 2건 전수 확인에도 측정 방법 진술이 전혀 없다. 값은 SEM 그림과 함께만 제시됨 | trend/secondary |

## 5. 전략 B — 저자 문의 (진행 중)

### 5.1 설계와 규칙

전략 B는 배치 2 설계가 남긴 마지막 경로로, 배치 1에서 추정량만 확인되면 판정이 바뀔 수 있었던 near-miss 3편의 저자에게 논문당 절차 질문 1건을 보내는 것이다. 규칙은 설계에 고정돼 있다: 회신은 전문을 파일로 보관하고, 메일에서 인용 허락을 구한 경우에만 증거(E3)가 되며, 의역은 증거가 되지 않는다. 회신 창은 발송 후 3주로 2026-11-24에 닫히고, 2주 시점인 2026-11-17에 리마인더 1회를 보낸다. 창이 닫힐 때까지 회신이 없으면 그 논문의 배치 1 처분이 그대로 선다.

### 5.2 발송 기록 (2026-11-03, 전부 pyeongkim@snu.ac.kr에서 발송)

| ID | 논문 | 수신인 | 언어 | 묻는 것 |
|---|---|---|---|---|
| B2 | HGB, Small Science 2023 (10.1002/smsc.202300069) | 최만수 교수 (서울대학교) | 한국어 | ImageJ로 개별 grain 크기를 어떤 추정량으로 계산했는지 |
| B1 | ACS AEM 2025 (10.1021/acsaem.5c01652) | Peter Chen 교수 (NCKU) | 영어 | ASTM-E112 절편 절차의 라인 배치·계수 규칙·끝점 규약 |
| B3 | AIP Advances 2022 (10.1063/5.0078558) | W. O. Soboyejo 교수 (WPI) | 영어 | ImageJ 분석의 추정량과 절차 |

발송 상태의 정본은 grain-batch2/strategyB_status.md다.

### 5.3 논문별 자리표시자

- **B2 HGB**: [회신 대기] 회신으로 추정량이 확인되면 ECD 호환 판정을 갱신한다. 단, HGB125 조건은 논문 자체가 void·pinhole을 기록해 추정량과 무관하게 primary가 되지 않는다.
- **B1 ACS AEM 2025**: [회신 대기] 회신으로 절편 샘플링 규약이 확인되면 intercept 호환 판정을 갱신한다.
- **B3 AIP Advances 2022**: [회신 대기] 회신으로 추정량이 확인되면 호환 판정을 갱신한다. 단, 80 °C와 170 °C 조건은 논문 자체 기록의 결함 때문에 추정량과 무관하게 적격성 문제가 남는다.

## 6. 결론

두 배치를 합하면 방법 확인은 32건(배치 1 21건, 배치 2 11건)이고, 확정된 수치 primary는 ECD 0건, intercept 0건이다. 마감 술어를 채운 배치가 없어 예비 등록·측정·수치 판정은 한 번도 실행되지 않았다. 기준을 완화한 적은 없다.

현재 기록으로 가능한 가장 강한 주장은 이것이다: 이 모듈이 문헌 수치로 검증됐다고 말할 수는 없지만, 검증이 시작되지 못한 원인이 모듈의 측정 실패가 아니라, 조사한 논문들이 추정량과 샘플링 규약을 보고하지 않은 데 있다는 점은 두 배치의 전수 기록으로 입증됐다. 절편 규약이 문서화된 논문은 둘 다(JMCC 2025, C2.6) 경계 교차점 계수라 동결 추정량과 체계적으로 달랐고, 규약이 문서화된 나머지 사례(Molecules 2021의 Feret-mean)도 호환이 없었으며, 그 밖의 논문은 규약 자체를 확인할 수 없었다.

남은 경로는 전략 B 회신뿐이며 창은 2026-11-24에 닫힌다. 무응답으로 닫히면 동결 설계 안에서 문헌 수치 검증 경로는 소진되고, 그다음 판단은 설계를 바꿀 것인지의 문제로 넘어간다 — 이 보고서의 범위 밖이다.
