# FEATURE SPEC v3 — i18n + Grain Size 모듈 (TEM Object Audit 확장)

작성 2026-10-24. v2를 대체한다 (이전 버전 파일은 이력으로 보존). 리뷰 이력: r1-r3 (Codex Sol · Kiro · Muse) findings 반영. 대상 독자: 독립 리뷰어 (대화 맥락 없이 이 문서만으로 판정). 상위·근거 문서: SPEC.md (v1.0 앱), PAPER2_ATTACHMENT.md (공개 계획), BUILD_REPORT.md (이식성 패스 기록 포함), grain_validation/LITERATURE_CANDIDATES.md (문헌 후보 조사).

## 0. 범위와 불변 조건

- **vendor 분석기(tem_object_audit.py)는 동결.** 어떤 기능도 이를 수정하지 않는다. Paper 2 수치 경로 무접촉.
- grain = 신규 모듈 (분석 코어 + GUI 탭). particle PSD 경로의 코드를 import 하지 않으며, 감사(ledger) 철학만 계승한다.
- i18n = GUI 크롬만. 분석기·grain 코어의 로그/출력 문자열은 영어 고정 (문서화된 한계).
- 성공 기준은 §6 테스트 게이트와 §4 문헌 검증 판정을 모두 통과하는 것이다. 기준은 실행 전에 이 문서로 동결한다.

## 1. i18n 설계

### 1.1 메커니즘
- Qt for Python 공식 도구 사용: 문자열 추출 `pyside6-lupdate`, 컴파일 `pyside6-lrelease`, 실행 시 `QTranslator` 로드.
- 소스 언어 = **영어**. 하드코딩된 한국어 UI 문자열은 영어 소스로 교체하고 한국어 카탈로그(ko.qm)가 이를 대체한다. v1.0 SPEC.md의 UI 언어 계약("Korean labels, English technical terms")은 **v1.1.0부터 본 절로 대체**된다.
- **템플릿 규칙:** 동적 문자열은 보간 후 번역이 아니라, 자리표시자(%1, %2)를 포함한 완성 템플릿을 번역한 뒤 대입한다. 문자열 연결로 문장을 조립하지 않는다.
- 언어 세트 v1: en (소스), ko, zh_CN, ja. 카탈로그 파일 추가만으로 확장 가능하게 한다.
- Qt 기본 위젯 번역(qtbase 카탈로그)은 v1에서 포함하지 않는다 (한계 명시).

### 1.2 전환 방식
- 설정(settings.json) 위치는 QStandardPaths. v1.0 SPEC.md의 "앱 옆 settings" 서술은 2026-10-23 이식성 패스로 superseded 됨 (근거: BUILD_REPORT.md의 portability pass 절, audit_app/__init__.py의 settings_read_path/settings_write_path, 이를 검증하는 단위 테스트). `locale` 키 추가, 설정 탭 콤보에서 선택, **재시작 시 적용** (v1 결정).
- 미번역 키는 영어 소스로 폴백되나, §6 게이트가 이를 통과시키지 않는다.

### 1.3 크기·폰트
- 예상 카탈로그 언어당 수십 KB, 합계 1 MB 미만 (빌드 후 실측 기록). 폰트 번들 없음, CJK는 OS 시스템 폰트 폴백.

## 2. Grain 모듈 설계

### 2.1 대상, 측정 대상의 정의, 적격성
- v1 대상: **top-view SE-SEM** 다결정 박막 이미지 (halide perovskite 우선). STEM·BF-TEM은 범위 밖.
- **측정 대상의 정의:** SE-SEM에서 어두운 경계 네트워크(groove)로 구분되는 2차원 도메인. 대상 논문들의 SEM 기반 "grain size" 보고 역시 동일한 형태적 도메인을 잰 값이며, 문헌 검증(§4)은 그 값들과의 정합을 묻는 것이다. 결정학적 방위 기준의 결정립 동일성은 이 도구의 주장이 아니다.
- **적격성 (분석 전 잠금):** (i) 경계 네트워크가 연속적으로 보일 것, (ii) ROI가 기공·노출 기판 없이 박막으로 완전히 덮여 있을 것 (watershed는 ROI 전체를 도메인으로 배정하므로 이 가정이 필요하다), (iii) 캘리브레이션 가능할 것. 적격 판단은 원본 그림만 보고 내려 등록표에 기록하며, 이 시점 이후에는 바뀔 수 없다. 분석 후 오버레이에서 적격성 문제가 발견되면 그 이미지는 프로토콜 이탈로 INCONCLUSIVE 처리한다 (§4.3) — 사후 제외로 FAIL을 피할 수 없다. 앱의 일반 사용에서는 적격 판단을 사용자가 provenance에 기록한다.

