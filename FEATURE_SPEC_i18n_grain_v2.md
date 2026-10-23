# FEATURE SPEC v2 — i18n + Grain Size 모듈 (TEM Object Audit 확장)

작성 2026-10-24. v1을 대체한다 (v1 파일은 이력으로 보존). 리뷰 이력: r1(Muse) + r2(Codex Sol NOT-READY 22건, Kiro 11건, Muse 3건) findings 전부 반영. 대상 독자: 독립 리뷰어 (대화 맥락 없이 이 문서만으로 판정). 상위 문서: SPEC.md (v1.0 앱), PAPER2_ATTACHMENT.md (공개 계획), grain_validation/LITERATURE_CANDIDATES.md (문헌 후보 조사).

## 0. 범위와 불변 조건

- **vendor 분석기(tem_object_audit.py)는 동결.** 어떤 기능도 이를 수정하지 않는다. Paper 2 수치 경로 무접촉.
- grain = 신규 모듈 (분석 코어 + GUI 탭). particle PSD 경로의 코드를 import 하지 않으며, 감사(ledger) 철학만 계승한다.
- i18n = GUI 크롬만. 분석기·grain 코어의 로그/출력 문자열은 영어 고정 (문서화된 한계).
- 성공 기준은 §6 테스트 게이트와 §4 문헌 검증 판정을 모두 통과하는 것이다. 기준은 실행 전에 이 문서로 동결한다.

## 1. i18n 설계

### 1.1 메커니즘
- Qt for Python 공식 도구 사용: 문자열 추출 `pyside6-lupdate`, 컴파일 `pyside6-lrelease`, 실행 시 `QTranslator` 로드. (PyQt6의 pylupdate6이 아님을 명시.)
- 소스 언어 = **영어**. 현재 코드에 하드코딩된 한국어 UI 문자열은 영어 소스로 교체하고 한국어 카탈로그(ko.qm)가 이를 대체한다. v1.0 SPEC.md의 UI 언어 계약("Korean labels, English technical terms")은 **v1.1.0부터 본 절로 대체**된다.
- **템플릿 규칙:** 동적 문자열은 보간 후 번역이 아니라, 자리표시자(%1, %2)를 포함한 완성 템플릿을 번역한 뒤 대입한다. 문자열 연결로 문장을 조립하지 않는다.
- 언어 세트 v1: en (소스), ko, zh_CN, ja. 카탈로그 파일 추가만으로 확장 가능하게 한다.
- Qt 기본 위젯 번역(qtbase 카탈로그)은 v1에서 포함하지 않는다 (한계 명시).

### 1.2 전환 방식
- 설정(settings.json — 위치는 QStandardPaths. v1.0 SPEC.md의 "앱 옆 settings" 서술은 2026-10-23 이식성 패스로 superseded 됨. 근거: BUILD_REPORT.md의 portability pass 기록 + audit_app/__init__.py의 settings_read_path/settings_write_path 구현 + 이를 검증하는 단위 테스트)에 `locale` 키 추가. 설정 탭 콤보에서 선택, **재시작 시 적용** (v1 결정; 실시간 retranslate는 동적 문자열 보장 범위가 넓어 v1 제외).
- 미번역 키는 영어 소스로 폴백된다. 단 §6 게이트가 카탈로그 로드 자체와 핵심 문자열의 실제 번역을 assert하므로, 폴백으로 게이트를 통과할 수 없다.

### 1.3 크기·폰트
- 예상 카탈로그 언어당 수십 KB, 합계 1 MB 미만 (빌드 후 실측 기록). 폰트 번들 없음, CJK는 OS 시스템 폰트 폴백.

## 2. Grain 모듈 설계