### 2.2 캘리브레이션 (신규, 필수)
- 방식 (a) nm/px 직접 입력, (b) 스케일바 2점 클릭 + 바 길이 입력 (단위 드롭다운 nm/µm).
- **유효성 규칙 (fail-closed):** nm/px는 유한한 양수. 0 px 클릭, NaN/Inf, 0 이하 입력 거부. sidecar가 깨진 형식이면 하드 에러로 중단하고 조용히 폴백하지 않는다. 우선순위(이미지 sidecar > 데이터셋 기본값)는 유효한 기록 사이에서만 적용된다.
- **불확도 모델:** 끝점 클릭 오차 각 ±2 px (worst case) → 바 길이 상대불확도 u = 4 / bar_px. 100 px 바에서 u = 4%. 직접 입력 방식은 데이터셋에 선언된 추정 불확도(기본 1%)를 쓴다. 클릭 px 거리와 u를 provenance에 기록한다. 바 < 50 px 경고, < 30 px이면 수치 비교 부적격 (§4 사전등록 제외 기준).
- 캘리브레이션 없는 이미지는 분석 실행 불가.

### 2.3 파이프라인 (동결 파라미터, config JSON + 해시 기록)
표기: nm_per_px = 캘리브레이션 값. **d_expected_px = d_expected_nm / nm_per_px**, 모든 px 게이트는 여기서 도출, px 반올림은 round 후 최소 1.

1. **ROI/주석 처리 (로드 직후):** 이미지별 ROI 결정 필수 — 명시 ROI 또는 "전체 프레임 주석 없음" 확인을 기록. ROI 좌표 규약은 §2.9.
2. 평탄화: 대형 σ Gaussian 배경으로 나눗셈 (σ = min(H,W) × 0.08). 배경값 ≤ 0이거나 비유한인 픽셀은 나눗셈 계수 1로 처리한다. CLAHE (clip 0.01, 기본 on). 정규화 통계는 ROI 내부에서만 계산한다.
3. 경계 증거 맵: 평탄화된 이미지 I_f에 대해 I_norm = percentile rescale(I_f), G = morphological gradient(I_f, footprint disk(1)), G_norm = percentile rescale(G), B = 0.5 × (1 − I_norm) + 0.5 × G_norm. **percentile rescale 정의:** p1·p99 구간의 선형 rescale 후 [0,1] clip. **p99 − p1 = 0이면 그 맵은 상수 0으로 두고**, 양쪽 맵이 모두 상수이면 status=no_grains_detected로 종료한다.
4. 마커: B의 Otsu 이진화의 여집합에 distance transform → peak_local_max (min_distance = round(0.25 × d_expected_px)). d_expected 기본 300 nm, 배치 전체 동결.
5. Watershed: 표면 = B 자체, 마커 = 4번, mask = ROI 전체, connectivity = 1, compactness = 0.001.
6. 게이트와 ECD 모집단: 최소 면적 = π × (0.3 × d_expected_px)² / 4 px, 즉 **ECD 하한 절단 = 0.3 × d_expected (기본 90 nm)**. 경계 접촉 결정립은 ECD 통계에서 제외, N_all/N_used 병기. 게이트 후 ECD 모집단이 비면 ECD 블록은 status=no_grains_detected (단 §2.4의 L̄는 독립적으로 보고될 수 있다).
7. 결정립별 측정: 면적(nm²), ECD(nm), Feret max/min, 중심, solidity. summary에 중앙값 ECD가 운영 상한(기본 prior에서 2 µm)을 넘으면 `operating_range: above_validated` 플래그를 단다 (차단이 아니라 표시).
- **실패 결과:** 마커 0개 → status=no_grains_detected, 통계 없음. CLI 종료 코드는 성공/무검출/오류를 구분한다.