### 2.1 대상, 측정 대상의 정의, 적격성
- v1 대상: **top-view SE-SEM** 다결정 박막 이미지 (halide perovskite 우선). STEM·BF-TEM은 범위 밖 (한계 명시).
- **측정 대상의 정의:** 이 도구가 재는 것은 SE-SEM에서 어두운 경계 네트워크(groove)로 구분되는 2차원 도메인이다. 대상 논문들의 SEM 기반 "grain size" 보고 역시 동일한 형태적 도메인을 사람이 잰 값이며, 문헌 검증(§4)은 그 값들과의 정합을 묻는 것이다. 결정학적 방위 기준의 결정립 동일성은 이 도구의 주장이 아니다.
- **적격성 규칙:** 경계 네트워크가 연속적으로 보이는 이미지만 분석 대상이다. 경계가 소실·불연속인 이미지는 분석 전에 부적격으로 기록하고 제외한다 (사유를 provenance에 남김). QC 오버레이 육안 확인이 적격성의 최종 확인이다.

### 2.2 캘리브레이션 (신규, 필수)
- 방식 (a) nm/px 직접 입력, (b) 스케일바 2점 클릭 + 바 길이 입력 (단위는 드롭다운 nm/µm).
- **유효성 규칙 (fail-closed):** nm/px는 유한한 양수여야 한다. 0 px 클릭(동일점), NaN/Inf, 0 이하 입력은 거부한다. sidecar가 깨진 형식이면 **하드 에러로 중단**하며 데이터셋 기본값으로 조용히 폴백하지 않는다. 우선순위(이미지 sidecar > 데이터셋 기본값)는 **유효한 기록 사이에서만** 적용된다.
- **오차 모델:** 각 끝점 클릭 오차 ±2 px (worst case) → 바 길이 오차 ≤ 4 px. 100 px 바 기준 4%. 바 길이 < 50 px이면 경고, < 30 px이면 그 이미지의 수치 비교 부적격 (§4.3 사전등록 제외 기준). 클릭 px 거리를 provenance에 기록한다.
- 캘리브레이션 없는 이미지는 분석 실행 불가.

### 2.3 파이프라인 (동결 파라미터, config JSON + 해시 기록)
표기: nm_per_px = 캘리브레이션 값. **d_expected_px = d_expected_nm / nm_per_px** 로 정의하고, 모든 px 단위 게이트는 이 값에서 도출한다. px 반올림은 round 후 최소 1.

1. **ROI/주석 처리 (로드 직후):** 분석 전 ROI 결정이 필수다. 명시 ROI 지정, 또는 "전체 프레임에 주석 없음" 확인을 이미지별로 기록한다. 문헌 배치에서는 ROI 등록이 §4.2 사전등록의 일부다 (선택이 아니라 필수).
2. 평탄화: 대형 σ Gaussian 배경 나눗셈 (σ = min(H,W) × 0.08). CLAHE (clip 0.01, 기본 on).
3. 경계 증거 맵: B = 0.5 × (1 − I_norm) + 0.5 × G_norm. I_norm과 G_norm은 각각 1-99 percentile 구간을 [0,1]로 rescale한 것 (정규화 규칙 동결). G = morphological gradient (footprint disk(1)).
4. 마커: B의 Otsu 이진화의 여집합에 distance transform → peak_local_max (min_distance = round(0.25 × d_expected_px)). d_expected 기본 300 nm, **배치 전체 동결** (이미지별 조정 금지).
5. Watershed: 표면 = **B 자체**, 마커 = 4번, mask = ROI 전체, connectivity = 1, compactness = 0.001.
6. 게이트: 최소 면적 = π × (0.3 × d_expected_px)² / 4 px. 이는 **ECD 하한 절단 = 0.3 × d_expected (기본 90 nm)** 임을 명시한다. 경계 접촉 결정립은 오버레이에 표시하되 ECD 통계에서 제외, N_all/N_used 병기.
7. 결정립별 측정: 면적(nm²), ECD(nm), Feret max/min, 중심, solidity.
- **실패 결과 정의:** 마커 0개 또는 게이트 후 결정립 0개 → status=no_grains_detected 로 종료하고 통계를 만들지 않는다. 상수 이미지 등 퇴행 입력도 같은 경로. CLI 종료 코드는 성공/무검출/오류를 구분한다.