### 2.4 절편법 (ASTM E112-13 §13, 절편 segment 계수 — Heyn)
- 추정량: **평균 선형 절편 L̄ = 테스트 라인 총 길이 / 절편 segment 가중합**. 대상 논문 SCPA의 명시 정의("line length / number of grains")와 같은 규약이다. 경계 전이 계수 방식을 쓰지 않으며, 두 규약을 섞지 않는다.
- **계수 규칙 (동결):** 라인을 따라 라벨의 최대 run이 segment다. 내부 segment = 1. 라인의 양끝 segment (라인 끝점이 결정립 내부에서 끝남) = 각 0.5. **삼중점 통과 = 1.5:** 라인 위 전이 위치에서 2×2 윈도우가 양쪽 라벨과 다른 제3의 라벨을 포함하면, 그 전이는 segment 경계 1개가 아니라 삼중점 통과로 기록하고 가중합에 0.5를 추가한다. (E112-13 §13의 segment 규약: 끝점 0.5, 삼중점 1.5.)
- 샘플링: ROI 내부를 지나는 수평선 + 수직선 (Bresenham 래스터). 격자 원점 = ROI 좌상단, 첫 라인은 ROI 경계에서 spacing/2 안쪽. spacing 기본 = ROI 단변의 1/8.
- **모집단:** 전체 필드의 모든 라벨 (ECD 게이트·경계 정책을 적용하지 않는다 — 절편은 필드 통계). ECD 모집단과 의도적으로 다르며 summary에 두 정의를 병기한다. 두 수치의 직접 비교·환산은 하지 않는다.
- **fail-closed:** segment 가중합 < 30이면 status=insufficient_intercepts로 L̄를 보고하지 않는다. 실제 가중합을 summary에 기록한다.
- 진실 대조 (fixture): 같은 루틴을 ground truth 라벨에 적용한다 (게이트 미적용).

### 2.5 감사 이식
- risk ranking: ECD > 1.8 × median, ECD < 0.4 × median, solidity 하위 분위. 몽타주는 기존 감사 뷰 패턴 재사용.
- **ledger 계약 (동결):** 산출물에 labels.tif를 필수 포함. 액션 행 = (run_id, image_key, grain_label, action, reason, review_actor), action ∈ {exclude}. 로드 시 run_id 불일치는 stale로 거부 (fail-closed). labels.tif가 없으면 액션 적용 불가.
- **재계산 규칙:** exclude는 **ECD 통계에만** 적용 (감사 전/후 두 블록 병기, N_excluded·사유 기록). **L̄는 재계산하지 않는다.** 원본 summary는 별도 파일로 보존.
- AI 감사 프롬프트는 grain 판별자 (내부 도메인 둘·neck = 병합)로 별도 작성, particle용과 혼용 금지.

### 2.6 합성 fixture (게이트 G1)
- **생성기 (완전 명세):** 이미지 1024×1024. 사이트 = 균일 무작위 점, seed는 조건별 42/43 (2장). 사이트 수 N = round(1024² / (π/4 × target_px²)), target_px = target_nm / nm_per_px. 두 번째 장은 N × 1.15. Voronoi 라벨을 만들고 경계 (라벨이 바뀌는 픽셀을 1 px 팽창)를 강도 35% 어둡게 그린다. blur σ = 1.2 px, 노이즈 σ = 0.04, 명암 그라디언트 최대 15%. 생성 스크립트는 repo에 버전 관리하고, 산출 fixture와 ground truth 라벨의 해시를 기록한다.
- 스케일: 목표 ECD 중앙값 150 / 300 / 600 nm × 샘플링 1.0 / 2.5 nm/px = 6조건 × 2장. 분석 config의 d_expected는 전부 300 nm 고정. 명목 목표는 스케일 설정용일 뿐, **진실은 ground truth 라벨에서 계산한 값**이다.
- **진실 모집단 (통계별 분리):** ECD 진실 = GT 라벨에 생산과 같은 게이트·경계 정책 적용 후 계산. L̄ 진실 = GT 라벨 전체에 §2.4 루틴 적용 (게이트 미적용).
- **합격 (이미지 단위, pooling 없음):** 각 이미지마다 ECD 평균 회수 오차 ≤ 10%, L̄ 회수 오차 ≤ 10%, N_used 회수 ±10%. 12장 전부 통과해야 G1 통과.
- fixture 불합격 시 문헌 배치 진행 금지.

### 2.7 코드 배치
- `audit_app/grain_core.py` (Qt 무의존), `audit_app/grain_cli.py`, `audit_app/grain_view.py`.
- grain 분석 경로는 particle 경로를 import 하지 않는다 (분석 회귀 격리). i18n은 공유 GUI 코드를 편집하므로 그 회귀 방어는 §6이 담당한다.

### 2.8 파라미터 출처 표
| 파라미터 | 기본값 | 출처 |
|---|---|---|
| 배경 σ · 방식 | min(H,W) × 0.08, 나눗셈 | 신규 — 입자 분석기의 고정 28 px · 뺄셈과 다름 (상대 σ·나눗셈으로 변경), fixture 검증 |
| CLAHE clip | 0.01 | skimage 관용값, fixture 검증 |
| 경계 맵 가중 | 0.5 / 0.5 | v1 동결 상수, fixture + 문헌 사후 평가 |
| gradient footprint | disk(1) | skimage 표준 |
| marker min_distance | round(0.25 × d_expected_px) | fixture 6조건 검증 |
| d_expected | 300 nm | 후보군 범위의 대표값, 배치 동결 |
| ECD 절단 | 0.3 × d_expected = 90 nm | 게이트의 귀결, 운영 범위로 명시 |
| 절편 spacing | ROI 단변 1/8 | 가중합 ≥ 30 확보 목적 |
| risk 임계 | 1.8× / 0.4× median | 입자 doublet 판별자의 grain 대응 |
| 운영 범위 (기본 prior) | ECD 90 nm - 2 µm | 절단과 후보군에서 도출, 범위 밖은 prior 재설정 + 재검증 |

### 2.9 입출력 계약
- **sidecar (이미지별, JSON):** {nm_per_px} 또는 {bar: {px, value, unit}}, source ("sidecar"|"dataset"|"manual"), uncertainty_rel. 파일명 = 이미지 파일명 + ".cal.json". 깨진 sidecar는 §2.2대로 하드 에러.
- **config (JSON):** 평탄화·CLAHE·가중·min_distance 계수·d_expected_nm·spacing_divisor·compactness·게이트 계수를 전부 명시하고 실행 시 SHA-256을 run 기록에 남긴다.
- **ROI 좌표:** 원본 이미지 픽셀 좌표, 원점 좌상단, [x0, y0, x1, y1] 반개구간.
- **CLI:** `grain_cli.py analyze --image --calibration --config --out`, `grain_cli.py fixture --config --out`, `grain_cli.py batch --registration --config --out`. 종료 코드 0 = 성공, 2 = 무검출/부족, 1 = 오류.
- **summary (JSON):** run_id, 실험 정체성 (§4.4), 이미지·ROI·캘리브레이션 (값, 방식, u), ECD 블록 {status, N_all, N_used, mean, median, sd, operating_range}, L̄ 블록 {status, L̄, segment_weight_sum, line_count}, 감사 블록 {pre, post, N_excluded}, config 해시.
- **grains.csv:** grain_label, area_nm2, ecd_nm, feret_max/min, centroid, solidity, touches_border, used, risk_flags.

## 3. 구현 순서와 게이트 순서
1. grain_core + fixture + 단위 테스트 → **G1**
2. grain_cli + 문헌 배치 → **G2**
3. grain_view GUI 탭
4. i18n (문자열 동결 후)
5. 회귀 스위트 + 크로스 PC 게이트 (§6)
6. 버전 태그·릴리스 (§5) — 5를 통과한 뒤에만

## 4. 문헌 검증 프로토콜 (사전등록)