### 2.4 절편법 (ASTM E112, 경계 교차 계수 단일 규약)
- 추정량: **평균 선형 절편(mean lineal intercept), 경계 교차 계수 방식** (ASTM E112-13의 intercept 방법 중 boundary-intersection 규약). L̄ = 테스트 라인 총 길이 / 라벨 전이 총수.
- **계수 규칙 (이것만 쓴다):** 라인을 따라 인접 샘플 간 라벨이 바뀌면 전이 1. 끝점 보정 없음, 삼중점 가중 없음. 삼중점은 래스터 경로가 만드는 1-2개의 전이로 자연히 셈해지며, 이 규약 선택 자체를 Methods에 명시한다. (segment 계수 규약의 0.5/1.5 규칙을 섞지 않는다.)
- 샘플링: ROI 내부를 Bresenham 래스터로 지나는 수평선 + 수직선. 격자 원점 = ROI 좌상단, 첫 라인은 ROI 경계에서 spacing/2 안쪽. spacing 기본 = ROI 단변의 1/8.
- **모집단:** 전체 필드 (경계 접촉 결정립 포함). ECD 모집단과 의도적으로 다르며 summary에 두 정의를 병기한다. 두 수치의 직접 비교·환산은 하지 않는다.
- **fail-closed:** 총 전이 수 < 30이면 status=insufficient_intercepts 로 L̄를 보고하지 않는다. 실제 전이 수를 summary에 기록한다.

### 2.5 감사 이식
- risk ranking: ECD > 1.8 × median, ECD < 0.4 × median, solidity 하위 분위. 몽타주는 기존 감사 뷰 패턴 재사용.
- **ledger 계약 (동결):** 산출물에 labels.tif (라벨 맵)를 필수 포함한다. 액션 행 스키마 = (run_id, image_key, grain_label, action, reason, review_actor), action ∈ {exclude}. grain_label은 그 run의 labels.tif 내 라벨 인덱스다. 로드 시 run_id가 현재 결과와 다르면 stale로 거부한다 (fail-closed). labels.tif가 없으면 액션을 적용할 수 없다.
- **재계산 규칙:** exclude는 **ECD 통계에만** 적용한다 (감사 전/후 두 블록을 summary에 병기, N_excluded와 사유 기록). **L̄는 필드 통계라 재계산하지 않는다** — 라벨을 지워도 실제 경계 길이는 사라지지 않기 때문이다. 원본 summary는 별도 파일로 보존한다.
- AI 감사 프롬프트는 grain 판별자 (내부 도메인 둘·neck = 병합)로 별도 작성, particle용과 혼용 금지.

### 2.6 합성 fixture (게이트 G1)
- 생성기 파라미터 동결: seed = 42, 이미지 1024×1024, Voronoi 셀, 경계 어둡기 35%, blur σ = 1.2 px, 노이즈 σ = 0.04 (정규화 강도), 명암 그라디언트 최대 15%. 생성 설정 파일과 산출물 해시를 저장한다 (fixture 자체가 버전 관리 대상).
- 스케일: 목표 ECD 중앙값 150 / 300 / 600 nm × 샘플링 1.0 / 2.5 nm/px = 6조건, 조건당 2장. 분석 config의 d_expected는 **전부 300 nm 고정**.
- **진실 모집단:** ground truth 라벨에 생산과 같은 게이트(최소 면적)와 경계 정책을 적용한 뒤, 같은 식으로 통계를 계산한다 (모집단 불일치로 완벽한 분할이 실패하는 일이 없게).
- 합격: 조건별 ECD 평균 회수 오차 ≤ 10%, L̄ 회수 오차 ≤ 10%, N_used 회수 ±10%. 전 조건 통과해야 G1 통과.
- fixture 불합격 시 문헌 배치 진행 금지.

### 2.7 코드 배치
- `audit_app/grain_core.py` (Qt 무의존 코어), `audit_app/grain_cli.py` (헤드리스 배치), `audit_app/grain_view.py` (GUI 탭 + 캘리브레이션 UI).
- grain 분석 경로는 particle 경로를 import 하지 않는다 (분석 회귀 격리). 단 i18n은 공유 GUI 코드를 편집하므로, 그 회귀 방어는 §6 전체 회귀 스위트 + 스크린샷 대조가 담당한다.

### 2.8 파라미터 출처 표
| 파라미터 | 기본값 | 출처 |
|---|---|---|
| 배경 σ | min(H,W) × 0.08 | 입자 분석기 계승, fixture 검증 |
| CLAHE clip | 0.01 | skimage 관용값, fixture 검증 |
| 경계 맵 가중 | 0.5 / 0.5 | v1 동결 상수, fixture + 문헌 사후 평가 |
| gradient footprint | disk(1) | skimage 표준 |
| marker min_distance | round(0.25 × d_expected_px) | fixture 6조건 검증 |
| d_expected | 300 nm | 후보군 범위(90 nm-1.6 µm)의 대표값, 배치 동결 |
| ECD 절단 | 0.3 × d_expected = 90 nm | 위 게이트의 귀결, 운영 범위로 명시 |
| 절편 spacing | ROI 단변 1/8 | 전이 수 ≥ 30 확보 목적 |
| risk 임계 | 1.8× / 0.4× median | 입자 doublet 판별자의 grain 대응 |
| 운영 범위 (기본 prior) | ECD 90 nm - 2 µm | 절단과 후보군에서 도출, 이 밖은 prior 재설정 + 재검증 필요 |

## 3. 구현 순서와 게이트 순서
1. grain_core + fixture + 단위 테스트 → **G1**
2. grain_cli + 문헌 배치 → **G2**
3. grain_view GUI 탭
4. i18n (문자열 동결 후)
5. 회귀 스위트 + 크로스 PC 게이트 (§6)
6. 버전 태그·릴리스 (§5) — 5를 통과한 뒤에만

## 4. 문헌 검증 프로토콜 (사전등록)

### 4.1 배치 구성
- 후보 풀: grain_validation/LITERATURE_CANDIDATES.md (10건).
- **primary 분모 (수치 비교):** Small Science 2023 HGB (ImageJ 평균 537.7 / 841.5 / 932.7 nm), AIP Advances 2022 (어닐링 5조건 493.1-1616 nm), Nanomaterials 2022 SCPA (절편법 명시, 256 / 317 / 510 / 635 nm). 조건별 이미지가 primary 단위.
- **secondary (분모 제외):** RSC Advances 2016 (측정법 미명시 — 추세만 대조). 추세 규칙: 조건 평균의 순서가 보고 순서와 완전히 일치하면 conform, 아니면 non-conform으로 기록하되 G2 판정을 단독으로 뒤집지 않고 보고서에 명시한다.
- 부적격 (측정 전 제외, §4.3 기준): 보고값 < 90 nm인 조건 (예: RSC Adv. 2018의 약 40 nm 조건), 우리가 계산하지 않는 통계를 쓴 논문, 스케일바 < 30 px.

### 4.2 이미지별 사전등록 (측정 전, 타임스탬프 고정)
- 등록표 파일 (CSV)에 측정 실행 **전에** 기록하고 파일 해시를 작업 로그에 남긴다: 논문·그림·조건, crop/ROI (패널 전체 사용이 원칙; 스케일바·캡션 밴드는 ROI에서 제외하되 그 박스를 등록), 캘리브레이션 방식과 바 px, 비교 통계 (논문 정의 일치: 평균 ECD 또는 L̄; 분포 피크가 필요한 경우 estimator = bin 폭 0.1 × median ECD인 히스토그램의 최빈 구간 중심), 보고값과 정의 인용, 제외 기준 해당 여부.
- 등록 후 crop/ROI 변경은 **프로토콜 이탈**이다: 변경 전 결과를 버리지 않고 함께 보고하고, 그 이미지의 지위는 INCONCLUSIVE로 고정한다.
- **감사는 G2에서 비활성.** 비교는 raw (감사 전) summary만 쓴다.