### 4.1 배치 구성과 편입 규칙
- 후보 풀: grain_validation/LITERATURE_CANDIDATES.md (10건).
- **편입 규칙:** 논문은 Methods 원문 (SI 포함)을 읽어 측정 추정량이 확인되고 그 문장이 등록표에 인용될 때만 primary (수치 비교) 분모에 들어간다. 추정량을 확인할 수 없으면 secondary (추세만)로 강등한다. 편입·강등은 **등록 마감 시점에 확정**되며 측정 결과와 무관하다.
- 배치 1 예정: SCPA (절편법 명시 — L̄ 대조 앵커), Small Science 2023 HGB (ImageJ 평균 — 방법 검증 대상), AIP Advances 2022 (ImageJ, 5조건 — 방법 검증 대상). RSC Advances 2016은 방법 미명시로 처음부터 secondary.
- 사전 제외 (측정 전, 등록표에 체크): 보고값 < 90 nm인 조건, 우리가 계산하지 않는 통계, 스케일바 < 30 px, §2.1 적격성 불충족.

### 4.2 이미지별 사전등록 (측정 전, 타임스탬프 고정)
- 등록표 (CSV)에 측정 실행 전에 기록하고 해시를 작업 로그에 남긴다: 논문·그림·조건, 그림 파일 SHA-256, crop/ROI (§2.1 잠금), 캘리브레이션 방식과 바 px와 u, 비교 통계 (논문 정의 일치: 평균 ECD 또는 L̄; 분포 피크가 필요한 경우 estimator = bin 폭 0.1 × median ECD 히스토그램의 최빈 구간 중심), **논문의 집계 단위** (예: 여러 필드 평균인지, 보고 SD가 결정립 간 SD인지), 보고값 + 정의 인용문, 제외 기준 해당 여부.
- 등록 후 crop/ROI 변경은 프로토콜 이탈: 변경 전 결과를 함께 보고하고 그 이미지는 INCONCLUSIVE로 고정한다.
- **감사는 G2에서 비활성.** 비교는 raw summary만 쓴다.
- 집계 단위 주의: 우리는 출판된 패널 1장을 재며, 논문값이 다필드 평균이면 필드 간 변동이 오차에 섞인다. 이 한계는 등록표에 기록하고, 논문이 결정립 간 SD를 보고한 경우 우리 값이 보고 평균 ± 1 SD 안에 있는지를 보조 지표로 함께 보고한다 (판정을 바꾸지는 않는다).

### 4.3 판정 — 결정표
이미지 상태 (하나만 부여):
- **PASS:** |측정 − 보고| / 보고 ≤ 20% 이고, 아래 BOUNDARY 조건에 걸리지 않음.
- **BOUNDARY:** 상대불확도 u에 대해 구간 [r(1−u), r(1+u)] (r = 측정/보고 비율)가 0.80 또는 1.20을 포함 — 캘리브레이션 불확도 안에서 판정이 뒤집히는 경우. PASS로 세지 않는다. (캘리브레이션이 prior 게이트에 미치는 영향은 §4.4 민감도 실행으로 근사 평가함을 명시한다.)
- **FAIL:** 위 어디에도 해당하지 않는 불일치.
- **INCONCLUSIVE:** 사유 코드를 붙인다 — roi_changed / eligibility_deviation / sensitivity_flip / no_result (no_grains_detected 또는 insufficient_intercepts가 primary 이미지에서 발생).
- **추세 규칙:** primary 논문이 2개 이상 조건을 가지면, 측정된 조건 순서가 보고 순서와 일치해야 한다 (보고값 동률인 경우만 동률 허용). 순서 역전은 해당 조건들을 FAIL로 한다.

배치 판정:
- **PASS:** primary 이미지 전부 PASS + 수치 PASS 이미지 ≥ 3장 + primary 논문 ≥ 2편.
- **FAIL:** FAIL 이미지가 하나라도 있음.
- **INCONCLUSIVE:** 그 외 전부. 특히 primary 이미지 < 3장 또는 논문 < 2편이면 불일치가 없어도 INCONCLUSIVE (증거 부족)다. 사후 설명으로 PASS가 되는 경로는 없다.

### 4.4 동결 (실험 정체성)과 지위 전이
- 실험 정체성 = config 해시 + **코드 git 커밋 해시** + 그림 파일 해시 목록 + 라이브러리 버전 (numpy/scikit-image/scipy). 등록 마감 때 고정한다.
- 첫 primary 측정 이후 코드·config·이미지 중 하나라도 바뀌면 그 배치 전체가 **DEVELOPMENT** 로 강등된다. confirmatory 지위는 새 배치 (다른 논문들)로만 다시 세울 수 있다.
- 민감도: d_expected 0.7× / 1.4× 재실행. 판정이 뒤집히는 이미지는 INCONCLUSIVE (sensitivity_flip). 절단 이동 (63 / 126 nm)에 따른 모집단 변화는 ECD 평균 변화와 분리해 보고한다.

### 4.5 실패 분류
불일치는 (a) 정의 불일치 (b) 그림 품질 (c) 분할 실패 (d) 캘리브레이션 오류로 분류해 증거와 함께 기록한다. 분류는 보고서의 설명일 뿐 §4.3 판정을 바꾸지 않는다. (c)만 알고리즘 결함으로 센다.

## 5. 버전·공개 정책
- **v1.0.0 태그:** PAPER2_ATTACHMENT.md §2의 절차대로, 기능 개발 착수 전 현재 master HEAD에 단다. 이 커밋이 Paper 2 수치 생성 코드 상태이며, §6 회귀 게이트에 vendor 파일 SHA-256 대조 (SPEC.md·BUILD_REPORT.md에 기록된 동결 해시와 일치)를 포함해 동일성을 실행으로 확인한다. 본 기능은 v1.1.0, 기능 브랜치에서 개발.
- README·스크린샷 갱신은 i18n 영어 소스화 시점에 함께 한다.

## 6. 테스트 게이트
- **G1 (fixture):** §2.6 이미지 단위 전 조건 통과 + 단위 테스트 (캘리브레이션 유효성 규칙, segment 계수 손계산 대조 (끝점 0.5·삼중점 1.5 포함), 상수 이미지 no_grains 경로, percentile span 0 처리, ledger stale 거부, exclude 후 ECD 재계산·L̄ 불변, ECD 빈 모집단에서도 L̄ 보고 가능).
- **G2 (문헌):** §4.3 결정표 판정 + §4.4 민감도 보고.
- **i18n 게이트:** (i) 로케일별 카탈로그 로드 assert, (ii) sentinel = **5개 탭 제목 + 창 제목**이 각 로케일에서 해당 언어로 렌더됨을 assert, (iii) 카탈로그 완성도 100%, (iv) **정적 lint:** audit_app/*.py에서 tr()로 감싸지 않은 사용자 표시 문자열 리터럴을 검사하는 스크립트 (허용목록 파일로 예외 관리)를 통과, (v) 로케일별 런타임 경로 스모크 (fixture 실행 → 로그·결과 헤더에 빈 문자열·깨진 문자 없음).
- **회귀:** 기존 particle 단위·스모크·E2E 전부 통과 + vendor SHA-256 대조 + 5탭 스크린샷 대조.
- **크로스 PC:** 맥미니·LG 그램·맥북프로에서 동일 fixture 입력 + 동일 실험 정체성 manifest로 실행. 대조 필드를 열거한다: status (ECD·L̄ 블록 각각, 완전 일치), N_labels_total, N_used, ECD mean/median, L̄ (존재하는 경우, 상대차 0.1% 이내; 0인 필드는 양쪽 모두 0일 때만 일치로 침). **패키지 게이트:** PyInstaller 패키지본으로 (i) particle E2E fixture 실행, (ii) grain fixture 실행, (iii) 패키지 안에서 각 로케일 카탈로그를 로드해 sentinel 탭 제목 렌더를 Windows·macOS에서 각각 확인한다.

## 7. 리스크와 미결 질문
- 출판 그림 해상도 편차 → 원본 그림 파일 (출판사 제공 최고 해상도)만 사용, 썸네일·스크린샷 금지.
- 운영 범위 밖 (ECD < 90 nm 또는 > 2 µm)은 기본 prior로 검증 주장 불가.
- 미결 (월요일 이월, 기본값으로 진행): (a) 제품명 유지 여부 — 기본값 유지. (b) 추가 언어 확대 시점 — 기본값 수요 후.
- 한계 총괄: SE-SEM의 groove 도메인 측정 (결정학적 결정립 아님), ROI 완전 피복 가정, 감사 액션 exclude만, Qt 기본 위젯 영어 잔존, 언어 전환 재시작 필요, 절편은 E112 segment 규약, 문헌 비교는 단일 패널 대 다필드 평균의 집계 불일치 가능. Methods·README에 1회 명시한다.