### 4.3 판정 기준
- 이미지 단위: PASS = |측정 − 보고| / 보고 ≤ 20%. 경계 밴드: 오차가 20% ± 캘리브레이션 불확도(§2.2) 안에 걸치면 BOUNDARY로 표시하고 PASS로 세지 않는다.
- 배치 판정: **PASS** = primary 이미지 전부 PASS이고 민감도 flip 0이며 수치 PASS 이미지가 3장 이상·2편 이상. **INCONCLUSIVE** = 불일치가 사전등록된 제외 기준 또는 BOUNDARY로만 설명되는 경우. **FAIL** = 그 외 불일치 존재. 사후 설명으로 PASS가 되는 경로는 없다.

### 4.4 동결과 민감도, 지위 전이
- config 1개를 전 배치에 동결. 논문별 조정 금지.
- 민감도: d_expected 0.7× / 1.4× 재실행. 판정이 뒤집히는 이미지는 **미검증**으로 처리해 §4.3 판정에 산입한다 (라벨만 바꾸지 않는다). 절단 이동 (63 / 126 nm)에 따른 모집단 변화는 ECD 평균 변화와 분리해 보고한다.
- config를 개정해 같은 배치를 다시 돌린 결과는 **DEVELOPMENT** 로 표기한다. 그 배치의 confirmatory 지위는 회복되지 않으며, 검증 주장은 새 배치 (다른 논문들)로만 다시 세울 수 있다.

### 4.5 실패 분류
불일치는 (a) 정의 불일치 (b) 그림 품질 (c) 분할 실패 (d) 캘리브레이션 오류로 분류해 증거와 함께 기록한다. 분류는 보고서의 설명일 뿐 §4.3 판정을 바꾸지 않는다. (c)만 알고리즘 결함으로 센다.

## 5. 버전·공개 정책
- **v1.0.0 태그 = particle 전용 코드 상태 (본 기능 착수 전 커밋)에 고정.** 본 기능은 v1.1.0. 기능 브랜치에서 개발하고 v1.0.0 트리는 무변경.
- README·스크린샷 갱신은 i18n 영어 소스화 시점에 함께 한다.

## 6. 테스트 게이트
- **G1 (fixture):** §2.6 전 조건 통과 + 단위 테스트 (캘리브레이션 유효성 규칙, 전이 계수 — 합성 라벨로 손계산 대조, ledger stale 거부, exclude 후 ECD 재계산·L̄ 불변).
- **G2 (문헌):** §4.3 판정 + §4.4 민감도 보고.
- **i18n 게이트:** 로케일별 (ko/zh_CN/ja) (i) 카탈로그 로드 성공 assert, (ii) sentinel 문자열 (설정 탭 제목 등 사전 지정 5개)이 해당 언어로 렌더됨을 assert, (iii) 카탈로그 완성도 100% (미번역 0), (iv) 로케일별 런타임 경로 스모크 (fixture 실행 → 로그·결과 헤더에 빈 문자열·깨진 문자 없음).
- **회귀:** 기존 particle 단위·스모크·E2E 전부 통과 + 5탭 스크린샷 대조.
- **크로스 PC:** 맥미니·LG 그램·맥북프로에서 동일 fixture 입력 + 동일 config 해시 manifest로 실행하고, summary 통계를 대조한다 (라벨 수 완전 일치, 통계 0.1% 이내). 릴리스 전에는 PyInstaller 패키지본으로 실행·fixture 구동 스모크를 Windows·macOS에서 각각 확인한다.

## 7. 리스크와 미결 질문
- 출판 그림 해상도 편차 → 원본 그림 파일 (출판사 제공 최고 해상도)만 사용, 썸네일·스크린샷 금지.
- 운영 범위 밖 (ECD < 90 nm) 박막은 기본 prior로 검증 주장 불가 — prior를 낮추면 fixture부터 재검증.
- 미결 (월요일 이월, 기본값으로 진행): (a) 제품명 유지 여부 — 기본값 유지. (b) 추가 언어 확대 시점 — 기본값 수요 후.
- 한계 총괄: SE-SEM의 groove 도메인 측정 (결정학적 결정립 아님), 감사 액션 exclude만, Qt 기본 위젯 영어 잔존, 언어 전환 재시작 필요, 절편은 경계 교차 규약. Methods·README에 1회 명시한다.
