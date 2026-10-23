# FEATURE SPEC v31 — i18n + Grain Size 모듈 (TEM Object Audit 확장)

작성 2026-10-24. v30을 대체한다 (이전 버전은 이력으로 보존). 리뷰 이력: r1-r31 (Codex Sol · Kiro · Muse) findings 반영. 대상 독자: 독립 리뷰어 (대화 맥락 없이 이 문서만으로 판정). 상위·근거 문서: SPEC.md (v1.0 앱), PAPER2_ATTACHMENT.md (공개 계획), BUILD_REPORT.md (이식성 패스 기록 포함), 앱 repo 루트 기준 grain_validation/LITERATURE_CANDIDATES.md (문헌 후보 조사).

## 0. 범위와 불변 조건

- **vendor 분석기는 동결.** vendor/tem_object_audit.py의 SHA-256 = `0e618f268107da49188ee657b8aab0b02d33e958a0e2828ec587dfae12e0bdf5` (2026-10-24 실측). 어떤 기능도 이를 수정하지 않으며, §6 게이트가 이 해시와 대조한다. Paper 2 수치 경로 무접촉.
- grain = 신규 모듈 (분석 코어 + GUI 탭). particle PSD 경로의 코드를 import 하지 않으며, 감사(ledger) 철학만 계승한다.
- i18n = GUI 크롬만. 분석기·grain 코어의 로그/출력 문자열은 영어 고정 (문서화된 한계).
- 성공 기준은 §6 테스트 게이트와 §4 문헌 검증 판정을 모두 통과하는 것이다. 기준은 실행 전에 이 문서로 동결한다.
- **버전 관리 규칙의 대체:** SPEC.md 말미의 "commit/push 금지"는 v1.0 구축 세션 한정 지시였다. 본 기능 작업에서는 코드·등록 패키지를 repo에 커밋하고 §5의 태그와 §4.2의 등록 push를 수행한다 (공개 전환·Zenodo는 투고 시점 절차로 종전과 같다).

## 1. i18n 설계

### 1.1 메커니즘
- Qt for Python 공식 도구: 추출 `pyside6-lupdate`, 컴파일 `pyside6-lrelease`, 실행 시 `QTranslator` 로드.
- 소스 언어 = **영어**. 하드코딩된 한국어 UI 문자열은 영어 소스로 교체하고 한국어 카탈로그(ko.qm)가 이를 대체한다. v1.0 SPEC.md의 UI 언어 계약은 **v1.1.0부터 본 절로 대체**된다.
- **템플릿 규칙:** 동적 문자열은 자리표시자(%1, %2)를 포함한 완성 템플릿을 번역한 뒤 대입한다. 문자열 연결로 문장을 조립하지 않는다.
- 언어 세트 v1: en (소스), ko, zh_CN, ja.
- **탭 구성 (영어 소스, 동결):** Dataset · Run · Results · Audit · Grain (5개). 창 제목 = "TEM Object Audit".
- Qt 기본 위젯 번역(qtbase 카탈로그)은 v1에서 포함하지 않는다 (한계 명시).

### 1.2 전환 방식
- 설정 파일의 위치는 QStandardPaths이며 파일명·마이그레이션 계약은 BUILD_REPORT.md portability 절과 현 구현(audit_app/__init__.py)이 정본이다 (v1.0 SPEC.md의 "앱 옆 settings" 서술은 superseded). `locale` 키 추가, 설정 탭 콤보에서 선택, **재시작 시 적용** (v1 결정).
- 미번역 키는 영어 소스로 폴백되나, §6 게이트가 이를 통과시키지 않는다.

### 1.3 크기·폰트
- 예상 카탈로그 언어당 수십 KB, 합계 1 MB 미만 (빌드 후 실측 기록). 폰트 번들 없음, CJK는 OS 시스템 폰트 폴백.

### 1.4 표시 표면 분류와 문자열 생성 규칙 (게이트의 기준)
- **번역 대상 표면:** 창·탭 제목, 버튼·메뉴 라벨, 설정 라벨, GUI 코드가 작성하는 대화상자 제목·본문, GUI 코드가 작성하는 결과·감사 헤더, 템플릿 상태 메시지.
- **raw 표면 (영어 설계, 번역 검사 제외):** 서브프로세스 stdout/stderr 스트림, 데이터 파일에서 온 CSV·표 셀 내용, vendor·코어 로그 라인, 파일 경로.
- **생성 규칙:** GUI 모듈에서 표시 표면에 도달할 수 있는 모든 문자열은 변수를 거치든 직접 전달하든 **생성 시점에 tr()로 만든다**. 코어 (grain_core 등)는 에러를 코드 필드를 가진 예외로 올리고, GUI는 코드 → 번역 템플릿으로 매핑해 대화상자에 표시한다 (코어 예외 원문을 대화상자 본문에 그대로 넣지 않는다; 원문은 raw 로그 영역에만 둔다).
- **구성 규칙 (lint의 정본):** 표시 표면이 소비하는 문자열을 만드는 모듈 안에서 표시 가능한 문자열 리터럴은 **tr() 호출 내부에서만** 등장할 수 있다. **검사 대상 집합은 기본-포함이다:** audit_app 패키지의 모든 모듈이 기본으로 검사 대상이며, 표시 문자열을 만들지 않는 모듈만 사유와 함께 제외 목록에 올린다 — 새 모듈은 자동으로 검사에 들어오므로 수동 manifest 누락으로 검사가 빠지는 경로는 없다. 표시 문자열을 반환하는 헬퍼도 이 규칙을 따르므로 변수 경유 우회가 구조적으로 막힌다. 리터럴 자체의 예외는 파일별 예외 목록에 사유와 함께 기재한다 (Qt objectName, 스타일시트, 내부 식별자 등 비표시 리터럴). **예외는 표시 sink에 도달할 수 없는 리터럴에만 허용된다** — sink로 전달되는 값은 예외 없이 TranslatedText여야 한다 (§1.4 sink 규율). §6의 lint는 AST로 이 규칙을 검사한다. 런타임 스모크는 번역 대상 표면만 검사한다.
- **오류 코드 레지스트리:** 코어가 올리는 오류 코드는 레지스트리 파일에 전수 등록하고, GUI의 코드→템플릿 매핑은 이 레지스트리를 정본으로 한다. §6 게이트는 레지스트리의 모든 코드가 모든 로케일 카탈로그에 템플릿을 가지는지 assert한다 (동적 문자열 중 가장 위험한 오류 경로를 전수 검사로 닫는다).
- **표면 인벤토리 (자동 도출):** 번역 대상 표면의 전수 목록은 수동 파일이 아니라 게이트 실행 시점에 도출한다 — audit_app 패키지의 모든 QWidget/QDialog 서브클래스를 introspection으로 열거하고, 상태·오류 템플릿 레지스트리를 합친 것이 스모크 대상이다. 새 대화상자는 코드에 추가되는 즉시 자동으로 검사 대상이 된다. **호출 지점 인벤토리 (클래스 열거의 보완):** QMessageBox 정적 호출처럼 서브클래스를 만들지 않는 표시 경로는 AST 스캔으로 호출 지점을 열거해 각각 트리거 이벤트 경로와 함께 등록한다 — 같은 클래스를 쓰는 서로 다른 호출도 별개 표면이다. **완결성의 본체는 sink 타입 lint다** (번역 sink에 raw 문자열이 닿을 수 없으므로 새 표시 경로는 tr()을 거치지 않으면 게이트를 통과하지 못한다); 인벤토리는 스모크 커버리지의 장부다.
- **sink 타입 규율 (이원화):** sink는 두 부류다. **번역 sink** (라벨·제목·탭·대화상자 본문 등 GUI가 작성하는 표시)에는 전용 타입 **TranslatedText** 만 전달한다 — 이 타입은 tr() 팩토리만 생성할 수 있다. **raw sink** (로그 append, 데이터 표 셀, 경로 표시 등 §1.4 raw 표면)에는 전용 타입 **RawText** 만 전달한다 — 데이터·서브프로세스 출력·파일 내용을 명시적으로 감싼 값만 이 타입이 된다. lint는 sink 호출 지점의 부류와 인자 타입의 정합을 검사하고, 테스트 빌드에서는 런타임 assert로 부류가 어긋난 표시를 실패시킨다. 데이터 기반 내용은 번역 템플릿의 인자로 들어가거나 raw sink로만 표시된다.

## 2. Grain 모듈 설계

### 2.1 대상, 측정 대상의 정의, 적격성
- v1 대상: **top-view SE-SEM** 다결정 박막 이미지 (halide perovskite 우선). STEM·BF-TEM은 범위 밖.
- **측정 대상의 정의:** SE-SEM에서 어두운 경계 네트워크(groove)로 구분되는 2차원 도메인. 문헌 검증은 대상 논문들이 SEM 이미지에서 잰 "grain size"와 우리 측정값의 정합을 묻는 것이며, 논문이 SEM 도메인을 쟀는지는 등록 단계에서 Methods 문장으로 확인한다 (§4.1). 결정학적 방위 기준의 결정립 동일성은 주장하지 않는다. **위상과 면적의 분리:** watershed 라벨은 도메인 위상 (어느 픽셀이 어느 도메인에 속하는가)을 정하지만, 면적·ECD 통계는 groove로 판정된 픽셀을 제외하고 센다 (§2.3 6-7번) — 임계값 기반 측정 (ImageJ 류)이 groove를 배경으로 제외하는 것과 같은 측정 대상을 겨냥한다.
- **적격성 (분석 전 잠금):** (i) 경계 네트워크가 연속적으로 보일 것, (ii) ROI가 기공·노출 기판 없이 박막으로 완전히 덮여 있을 것 (watershed는 ROI 전체를 도메인으로 배정하므로 필요), (iii) 캘리브레이션 가능할 것. 판단은 원본 그림만 보고 등록표에 기록하며 이후 바꿀 수 없다. 분석 후 오버레이에서 적격성 문제가 발견되면 프로토콜 이탈로 처리한다 (§4.3 우선순위).

### 2.2 캘리브레이션 (신규, 필수)
- 방식 (a) nm/px 직접 입력, (b) 스케일바 2점 클릭 + 바 길이 입력 (단위 드롭다운 nm/µm).
- **유효성 규칙 (fail-closed):** nm/px는 유한한 양수. 0 px 클릭, NaN/Inf, 0 이하 입력 거부. 깨진 sidecar는 하드 에러로 중단하고 조용히 폴백하지 않는다. **sidecar 파일이 존재하는데 유효성 검사를 통과하지 못하면 (파싱 실패·이미지 결합 불일치·끝점 거리 불일치 포함) 하드 에러다 — 데이터셋 기본값으로 폴백하지 않는다. 폴백 (기본값 사용)은 sidecar 파일이 없을 때만 일어난다.**
- **불확도 모델:** 끝점 클릭 오차는 각 ±2 px을 **가정한 상한**이며, 실측량은 바 길이 bar_px다. 상대불확도 u = 4 / bar_px. 직접 입력 방식은 데이터셋에 선언된 추정 불확도 (기본 1%, UI 선언값 — **문헌 배치 판정에는 쓰지 않는다**; 배치 캘리브레이션은 전부 바 클릭 방식). **모든 u는 유한하고 0 ≤ u < 1이어야 하며, 위반 시 캘리브레이션 하드 에러**로 중단한다. 클릭 px 거리와 u를 provenance에 기록한다. 바 < 50 px 경고, < 30 px이면 수치 비교 부적격.
- 캘리브레이션 없는 이미지는 분석 실행 불가.
- **데이터셋 기본값 스키마 (sidecar와 별개):** 데이터셋 폴더의 calibration.json = {nm_per_px 또는 bar 기술 (px, value, unit), declared_uncertainty_rel, scope: "dataset"} — 이미지 결합 필드 (image_sha256·크기·끝점)는 **없다**. 적용 규칙: sidecar가 없는 이미지에만 적용되고, 적용 사실과 기본값 해시를 run provenance에 기록한다. 검증은 §2.2 유효성 규칙 (유한한 양수·u 범위)을 그대로 적용한다. **batch는 데이터셋 기본값을 쓰지 않는다** (§2.9 batch 캘리브레이션 강제 — 행별 sidecar 필수).

### 2.3 파이프라인 (동결 파라미터, config JSON + 해시 기록)
표기: nm_per_px = 캘리브레이션 값. **d_expected_px = d_expected_nm / nm_per_px**, 모든 px 게이트는 여기서 도출, px 반올림은 round 후 최소 1.
**도메인 규칙: 1번 이후 모든 연산 (필터·CLAHE·gradient·Otsu·EDT·watershed·통계)은 ROI로 잘라낸 배열 위에서만 수행한다.** 아래 H, W는 ROI의 높이·너비다.

0. **입력 변환 (동결):** skimage.io.imread로 로드한다. **정규화를 먼저 한다:** 정수형 배열은 img_as_float로 채널별 [0,1] float로 변환하고, 원본 dtype이 float인 경우는 img_as_float가 값을 그대로 통과시키므로 모든 값이 유한하고 [0,1] 범위일 때만 허용하며 하나라도 벗어나면 하드 에러다 (조용한 정규화로 다른 이미지를 만들지 않는다). 그 다음 색상 변환: 2차원 배열은 그대로, RGB는 **명시 공식 luma = 0.299·R + 0.587·G + 0.114·B (ITU-R BT.601, [0,1] 채널에 적용)** 로 변환한다 — skimage rgb2gray는 BT.709 가중이라 위임하지 않고 공식을 직접 계산한다. RGBA의 알파 합성은 [0,1] 공간에서 검정 위에 합성한 뒤 luma를 적용한다. 팔레트·기타 모드는 RGB로 변환한 뒤 같은 경로. 이 변환을 적용할 수 없는 파일은 하드 에러. 허용 포맷: PNG·TIFF·JPEG·BMP의 그레이스케일/RGB/RGBA/팔레트.
1. **ROI/주석 처리 (로드 직후):** 이미지별 ROI 결정 필수 — 명시 ROI 또는 "전체 프레임 주석 없음" 확인을 기록 (§2.9의 ROI 입력 파일). 좌표 규약은 §2.9.
2. 평탄화 (단계별 범위 동결): D = I / Gaussian 배경 (σ = min(H,W) × 0.08; 배경값 ≤ 0이거나 비유한인 픽셀은 계수 1). I_n0 = percentile rescale(D) ∈ [0,1]. **I_f = CLAHE(I_n0)** — 파라미터 전부를 config에 동결한다: clip_limit = 0.01, kernel_size = (max(8, H//8), max(8, W//8)), nbins = 256 (기본 on; CLAHE 입력은 [0,1] float라 skimage 범위 규약을 만족한다. off면 I_f = I_n0).
3. 경계 증거 맵: I_norm = percentile rescale(I_f), G = morphological gradient(I_f, disk(1)), G_norm = percentile rescale(G), B = 0.5 × (1 − I_norm) + 0.5 × G_norm. percentile rescale = ROI 배열의 p1·p99 구간 선형 rescale 후 [0,1] clip. **p99 − p1 = 0이면 그 맵은 상수 0. B의 span (max − min)이 0이면 status=no_grains_detected로 종료한다** (한쪽 맵만 상수여도 B가 상수가 될 수 있어, 종료 판정은 B 자체로 한다).
4. 마커와 groove 마스크: B의 Otsu 임계 t_B (ROI 배열에서 계산)를 고정한다. **groove_mask = (B > t_B)** — 경계 네트워크로 판정된 픽셀 집합이며 6-7번의 면적 계수에서 제외된다. 마커: 경계 네트워크의 여집합인 (B ≤ t_B) 영역에 distance transform → peak_local_max (min_distance = round(0.25 × d_expected_px), exclude_border = False). **마커 라벨 영상 구성:** 반환된 피크 좌표들을 (y, x) 사전순으로 정렬하고, 정렬 순서대로 1부터 라벨을 부여한 단일 픽셀 시드들로 라벨 영상을 만든다 (plateau 처리는 skimage peak_local_max의 문서화된 동작을 그대로 따르며, 같은 좌표 중복은 라이브러리가 반환하지 않는다). d_expected 기본 300 nm, 배치 전체 동결.
5. Watershed: 표면 = B, 마커 = 4번의 라벨 영상, mask = ROI 전체, connectivity = 1, compactness = 0.001.
6. 게이트와 ECD 모집단: **결정립 면적 = 그 라벨의 픽셀 중 groove_mask에 속하지 않은 픽셀 수** (이하 모든 면적·ECD·게이트는 이 groove 제외 면적 기준). 최소 면적 = π × (0.3 × d_expected_px)² / 4 px, 즉 **ECD 하한 절단 = 0.3 × d_expected (기본 90 nm)**. **N_all = 최종 라벨 맵의 라벨 수 (게이트 전). N_used = 면적 게이트를 통과하고 경계에 닿지 않은 라벨 수.** ECD 통계는 두 모집단 변형으로 계산한다 — border_excluded (N_used, 기본)와 border_included (게이트 통과 + 경계 접촉 포함) — §4 비교는 등록된 모집단을 쓴다. N_used = 0이면 border_excluded 블록 status=no_grains_detected (L̄ 블록은 독립). **최소 표본 (사전등록): 어느 모집단이든 N < 30이면 그 블록은 status=insufficient_grains로 통계를 보고하지 않는다** (평균 비교의 최소 표본 — §4.3 단계 A의 무결과로 취급된다). summary는 이미지별 **groove 면적 비율** (groove_mask 픽셀 수 / ROI 픽셀 수)도 기록한다 — §4.1 면적 규약 호환 판단의 근거를 수치로 남기기 위해서다.
7. 결정립별 측정: 면적(nm², groove 제외), ECD(nm, groove 제외 면적에서), feret_diameter_max, axis_major/minor_length, solidity (이상 세 가지는 전체 라벨 영역에 대한 skimage regionprops 정의 — 형상 기술자이며 게이트·비교 통계가 아니다), 중심 = **원본 이미지 픽셀 좌표 (x, y)** (ROI 오프셋 반영). 중앙값 ECD가 선언 prior 상한(기본 2 µm)을 넘으면 summary에 `operating_range: above_declared_prior` 플래그 (차단이 아니라 표시이며, 실증된 검증 커버리지는 §6 검증 보고서가 따로 명시한다).
- **실패 결과:** 마커 0개 → status=no_grains_detected. 종료 코드 규칙은 §2.9.

### 2.4 절편법 (plain segment 계수)
- 추정량: **평균 선형 절편 L̄ = 테스트 라인 총 길이 / 가로챈 결정립 segment 총수.** segment = 라인을 따라 같은 라벨이 이어지는 최대 run이며, 양끝 run도 1로 센다 (plain 계수). 이는 배치 앵커 논문 SCPA가 명시한 정의("dividing line length by number of grains")와 같은 형태다. ASTM E112-13 §13의 끝점 0.5·삼중점 1.5 가중은 **적용하지 않으며**, 그 가중을 적용한 변형과의 차이는 한계로 명시한다 (규약 혼합 금지). 이 연산 정의를 본 절이 정본으로 동결한다.
- 샘플링: spacing_px = max(1, round(min(H,W)/8)). 수평선은 **y_k = spacing_px // 2 + k × spacing_px** (전부 정수 연산 — 반올림 중복선을 만들지 않는다; k = 0, 1, …; y_k < H인 동안), 각 라인은 x ∈ [0, W) 전폭을 샘플한다. 수직선은 전치 (x_k, y ∈ [0, H)). 라인 길이 = 샘플 픽셀 수 × nm_per_px. (E112가 권하는 4방향 이상·등방 가정은 비등방 박막에서 한계로 명시한다.)
- **모집단:** 전체 필드의 모든 라벨 (ECD 게이트·경계 정책 미적용 — 절편은 필드 통계). ECD 모집단과 의도적으로 다르며 summary에 두 정의를 병기한다. 두 수치의 직접 비교·환산은 하지 않는다.
- **fail-closed:** segment 총수 < 50이면 status=insufficient_intercepts로 L̄를 보고하지 않는다 (E112의 최소 계수 규모에 맞춘 임계). 실제 총수를 summary에 기록한다.
- 진실 대조 (fixture): **생산 루틴이 아니라 테스트 측 독립 참조 구현으로** GT 라벨에서 계산한다 (게이트 미적용) — 생산 코드와 진실이 같은 결함을 공유해 G1이 공허해지는 것을 막는다. ECD 진실도 마찬가지로 GT 라벨 기하 (픽셀 계수 면적)에서 테스트 측 코드로 계산한다.

### 2.5 감사 이식
- risk ranking: ECD > 1.8 × median, ECD < 0.4 × median, solidity 하위 10% (10th percentile 미만). 몽타주는 기존 감사 뷰 패턴 재사용.
- **ledger 계약 (동결):** 산출물에 labels.tif 필수 포함. **run_id는 내용 파생 ID다:** run_id = SHA-256(이미지 해시 ‖ ROI 파일 해시 ‖ 캘리브레이션 해시 ‖ config 해시 ‖ 코어 해시 ‖ labels.tif 해시)의 앞 16 hex — 같은 ID는 같은 입력·같은 분할에서만 나온다. 액션 행 = (run_id, image_key, grain_label, action, reason, review_actor), action ∈ {exclude}. 로드 시 현재 실행에서 재계산한 run_id와 ledger의 run_id가 다르면 stale로 거부 (fail-closed). labels.tif가 없으면 액션 적용 불가.
- **재계산 규칙:** exclude는 **ECD 통계에만** 적용 (감사 전/후 두 블록 병기, N_excluded·사유 기록). **L̄는 재계산하지 않는다.** 원본 summary는 별도 파일로 보존.
- AI 감사 프롬프트는 grain 판별자 (내부 도메인 둘·neck = 병합)로 별도 작성, particle용과 혼용 금지. **AI 응답 계약:** 제안은 grain_label 단위로 반환되며 (decision: keep | suggest_exclude + reason), 어디까지나 제안이다 — ledger에 기록되는 것은 사람이 확정한 exclude뿐이며, 파싱은 기존 ai_audit의 방어적 JSON 추출 규약을 그대로 따른다.

### 2.6 합성 fixture (게이트 G1)
- **생성기 (완전 명세):** 난수 = numpy.random.default_rng(seed), seed는 조건별 42/43 (2장). 필드 한 변 F = 64의 배수로 올림한 max(1024, 6 × target_px) px, target_px = target_nm / nm_per_px. 사이트 = 균일 무작위 점, 사이트 수 N = round(F² / (π/4 × target_px²)), 두 번째 장은 N2 = round(N × 1.15). 라벨 = 각 픽셀을 유클리드 최근접 사이트에 배정 (Voronoi 래스터화). 경계 = 4-연결 이웃과 라벨이 다른 픽셀을 disk(1)로 팽창한 영역. **초기 강도 = 전 픽셀 1.0에서 시작해, 연산 순서 고정:** (1) 경계 영역 강도 × 0.65, (2) 명암 그라디언트 (+x 방향 선형 램프 1.00 → 0.85) 곱셈, (3) Gaussian blur σ = 1.2 px, (4) 정규분포 노이즈 σ = 0.04 가산, (5) [0,1] clip. 생성 스크립트는 repo에 버전 관리하고, 산출 fixture와 ground truth 라벨의 해시를 기록한다.
- **fixture 기준선 (canonical baseline):** fixture 이미지·GT 라벨·생성기 코드·**평가 코드 (테스트 측 GT 통계·객체 매칭·합격 판정 코드)** 의 해시를 FIXTURE_BASELINE 파일에 고정해 repo에 둔다. G1은 실행 전에 현재 fixture 산출물·생성기·**평가 코드**의 해시를 전부 기준선과 대조한다 — 하나라도 불일치하면 G1은 무효이며, 기준선을 바꾸려면 명시적인 기준선 갱신 커밋 (사유 기재)이 필요하고 갱신 이전의 G1 통과 주장은 소급해 무효가 된다.
- **fixture 유효성:** 조건별 ground truth에서 ECD 두 모집단 모두 N ≥ 30이어야 한다 (§2.3의 최소 표본과 정합). **결정적 확대 규칙:** 미달이면 필드 크기 F를 1.5배 단계로 키우고 (같은 시드, ceil64 재적용) 재생성해 재검사하며, F가 16384를 넘으면 그 조건의 fixture는 무효다 — 판정으로 우회하지 않는다. 확대 단계와 최종 F는 FIXTURE_BASELINE에 기록한다. **예측 쪽이 insufficient_grains가 되면 그 이미지는 G1 실패다** (무결과로 빠져나갈 수 없다).
- 스케일: 목표 ECD 중앙값 150 / 300 / 600 nm × 샘플링 1.0 / 2.5 nm/px = 6조건 × 2장. 분석 config의 d_expected는 전부 300 nm 고정. 명목 목표는 스케일 설정용이며 **진실은 ground truth 라벨에서 계산한 값**이다.
- **진실 모집단 (통계별 분리):** ECD 진실 = GT 라벨에 생산과 같은 게이트·경계 정책 적용 후 테스트 측 코드로 계산하되, **면적은 생성기가 기록한 실제 경계 마스크 (어둡게 칠한 픽셀들)를 제외하고 센다** — 생산의 groove 제외 의미론과 같은 대상을, 탐지기가 아닌 생성기의 지식으로 계산하므로 탐지 오류가 회수 오차로 드러난다 (border_excluded와 border_included 두 변형 모두). L̄ 진실 = GT 라벨 전체에 §2.4 정의의 테스트 측 독립 참조 구현 적용 (게이트 미적용).
- **합격 (이미지 단위, pooling 없음):** 각 이미지마다 ECD 평균 회수 오차 ≤ 10% (두 모집단 변형 모두), L̄ 회수 오차 ≤ 10%, 두 모집단의 N 회수 ±10%. **객체 수준 검증 (두 모집단 각각):** 예측과 GT의 해당 모집단 라벨 사이 IoU 행렬로 비용 행렬을 만든다 — 정사각 패딩 후 비용 = IoU ≥ 0.5이면 (1 − IoU), 아니면 10⁶, 더미 원소도 10⁶ — scipy linear_sum_assignment로 총비용을 최소화하면 허용 쌍 수가 먼저 최대화되고 그 안에서 총 IoU가 최대화된다 (라벨 인덱스 오름차순 정렬로 결정성 확보). 매칭률 (GT 기준) ≥ 90%, 매칭 쌍 평균 IoU ≥ 0.7. 12장 전부, 전 기준 통과해야 G1 통과.
- fixture 불합격 시 문헌 배치 진행 금지.

### 2.7 코드 배치와 GUI 워크플로
- `audit_app/grain_core.py` (Qt 무의존), `audit_app/grain_cli.py`, `audit_app/grain_view.py`. GUI 탭 제목은 §1.1의 5개.
- grain 분석 경로는 particle 경로를 import 하지 않는다 (분석 회귀 격리). i18n은 공유 GUI 코드를 편집하므로 그 회귀 방어는 §6이 담당한다.
- **GUI 캘리브레이션·ROI 워크플로 (정본):** 스케일바 두 점을 클릭하면 클릭 px와 입력 길이를 확인 표시한 뒤 그 이미지의 .cal.json sidecar에 즉시 저장 (기존 sidecar는 덮어씀 — 새 클릭이 정본). 데이터셋 기본값은 데이터셋 폴더의 calibration.json에 저장한다. 실행 패널은 분석 시작 전에 유효 캘리브레이션의 출처 (sidecar/데이터셋 기본값)와 nm_per_px 값을 표시한다. ROI는 이미지 위에 그려 같은 이미지의 roi.json에 저장하며, "주석 없음" 확인도 같은 파일에 기록한다. GUI는 이 파일들을 그대로 analyze에 전달한다 (GUI 전용 숨은 상태로 분석하지 않는다). **좌표 규율:** 클릭·드로잉은 화면 표시 좌표에서 받지만, 저장·전달은 반드시 뷰 변환의 역변환을 거친 **원본 이미지 픽셀 좌표**로만 한다 (확대/축소·fit·HiDPI 배율에 무관하게 같은 원본 좌표를 얻어야 하며, §6 단위 테스트가 배율별 왕복을 검증한다).

### 2.8 파라미터 출처 표
| 파라미터 | 기본값 | 출처 |
|---|---|---|
| 배경 σ · 방식 | min(H,W) × 0.08, 나눗셈 | 신규 — 입자 분석기의 고정 28 px · 뺄셈과 다름 (상대 σ·나눗셈으로 변경), fixture 검증 |
| CLAHE | clip_limit 0.01, kernel (max(8, H//8), max(8, W//8)), nbins 256 | skimage 관용값 + 전 파라미터 동결, fixture 검증 |
| 경계 맵 가중 | 0.5 / 0.5 | 동결 상수, fixture + 문헌 사후 평가 |
| gradient footprint | disk(1) | skimage 표준 |
| marker min_distance | round(0.25 × d_expected_px) | fixture 6조건 검증 |
| d_expected | 300 nm | 후보군 범위의 대표값, 배치 동결 |
| ECD 절단 | 0.3 × d_expected = 90 nm | 게이트의 귀결, 운영 범위로 명시 |
| 절편 spacing | ROI 단변 1/8 | segment 총수 ≥ 50 확보 목적 |
| 절편 최소 총수 | 50 | E112 최소 계수 규모 준용 |
| risk 임계 | 1.8× / 0.4× median, solidity 하위 10% | 입자 doublet 판별자의 grain 대응 |
| 운영 범위 (기본 prior) | ECD 90 nm - 2 µm | 절단과 후보군에서 도출, 범위 밖은 prior 재설정 + 재검증 |

### 2.9 입출력 계약
- **sidecar (이미지별, JSON):** {nm_per_px} 또는 {bar: {px, value, unit, **endpoints: [[x1, y1], [x2, y2]] (원본 이미지 픽셀)**}}, source, uncertainty_rel, **image_sha256, image_width, image_height (이미지 결합 필드)**. 파일명 = 이미지 파일명 + ".cal.json". 깨진 sidecar는 하드 에러. **끝점 검증:** analyze/batch는 먼저 각 끝점이 유한하고 결합된 이미지의 픽셀 도메인 (0 ≤ x < width, 0 ≤ y < height) 안에 있는지 검사한 뒤에 endpoints의 유클리드 거리를 재계산해 px와 대조한다 (|재계산 − px| > 0.01이면 거부) — 도메인 밖 좌표는 거리가 맞아도 거부한다. bar_px는 감사 가능한 원본 좌표에서 도출된 값이어야 한다. **analyze/batch는 sidecar의 이미지 해시·치수가 실제 이미지와 다르면 하드 에러로 거부한다** (같은 경로의 이미지 교체에 stale sidecar가 조용히 붙는 경로 차단). ROI 입력 파일도 같은 결합 필드를 갖고 같은 검증을 받는다.
- **ROI 입력 (필수, JSON):** {roi: [x0, y0, x1, y1] 또는 null, **annotation_strip_bbox: [x0, y0, x1, y1] 또는 null (§4.2에서 제외한 주석 띠의 경계상자 — 띠를 제외했으면 필수)**, annotation_free_confirmed: bool, **modality: "SE-SEM-top-view" (필수 — 조작자가 입력 생성 시점에 선언)**, eligibility: {grooves_continuous: bool, full_coverage: bool}}. modality가 없거나 이 값이 아니면 analyze/batch는 거부한다 (범위 밖 취득 방식이 적격으로 둔갑하는 경로 차단 — 선언 기반이며 batch에서는 §4.1의 취득 증거 인용이 이를 뒷받침한다). roi = null은 annotation_free_confirmed = true일 때만 허용. **eligibility의 두 항목 중 하나라도 false면 analyze/batch는 분석 전에 하드 에러로 거부한다** (적격하지 않다고 기록된 이미지를 측정하는 경로는 없다). ROI 좌표는 원본 이미지 픽셀, 원점 좌상단, 반개구간, **유한한 정수이며 0 ≤ x0 < x1 ≤ 이미지 너비, 0 ≤ y0 < y1 ≤ 이미지 높이를 만족해야 한다 — 위반 시 하드 에러** (조용한 clipping으로 다른 ROI를 만들지 않는다). 이 입력이 없으면 analyze는 실행을 거부한다.
- **단위:** grains.csv와 summary의 길이 필드 (ecd_nm, feret_diameter_max, axis_major/minor_length)는 전부 nm (px 값 × nm_per_px), 면적은 nm²다.
- **등록 CSV 스키마 (batch 입력):** 열 = paper_id, series_id, condition_id, panel_id, image_path, image_sha256, roi_file, roi_sha256, calibration_file, calibration_sha256, **acquisition_quote (top-view SE-SEM 취득을 뒷받침하는 논문 원문 인용, 필수), acquisition_source (그 인용의 출처 위치 — Methods 절·캡션 등)**, statistic (mean_ecd | intercept), population (border_excluded | border_included), **population_basis (confirmed | defaulted — 모집단을 Methods에서 확인했는지, 기본값으로 등록했는지를 구분한다; §4.3 population_sensitive는 defaulted일 때만 적용)**, **role (primary | secondary)**, **exclusion_reason (제외된 조건의 사유 코드, §4.1)**, reported_verbatim (논문에 인쇄된 숫자 문자열 그대로, 필수), reported_value, reported_unit (nm | µm, 필수), reported_precision (필수 — 도출 규칙 아래), reported_sd (빈 값 허용), aggregation (single_field | multi_field_mean_of_means | multi_field_pooled), bar_px, u, definition_quote. 등록 패키지에는 manifest JSON이 함께 있어 분석 소스 집합 (§4.4)의 파일별 SHA-256, config 세트 해시, 라이브러리 버전, **G1 보고서 참조 (파일 해시 + 그 보고서가 기록한 코어 해시)** 를 기록한다. **batch 전제조건:** batch는 어떤 실행보다 먼저 G1 보고서를 검증한다 — 보고서 파일 해시가 manifest와 일치하고, 보고서의 코어 해시가 동결 집합과 일치하며, **보고서의 config 해시가 fixture 표준 config (§2.8 기본값으로 만든 G1용 config)의 해시와 일치하고, 보고서가 기록한 FIXTURE_BASELINE 해시가 현재 기준선 파일의 해시와 일치하며 (기준선이 갱신된 뒤의 옛 G1 보고서는 받아들이지 않는다), 보고서가 기록한 라이브러리 버전이 실행 환경과 일치하고**, 판정이 PASS가 아니면 batch는 시작 자체를 거부한다. 배치 primary config도 §2.8 기본값 config와 해시가 일치해야 한다 (§4.1 자유도 제거의 강제 지점). **단위 정규화:** 등록 시 reported_value·reported_sd는 reported_unit 기준으로 nm로 환산한 값을 정본으로 기록한다 (원 단위와 원값도 함께 보존) — 비교는 항상 nm 값으로만 한다. **값 대조 (기계적):** 등록 검증은 reported_verbatim에서 숫자·단위를 파싱해 nm로 정규화한 값이 reported_value와 일치하는지 확인한다 — 불일치하면 그 행을 거부한다 (전사 오류가 정밀도 검증을 통과해 엉뚱한 문헌값과 비교되는 경로 차단). **precision 도출 (기계적):** reported_precision은 선언값이 아니라 reported_verbatim에서 계산한다 — 소수점이 있으면 마지막 유효숫자의 자리값 (예: "537.7" → 0.1), 정수면 끝 0의 개수만큼의 자리값 (예: "500" → 100, "490" → 10), 단위는 reported_unit으로 환산한다. 도출 경로 (decimal | trailing_zeros)를 등록에 함께 기록한다 — 끝 0 도출은 인쇄 관행에 따라 실제 정밀도와 다를 수 있어 §4.3의 rounding_dominated 캡이 그 영향을 제한한다. batch는 등록된 precision을 이 규칙으로 재계산해 대조하고 불일치하면 그 행을 거부한다. **primary 보고값은 인쇄된 숫자만 허용한다** — 그래프에서 디지타이즈한 값은 primary가 될 수 없다 (secondary 추세 기록 전용). 추세 규칙 (§4.3 단계 B)은 **보고값이 정하는 쌍별 방향**을 기준으로 한다: 같은 series의 두 조건 쌍마다 sign(측정_a − 측정_b)이 sign(보고_a − 보고_b)과 다르면 순서 역전이다. **동률의 정의:** |보고_a − 보고_b| ≤ max(precision_a, precision_b)이면 그 쌍은 동률로 보아 방향 판정에서 제외한다. **batch 캘리브레이션 강제:** batch는 바 클릭 방식 sidecar만 허용한다 — 직접 입력 방식 레코드가 등록에 있으면 batch는 그 행을 거부한다. **등록 유일성 제약:** image_sha256은 등록 전체에서 유일해야 하고 (같은 이미지의 중복 행 금지), (paper_id, panel_id)도 유일해야 하며, 한 패널은 하나의 조건에만 속한다 — 위반 시 등록 검증에서 거부한다. **시리즈 동질성:** 한 series 안의 모든 조건은 같은 statistic과 같은 population을 써야 한다 (혼합 시리즈는 등록 검증에서 거부 — 추세 쌍 비교가 같은 추정량끼리만 일어나게 한다). **시리즈 귀속:** series_id는 논문이 제시한 조건 계열 (같은 그림·같은 변수 축)을 따라 부여한다 — 같은 논문·같은 statistic·같은 population이면서 같은 변수 축에 속한 조건들을 서로 다른 series로 나누는 것은 등록 검증에서 거부한다 (계열이 실제로 다르면 그 근거를 definition_quote에 남긴다). 불리한 쌍 비교를 series 분리로 피하는 경로는 없다. **경로 해석:** image_path·roi_file·calibration_file은 등록 CSV 파일이 있는 디렉터리 기준 상대경로. **정합 검사:** 바 캘리브레이션에서 sidecar의 uncertainty_rel이 §2.2 공식의 u와 다르면 하드 에러; 직접 입력 방식이면 sidecar 값을 §2.2 규칙으로 검증해 쓴다.
- **config (JSON):** 전 파라미터를 명시하고 실행 시 SHA-256을 run 기록에 남긴다.
- **CLI:** `grain_cli.py analyze --image --calibration --roi --config --out`, `grain_cli.py fixture --config --out`, **`grain_cli.py diagnose --registration --config --out` (§4.1 진단 전용 — 입력은 예비 등록 패키지이며 batch 전제조건을 적용하지 않는다)**, `grain_cli.py batch --registration --config --out`, **`grain_cli.py batch finalize --registration --results-manifest --registration-token --results-token --out`**. finalize는 §4.2의 판정 단계 전용 명령이다 — 입력 = 등록 패키지·결과 manifest·두 타임스탬프 토큰, 출력 = 판정 기록 (조건별 상태·배치 판정·검증한 커밋 해시와 토큰 검증 결과), 거부 조건 = 결과 커밋이 등록 커밋의 후손이 아니거나 원격 도달 불가, 결과 해시 불일치, **결과 manifest가 기록한 코어 집합·config 세트·행별 입력 해시가 등록 manifest의 해시 세트와 하나라도 불일치**, 토큰 무효·순서 역전 중 하나라도 해당. finalize를 거치지 않은 batch 결과에는 어떤 판정도 존재하지 않는다. **종료 코드:** 0 = 등록된 통계 블록이 전부 정상, 2 = 블록 중 하나라도 무검출/부족 (summary는 기록됨; ECD 빈 모집단 + L̄ 정상도 2), 1 = 하드 오류 (summary 없음). GUI는 2를 경고 상태로 표시한다.
- **summary (JSON):** run_id, 실험 정체성 (§4.4), 이미지·ROI·캘리브레이션 (값, 방식, u), **groove_area_fraction**, ECD 블록 {border_excluded: {status, N, mean, median, sd}, border_included: {status, N, mean, median, sd}, N_all, operating_range} (두 모집단 모두 독립 status를 가진다), L̄ 블록 {status, L̄, segment_total, line_count, line_length_total}, 감사 블록 {pre, post, N_excluded}, config 해시.
- **grains.csv:** grain_label, area_nm2, ecd_nm, feret_diameter_max, axis_major_length, axis_minor_length, centroid_x_px, centroid_y_px (원본 이미지 좌표), solidity, touches_border, used, risk_flags.

## 3. 구현 순서와 게이트 순서
0. **기준선 태그 pre-v1.1-baseline** (§5) — 기능 착수 전.
1. grain_core + grain_cli **전체 명령면** (analyze / fixture / batch / finalize / 등록 검증 — 배치 코드를 포함해 코어 집합에 들어가는 코드는 전부 이 단계에서 완성한다) + fixture + 단위 테스트 → **G1**. G1은 최종 동결 코어 위에서 실행한다 — G1 이후 코어 집합 (grain_cli에서 import 도달 가능한 전체 소스)의 변경은 동결 해시를 바꿔 G1 보고서를 무효화하므로, 변경이 필요하면 G1을 재실행한다. GUI (grain_view)는 코어 집합 밖이라 이 동결의 대상이 아니다.
2. 문헌 배치 실행 (CLI batch 사용 — 이 단계는 구현이 아니라 실행이다) → **G2**
3. grain_view GUI 탭
4. i18n (문자열 동결 후)
5. 회귀 스위트 + 크로스 PC 게이트 (§6)
6. **v1.1.0 태그·릴리스** — 5를 통과한 뒤에만

## 4. 문헌 검증 프로토콜 (사전등록)

### 4.1 배치 구성 절차
- 후보 풀: 앱 repo 루트 기준 grain_validation/LITERATURE_CANDIDATES.md (10건).
- **편입 규칙:** 논문의 Methods 원문 (SI 포함)을 읽어 측정 추정량이 확인되고 그 문장이 등록표에 인용될 때만 primary (수치 비교) 분모에 들어간다. 추정량을 확인할 수 없으면 secondary (추세만)로 강등한다. **취득 방식도 편입 조건이다:** primary 이미지는 top-view SE-SEM 취득이라는 증거 (검출기·형상을 밝힌 Methods/캡션 문장 인용)가 등록에 있어야 한다. BSE 등 다른 검출기이거나 취득 방식을 확인할 수 없는 이미지는 primary에서 제외한다 (secondary 추세 기록은 가능).
- **estimator 호환표 (수치 비교는 이 대응만 허용):**
  - 면적 기반 등가원 직경 (픽셀 면적 → 직경 환산, ImageJ Analyze Particles 류) → 우리 평균 ECD. **면적 규약 조건:** 논문의 면적이 임계값으로 분리된 입자 내부 면적 (경계·groove 픽셀 제외)이면 호환이다. 채워진 윤곽 면적 (groove 포함)이거나 면적 규약을 확인할 수 없으면 ECD 수치 primary가 될 수 없다 (추세 전용 또는 secondary) — groove 제외 면적과 채운 면적의 ECD는 √ 면적비만큼 체계적으로 어긋나는 다른 추정량이다. 우리 쪽 groove 면적 비율은 이미지별로 summary에 기록된다 (§2.3).
  - 선 길이 / 가로챈 결정립 수 (line intercept) → 우리 L̄. 단 계수 세부 (끝점 처리 등)뿐 아니라 **테스트 라인의 방향 구성·배치·샘플링 방식이 우리 2방향 (수평·수직) 전폭 규칙과 양립함**이 SI에 명시돼 확인할 때만 수치 primary이며, 하나라도 확인이 안 되면 그 논문의 L̄ 비교는 추세 전용으로 강등한다 (비등방 박막에서 방향 구성이 다른 절편 프로토콜은 같은 추정량이 아니다). (조사 문서가 SCPA를 "ASTM E112 intercept"로 부른 라벨은 §2.4의 plain 정의로 대체된다.)
  - Feret · 최대직경 · 수동 캘리퍼 평균 · 중앙값/최빈값만 보고 → 호환 없음, secondary.
- **구성 절차 (등록 단계에서, 측정 전에):** 후보를 조사 문서의 우선순위 순으로 방법 검증하며, **마감 술어** — primary 논문 ≥ 2편 + primary 조건 ≥ 3개 + **조건이 2개 이상이고 동률이 아닌 평가 가능한 쌍을 1개 이상 가진 primary 시리즈 ≥ 1개** + **ECD primary 조건 ≥ 1개와 intercept primary 조건 ≥ 1개** (§4.3 배치 PASS 요건과 정합) — 가 전부 충족될 때까지 다음 후보를 편입 시도한다. 충족 뒤 등록을 마감한다. SCPA는 위 호환표의 L̄ 분기를 등록 단계에서 확정한다. HGB·AIP는 ImageJ 추정량 확인이 편입 조건이다.
- **풀 확장 규칙:** 조사 문서의 10건은 닫힌 집합이 아니라 시작 집합이다. 풀 전체를 방법 검증해도 **마감 술어 중 어느 하나라도** 충족되지 않으면, 등록은 마감하지 않고 신규 후보를 조사해 풀에 추가한 뒤 검증을 계속한다. **확장 탐색 자체를 사전등록한다:** 확장을 시작하기 전에 탐색 프로토콜 (검색 DB·질의 문자열·기간 상한·검토 순서 규칙)을 등록 패키지에 기록하고, 확장에서 검토한 **모든** 후보를 편입 여부와 사유와 함께 검증 보고서에 전수 기록한다 (조용한 탈락 금지). 편입 판정은 방법 증거만으로 하며, 마감 전에 존재하는 측정 결과는 §4.1 진단 산출물뿐이다 (§4.2 동결·토큰). 추정량 호환 기준을 완화해서 편수를 채우는 경로는 없다 — 확보가 안 되면 배치는 시작하지 않고 그 사실을 검증 보고서에 기록한다.
- **등록 완전성:** 편입된 논문의 적격 조건은 **전부** 등록한다 (조건 선택 금지). 누락하는 조건은 아래 제외 사유 중 하나를 등록표에 명시해야 한다. primary 조건 수 셈은 조건 단위다 (한 조건의 다패널로 조건 수를 채울 수 없다).
- 사전 제외 (측정 전, 등록표에 체크): 보고값 < 90 nm인 조건, 호환표에 없는 통계, 스케일바 < 30 px, §2.1 적격성 불충족. (모집단 진단은 제외 사유가 아니다 — 아래 참조.)
- **모집단 진단 (등록 단계의 적격성 검사):** 진단은 **G1을 통과해 동결된 코어 (§3·§4.4)** 로만 실행한다. **진단은 등록의 명시된 중간 단계다:** 등록 파일과 진단 config 해시를 먼저 커밋·push하는 **예비 등록**이 끝난 뒤에만 진단을 실행하고, 진단 산출물은 마감 커밋 (§4.2)에 포함된다 — primary 측정은 마감 뒤에만 시작한다. 진단은 코드·config를 바꿀 수 없고 캡 기록만 만든다. 진단 config = primary config와 동일하되 면적 게이트 계수만 0.3 → 0.15 (절단 45 nm, d_expected·마커는 불변). 진단 config와 실행 코어 버전의 해시를 등록 파일에 먼저 기록한 뒤 실행한다. 관측량은 **유지된 (≥ 45 nm) 모집단 중 45-90 nm 구간이 차지하는 비율**이며, 다패널 조건에서는 **조건의 전 패널을 풀링**해 계산한다 (45-90 nm 라벨 수의 합 / 유지 라벨 수의 합 — 패널별 비율의 평균이 아니다). 모집단 캡·민감도 판정도 같은 풀링 단위로 한다. **이 비율이 10%를 넘으면 그 조건의 ECD 비교는 primary 분모에서 빠지지 않고 §4.3 단계 D에서 INCONCLUSIVE (population_mismatch)로 캡되며, 측정 수치 자체는 그대로 보고한다** — 알고리즘이 자기 분할 산출물로 조건을 분모에서 제거하는 경로는 두지 않는다 (L̄ 비교는 ECD 절단의 영향을 받지 않으므로 이 캡을 적용하지 않는다). 45 nm 아래 모집단은 이 진단으로 관측할 수 없다는 한계를 명시한다. **두 번째 관측량 (게이트 아래 전경 면적):** 진단은 진단 실행의 라벨 맵 기준으로 **면적 게이트 미달 라벨들의 groove 제외 픽셀 합 / 전체 라벨의 groove 제외 픽셀 합** (다패널이면 전 패널 풀링)도 함께 기록한다. 유지 밴드 비율이 10% 이하여도 이 면적 비율이 10%를 넘으면 같은 population_mismatch 캡을 적용한다 — 게이트 아래에 떨어지는 라벨들의 면적을 개수와 별개로 경계 짓기 위해서다. **명시적 한계:** 45-90 nm 결정립 여럿이 하나의 큰 라벨로 병합되는 경우 두 관측량 모두 그것을 볼 수 없다 (병합된 픽셀은 큰 라벨에 속한다). 이 사각은 진단으로 경계 지을 수 없으며, 논문이 분포를 공개한 경우의 교차 확인만이 이를 다룬다 — 검증 보고서에 이 한계를 명시한다. **교차 확인 (분포가 있는 경우 의무):** 논문이 크기 분포 (히스토그램 등)를 공개했으면 그 분포에서 90 nm 미만 비율을 읽어 등록에 기록하고, 그 비율이 10%를 넘으면 진단 관측량과 무관하게 같은 population_mismatch 캡을 적용한다. 분포도 하한 정책도 없는 논문에서는 진단 관측량이 사전등록된 유일한 규칙이며, 이 한계는 검증 보고서에 명시한다.
- **배치 config의 자유도 제거:** 문헌 배치의 primary config는 §2.8의 SPEC 기본값 그대로이며, 어떤 파라미터도 배치용으로 바꾸지 않는다. 기본값에서 벗어난 config로 돌린 배치는 처음부터 DEVELOPMENT다.

### 4.2 이미지별 사전등록 (측정 전, 타임스탬프 고정)
- 등록표 (CSV)에 측정 실행 전에 기록한다: 논문·그림·조건, 그림 파일 SHA-256, crop/ROI (§2.1 잠금), 캘리브레이션 방식·바 px·u, 비교 통계와 estimator (평균 ECD 또는 L̄만 — v1에서 분포 피크 비교는 하지 않는다), 논문의 집계 단위와 보고 SD, 보고값 + 정의 인용문, 제외·모집단 기준 해당 여부.
- **사전등록 앵커 = 원격 push된 git 커밋 + 타임스탬프 attestation:** 등록 패키지 (등록 CSV + manifest + ROI·캘리브레이션 파일)를 측정을 시작하기 전에 repo에 커밋하고 **원격 (GitHub 비공개 저장소)에 push한 뒤에만** 측정을 시작한다. 그 커밋 해시를 배치 manifest와 검증 보고서에 기록한다. **batch는 2단계 명령이다.** 실행 단계 (batch)는 실행 전에 (i) 등록 커밋이 원격에서 도달 가능한지, (ii) 등록 파일들의 해시가 그 커밋 내용과 일치하는지 (§4.4 해시 강제와 연계), (iii) G1 보고서 검증을 확인하고, 결과 파일과 결과 manifest만 만들며 **판정은 내리지 않는다**. 판정 단계 (batch finalize)는 결과 산출물이 커밋·push되고 결과 토큰 (§4.2 아래)이 발급된 뒤에 실행하며, (i) 결과 커밋이 등록 커밋의 후손이고 **원격에서 도달 가능한지** (로컬에만 있는 커밋으로는 판정을 발급하지 않는다), (ii) 결과 파일 해시가 결과 manifest와 일치하는지, (iii) 두 토큰의 유효성과 순서 (아래)를 확인한 뒤에만 판정 기록을 발급한다 — 판정은 finalize의 산출물로만 존재한다 (실행 전에 존재할 수 없는 산출물을 실행 전 조건으로 걸지 않는다). **추가로 등록 마감 시점에 manifest 해시에 대한 신뢰 타임스탬프 토큰을 발급받아 등록 패키지에 포함한다. 순서 판정의 정본은 RFC 3161 TSA 토큰이다** (OpenTimestamps 증명은 보조 증거로만 첨부할 수 있고 순서 판정에 쓰지 않는다 — attestation 의미가 다르고 pending 상태가 있어서다). 여기서 **등록 커밋 = 마감 커밋**이며 예비 등록 커밋 (§4.1 진단)은 그 조상이어야 한다. batch는 등록 토큰을 검증한다. **결과 토큰:** 배치 실행이 끝나면 결과 manifest 해시에 대한 두 번째 타임스탬프 토큰을 발급받아 검증 보고서에 포함한다. finalize는 두 토큰이 모두 유효하고 등록 토큰 시각 < 결과 토큰 시각일 때만 confirmatory 판정을 발급한다 (시각이 같으면 순서가 성립하지 않아 confirmatory가 되지 않는다 — 토큰을 재발급받아 해소한다) (양쪽 시각 다 TSA가 발급한 것이라 로컬 기록 위조로 순서를 만들 수 없다). 토큰이 없거나 검증에 실패하면 confirmatory 경로는 열리지 않는다. 등록 전에 같은 그림을 비공식으로 엿보는 행위 자체는 토큰으로 막을 수 없으나, 코드·config가 G1 동결과 해시로 묶여 있어 엿본 결과로 조정할 수 있는 자유도는 등록 규칙 (방법 기반 편입·전 조건 등록)이 정한 범위로 한정된다 — 이 잔여를 한계로 명시한다. 양쪽 이력과 토큰을 공모해 위조하는 수준의 공격은 위협 범위 밖으로 명시한다.
- **ROI 선택 규칙:** 패널 전체를 쓰되 스케일바·캡션이 든 띠만 제외한다. **띠의 객관적 도출:** 제외 띠 = 스케일바와 캡션 텍스트를 함께 감싸는 최소 축평행 경계상자를 패널 안쪽으로 8 px 확장한 띠 (그 변 전체 폭/높이에 걸침). 경계상자 좌표는 ROI 파일에 기록해 감사 가능하게 한다. **유지 영역은 단일 직사각형이어야 한다:** 띠는 패널의 한 가장자리에 붙어 있어야 하고, 유지 ROI = 패널에서 그 띠를 뺀 여집합 직사각형으로 등록한다. 주석 띠가 패널 내부에 있어 유지 영역이 분리되는 패널은 primary로 쓸 수 없다 (사유를 등록표에 기록). 임의의 내부 crop은 허용하지 않는다.
- **다패널 조건:** 한 조건에 패널이 여럿이면 전부 등록하고, **논문의 집계 방식을 등록한다** (aggregation = single_field | multi_field_mean_of_means | multi_field_pooled — 논문이 필드들을 어떻게 합쳤는지가 우리 계산을 정한다). 조건의 측정값: pooled면 ECD는 전 패널의 결정립을 합친 평균 (N 가중), **intercept는 Σ line_length_total / Σ segment_total** (패널 L̄의 N 가중 평균이 아니다 — 절편 추정량은 선 길이와 segment 수로 풀링한다), mean_of_means면 패널 측정값들의 단순 평균. 조건의 구간 I는 그 집계값으로 §4.3 정의를 한 번 적용해 계산한다 (u는 패널별 u_j 중 최대값을 쓴다 — 보수적 선택을 사전에 고정). 집계 방식을 논문에서 확인할 수 없으면 그 조건은 단계 D의 aggregation_unmatched 캡 대상이다. **패널 중 하나라도 무결과면 그 조건은 INCONCLUSIVE (no_result)** 이며 부분 평균을 쓰지 않는다. 상태는 조건 단위로 부여한다.
- **비교 모집단 (ECD):** 논문의 경계 정책 (포함/제외)이 Methods에서 확인되면 그 모집단을 등록하고 단계 B는 처음부터 그 모집단 값으로 평가한다. 확인할 수 없으면 border_excluded를 기본으로 등록하고 §4.3 단계 D의 population_sensitive 규칙을 적용한다.
- 등록 후 crop/ROI·캘리브레이션 변경은 프로토콜 이탈이다 (§4.3 우선순위 적용, 변경 전 결과도 함께 보고).
- **감사는 G2에서 비활성.** 비교는 raw summary만 쓴다.
- 집계 단위: 우리는 출판된 패널 1장을 재며, 논문값이 다필드 평균이면 필드 간 변동이 오차에 섞인다. PASS 자격은 §4.3이 정한다.

### 4.3 판정 — 결정 절차
조건 상태는 **등록된 비교 통계와 등록된 비교 모집단에 대해서만** 부여한다 (ECD 비교로 등록된 이미지가 insufficient_intercepts여도 상태에 영향 없음). 비교 구간은 보고 반올림과 우리 스케일 불확도를 함께 반영한다: 보고 진값 구간 V = [v − p/2, v + p/2] (v = 보고값 nm, p = reported_precision), **I = [ m/(1+u) / (v + p/2), m/(1−u) / (v − p/2) ]** (m = 측정값; v − p/2 ≤ 0인 등록은 등록 검증에서 거부). p가 무시할 수준이면 종전의 [r/(1+u), r/(1−u)] 와 같아진다. I는 분할이 고정된 조건에서의 구간이다 — 분할이 바뀌는 효과는 §4.4 캘리브레이션 섭동이 담당한다. 상태는 아래 단계를 순서대로 적용해 정하고, 걸린 사유 코드를 전부 기록한다:
- **단계 A (무결과):** 등록된 통계에 측정값이 없으면 (no_grains_detected 등) → **INCONCLUSIVE (no_result)** 로 종료.
- **단계 B (수치):** I (위 정의)가 [0.80, 1.20]과 전혀 겹치지 않으면 → **FAIL**. I가 겹치지만 완전히 포함되지 않으면 수치 상태 = BOUNDARY 후보다. I가 완전히 포함되면 PASS 후보다. **추세 귀속:** 쌍별 방향 검사 (§2.9의 추세 규칙)는 조건 쌍에 대해 수행하며, 방향이 어긋난 쌍의 **양쪽 조건 모두** 단계 B에서 **FAIL (trend_reversed)** 로 기록한다 — 한쪽만 실패시키는 선택지는 두지 않는다.
- **단계 C (이탈 — 무효 선언):** 프로토콜 이탈 (roi_changed / calibration_changed / eligibility_deviation)이 있으면 단계 B 결과와 무관하게 → **INCONCLUSIVE** (이탈 코드). 등록된 입력이 깨진 비교는 알고리즘에 대한 증거가 아니므로 FAIL로도 세지 않는다 (배치 PASS는 전부 PASS를 요구하므로 이 규칙이 PASS 경로를 열지도 않는다).
- **단계 D (집계·모집단 캡):** 다음 중 하나라도 해당하고 단계 B가 FAIL이 아니면 → **INCONCLUSIVE**: (aggregation_unmatched) 논문값이 다필드 집계인데 집계 방식을 확인할 수 없거나, 우리가 1패널 (또는 그 조건의 등록 패널)만 재며 논문이 SD를 보고하지 않음; (sd_outside) SD는 있으나 우리 값이 평균 ± 1 SD 밖 — 이 ±1 SD 규칙은 집계 호환의 증거가 아니라 사전에 정한 수용 관례임을 명시한다; (population_sensitive) 비교 모집단을 등록 단계에서 확정할 수 없었고, 두 모집단의 상대차 |mean_included − mean_excluded| / mean_excluded가 10%를 넘는 경우 — **두 모집단 평균 중 하나라도 구할 수 없으면 (insufficient_grains 등) 이 캡이 발동한 것으로 본다** (민감도를 확인할 수 없는 조건을 캡 없이 통과시키지 않는다; mean_excluded = 0이면 그 조건은 단계 A 무결과로 이미 종료된다); (population_mismatch) §4.1 모집단 진단의 관측 비율이 10%를 넘은 ECD 조건; (rounding_dominated) reported_precision이 보고값의 10%를 넘는 조건 — 반올림 띠만으로 수용 띠의 절반이 소진되는 경우 수치 판정을 내리지 않는다 (도출 경로가 끝 0인 경우에 주로 걸리며, 추세 판정은 유지된다).
- **단계 E (민감도 캡):** §4.4의 flip이 있으면, 단계 B가 FAIL이 아닌 한 → **INCONCLUSIVE (sensitivity_flip)**.
- 위 캡에 걸리지 않으면 단계 B의 후보 (PASS 또는 BOUNDARY)가 최종 상태다. BOUNDARY는 PASS로 세지 않는다.

배치 판정 (배치 지위가 confirmatory일 때만 PASS가 가능하며, DEVELOPMENT로 강등된 배치의 결과는 어떤 경우에도 G2를 통과시키지 못한다):
- **PASS:** primary 조건 전부 PASS + 수치 PASS 조건 ≥ 3개 + primary 논문 ≥ 2편 + **ECD primary PASS 조건 ≥ 1개와 intercept primary PASS 조건 ≥ 1개** (한 추정량만으로 모듈 전체의 검증을 주장하지 않는다) + **조건이 2개 이상인 primary 시리즈가 1개 이상 포함되어 그 시리즈의 쌍별 추세 검사가 실제로 수행됨** (추세 검사를 한 번도 거치지 않은 배치는 PASS할 수 없다). **판정 단위는 조건이다** — 다패널 조건은 패널을 집계한 뒤 조건 1개로 세고, §4.3의 상태도 조건 단위로 부여한다.
- **FAIL:** FAIL 조건이 하나라도 있음.
- **INCONCLUSIVE:** 그 외 전부 (증거 부족 포함). 사후 설명으로 PASS가 되는 경로는 없다.
- secondary 논문의 추세는 conform/non-conform으로 보고서에 기록만 하며 G2 판정을 바꾸지 않는다.

### 4.4 동결 (실험 정체성)과 지위 전이
- **동결 범위 = 과학 코어:** **grain_cli.py에서 import로 도달 가능한 분석 소스 파일 전체** (grain_core.py 포함 — 등록 시점에 도달 가능 집합을 도구로 산출해 파일별 SHA-256을 manifest에 기록한다), config 세트 (primary 1개 + 진단 1개 (§4.1) + 민감도 2개 + 캘리브레이션 섭동 2개 — 전부 등록 시점에 선언하고 전부 해시 강제 대상), 그림 파일·등록표·캘리브레이션 파일의 해시, **분석 의존성 전체의 잠금 파일** (해시를 포함한 lock — numpy·scikit-image·scipy뿐 아니라 Pillow·tifffile·imageio 등 이미지 I/O·코덱 패키지까지; 버전 문자열 3개가 아니라 잠금 전체를 기록하고 실행 시 대조한다). GUI 탭·i18n 등 표시 코드는 동결 범위 밖이다 (수치를 만들지 않으며, 배치는 CLI로 실행한다).
- **동결 시점:** 동결은 **G1 통과 시점부터** 효력이 있다. 코어가 바뀌면 G1을 다시 통과해야 하며, 진단·등록·primary 측정은 G1 통과본 코어로만 한다. 등록 마감 이후 동결 범위 안의 어떤 변경도 그 배치 전체를 **DEVELOPMENT** 로 강등한다. 사전등록된 민감도·섭동 실행 (등록된 config 세트 안)은 강등 사유가 아니다. confirmatory 지위는 새 배치 (다른 논문들)로만 다시 세울 수 있다.
- **해시·버전 강제 (실행 시점):** batch는 모든 batch 실행 (primary·민감도·섭동) 직전에 등록된 해시를 전부 재계산해 대조한다. **진단은 batch가 아니다** — diagnose는 예비 등록을 입력으로 받으며, 적용되는 강제는 동결 코어 해시·진단 config 해시·환경 잠금 대조뿐이다 (마감 커밋·등록 토큰·G1 보고서의 등록 관련 검사는 진단에 적용되지 않는다). — 이미지·ROI 파일·캘리브레이션 파일 (행 단위), 분석 소스 집합·config (manifest 단위). 하나라도 불일치하면 그 실행을 거부하고 배치를 **DEVELOPMENT (input_changed)** 로 표시한다. **라이브러리 버전도 같은 방식으로 강제한다:** 실행 환경의 numpy·scikit-image·scipy 버전이 manifest 기록과 다르면 실행을 거부한다 (버전 상이 = DEVELOPMENT (environment_changed)). 해시·버전 대조를 통과하지 못한 입력으로 만든 수치는 어떤 지위로도 보고하지 않는다.
- **변형 실행의 판정 규약 (공통):** 민감도·섭동 실행은 **point 비율 r_v만으로** 카테고리를 정한다 (구간을 다시 적용하지 않는다 — 불확도를 이중으로 세지 않기 위해). point 카테고리 = r_v ∈ [0.80, 1.20]이면 PASS, 아니면 FAIL. **flip = 변형 실행의 point 카테고리가 primary의 point 카테고리와 다르거나, 시리즈 순서 관계가 바뀌거나, primary에 있던 측정값이 변형 실행에서 무결과가 되는 경우.** flip이 있으면 §4.3 단계 E를 적용한다. 비교 모집단은 primary와 같은 등록 모집단을 쓴다.
- 민감도: 등록된 d_expected 0.7× / 1.4× config로 재실행한다.
- **캘리브레이션 섭동:** primary config 그대로 nm_per_px만 **1/(1+u) 배와 1/(1−u) 배**로 바꾼 등록 config 2개로 재실행한다 (§4.3 구간과 같은 역수 끝점). **주입 경로 (행별):** u와 nm_per_px는 행마다 다르므로 섭동은 단일 값이 아니라 **행별 오버라이드 manifest** 로 주입한다 — manifest는 등록된 행별 (nm_per_px_i, u_i)에서 공식대로 결정적으로 생성하고 그 해시를 config 세트 해시에 포함한다. analyze (단일 이미지)의 --nm-per-px-override와 batch의 행별 manifest 모두 sidecar·데이터셋 기본값보다 우선하는 명시 오버라이드이며 run 기록에 사용을 남긴다 — 우선순위 계약 (§2.2)은 오버라이드가 없는 일반 실행에 적용된다. flip이 있으면 INCONCLUSIVE (calibration_sensitive, 단계 E와 같은 캡). §4.3의 구간 I는 **분할이 고정된 조건에서의 순수 스케일 불확도**이며, 캘리브레이션이 분할 자체를 바꾸는 효과는 이 섭동 실행이 담당한다.
- **효과 분해 보고 (항등식 성립):** 분해는 **d_expected 민감도 실행에 대해서만, 등록된 비교 통계로** 한다 (캘리브레이션 섭동에서는 분해를 하지 않는다 — 스케일 변화가 분할 효과로 잘못 귀속되기 때문이다. 섭동에서는 섭동 배율로 나눈 정규화 비율과 flip만 보고한다). ECD 비교에서는 S·P를 등록 모집단의 평균 ECD로 두고, 전체 변화 S_all − P_all = [S_C − P_C] (segmentation) + [S_all − S_C] (population-in) + [P_C − P_all] (population-out) 로 분해한다. C는 primary 등록 모집단과 변형 실행 등록 모집단 사이의 **IoU ≥ 0.5 1:1 매칭 (§2.6의 비용 행렬 구성을 그대로 적용)** 으로 대응이 확정된 쌍들의 집합이다 (중심점 포함 관계 같은 비단사 대응은 쓰지 않는다). C가 비면 분해는 "not_decomposable (empty common set)"로 기록한다 (flip 판정은 분해와 무관하게 진행). **L̄ 비교에서는 분해를 하지 않고** 변형별 segment_total과 L̄ 변화율만 보고한다.

### 4.5 실패 분류
불일치는 (a) 정의 불일치 (b) 그림 품질 (c) 분할 실패 (d) 캘리브레이션 오류로 분류해 증거와 함께 기록한다. 분류는 보고서의 설명일 뿐 §4.3 판정을 바꾸지 않는다. (c)만 알고리즘 결함으로 센다.

## 5. 버전·공개 정책
- **기준선 태그 = pre-v1.1-baseline:** 기능 개발 착수 전 현재 master HEAD에 이 이름으로 단다 (v1.0.0이라는 이름은 쓰지 않는다 — 그 이름은 PAPER2_ATTACHMENT §2가 투고 시점 릴리스에 예약한 것으로, 기준선과 릴리스가 같은 태그 이름을 공유하지 않는다). 태그 전 체크리스트는 (i) vendor SHA-256이 §0 값과 일치, (ii) 전체 회귀 스위트 (단위·스모크·E2E) 통과, (iii) README·스크린샷 상태 확인 — 이 셋이며 결과를 BUILD_REPORT.md에 기록한다. 공개 repo 전환·Zenodo·릴리스 자산 업로드 같은 PAPER2_ATTACHMENT §2의 투고 시점 항목은 태그 전제 조건이 아니다. 이 태그가 보장하는 것은 기준선의 동결성과 회귀 동일성이다. Paper 2에 쓰인 정확한 버전이라는 주장은 릴리스 시점에 보존된 실행 산출물·ledger와의 대조로 별도로 성립시키는 것이며, 그 대조 결과에 따라 릴리스 태그가 기준선 커밋을 가리킬 수도 있고 아닐 수도 있다 — 어느 쪽인지는 대조 증거로 결정하고, 대조가 불가능하면 코드 가용성 문구는 보장 범위에 맞게 좁힌다. 본 기능은 v1.1.0 (§3 단계 6).
- README·스크린샷 갱신은 i18n 영어 소스화 시점에 함께 한다.

## 6. 테스트 게이트
- **G1 (fixture):** §2.6 이미지 단위 전 조건 통과 (실행 전 FIXTURE_BASELINE 해시 대조 포함) + 단위 테스트 (캘리브레이션 유효성 규칙, segment 계수 손계산 대조, 상수 이미지 no_grains 경로, percentile span 0 처리, ROI 입력 없음 거부, eligibility false 거부, sidecar 이미지 결합 불일치 거부, sidecar 끝점 거리 불일치 거부, ECD N < 30 insufficient_grains, 종료 코드 0/2/1 규칙, ledger stale 거부, exclude 후 ECD 재계산·L̄ 불변, ECD 빈 모집단에서도 L̄ 보고 가능). G1 통과 시 코어 해시·config 해시·**FIXTURE_BASELINE 해시·라이브러리 버전**·판정을 담은 G1 보고서를 파일로 남긴다 (§4.4의 batch 전제). **판정 절차 수용 테스트 (동결 전 필수):** §4.3 결정 절차와 §4.2 finalize 검증을 데이터 구동 결정표로 테스트한다 — 구간 포함/경계/비겹침, 단계 순서와 캡 우선순위, 추세 역전 귀속 (동률 쌍 포함), 다패널 집계 (pooled/mean-of-means), population_sensitive 평균 부재, rounding_dominated, finalize 거부 사유 전종의 기대 결과를 합성 등록·결과 케이스로 고정하고 전부 통과해야 한다. 판정 코드가 동결 집합에 들어가므로 이 테스트는 G1보다 먼저 통과해 있어야 한다.
- **GUI 게이트 (§3 단계 3 이후):** GUI 좌표 역변환 배율별 (0.5×/1×/2× + HiDPI) 왕복 테스트 + 5탭 렌더 스모크 + **grain 감사 E2E**: fixture 결과 로드 → 결정립 선택 → exclude ledger 저장 → 재계산된 ECD 통계가 결과 뷰에 표시되는 전 과정을 오프스크린으로 실행해 검증한다 (코어의 exclude 테스트와 별개로 GUI 통합을 게이트한다). grain_view가 존재하기 전에는 실행할 수 없으므로 G1이 아니라 이 게이트가 담당한다 (§3 단계 5의 회귀와 함께 강제).
- **G2 (문헌):** §4.3 배치 판정이 PASS이고 배치 지위가 confirmatory인 경우에만 통과 + §4.4 민감도·분해 보고. 검증 보고서는 PASS한 primary 조건들이 실제로 커버한 범위를 **추정량별로 분리해** 명시한다 (ECD 실증 커버리지와 L̄ 실증 커버리지를 따로 — 한쪽의 문헌 검증으로 다른 쪽의 커버리지를 주장하지 않는다). 보고서는 또 조건마다 **모집단 증거 등급 (published_distribution | diagnostic_only)** 과 panel-vs-aggregate 비교 여부를 명시한다 — 어떤 조건의 판정이 어떤 증거 위에 서 있는지를 독자가 조건 단위로 볼 수 있게 한다.
- **i18n 게이트:** (i) ko/zh_CN/ja 카탈로그 로드 assert (en은 카탈로그 없이 소스 문자열이 정본), (ii) sentinel = 5개 탭 제목 (§1.1) + 창 제목이 각 로케일에서 카탈로그 번역값 (en은 소스값)으로 렌더됨을 assert, (iii) **키 전수 대조:** 게이트 실행 시 pyside6-lupdate로 소스에서 키를 재생성하고, 추출된 키 전수가 ko/zh_CN/ja 각 카탈로그에 finished (비어 있지 않고 unfinished 표시 없음) 상태로 존재함을 assert — 완성도 100%는 카탈로그 자기 항목이 아니라 추출 키 집합 기준으로 계산한다. **영어 원문과 글자 단위로 동일한 번역 항목은 미번역으로 간주해 거부한다** — 면제는 닫힌 허용목록으로만 가능하다: 숫자·단위·기호만으로 구성된 문자열과 등록된 고유명사 목록에 있는 토큰만 면제 대상이며, 게이트가 각 면제 항목을 이 규칙에 기계적으로 대조한다 (그 외의 동일 항목은 사유를 적어도 거부), (iv) **placeholder 패리티 검사:** 각 번역의 자리표시자 집합이 소스와 일치, (v) **정적 lint (구성 규칙 + sink 타입 검사):** audit_app 전 모듈 (기본-포함, 제외 목록은 사유 기재)의 AST를 검사해 ① 표시 가능한 문자열 리터럴이 tr() 호출 내부 또는 파일별 예외 목록에만 등장하고, ② 표시 sink 호출의 인자가 TranslatedText 출처 (tr() 팩토리 또는 그 반환을 담은 변수)임을 확인하는 스크립트 통과 — 변수 경유·헬퍼 반환을 포함해 생성·전달 양쪽 지점에서 강제된다. (vi) 로케일별 런타임 스모크: §1.4의 자동 도출 인벤토리 전 표면을 각 로케일로 렌더한다 — 5개 탭 + 패키지의 모든 대화상자 서브클래스 (설정, 깨진 sidecar의 캘리브레이션 오류, stale ledger 거부를 포함) + 오류 코드 레지스트리의 전 코드 템플릿 렌더. **인스턴스화 규율:** 발견된 대화상자 클래스마다 테스트 측 smoke factory (fixture 상태로 생성하는 함수)가 등록돼 있어야 하며, factory가 없는 클래스가 하나라도 있으면 게이트는 실패한다 (조용한 skip 금지). **이벤트 경로 커버리지:** 각 표면은 그것을 여는 이벤트 경로 (버튼·메뉴 동작)까지 등록하고 스모크는 생성만이 아니라 그 경로를 실제로 실행해 표면을 띄운다 — 릴리스 경로에서만 나타나는 대화상자가 스모크를 빠져나가지 못하게 한다. 번역 대상 표면에 빈 문자열·깨진 문자·미번역 키 노출이 없고, **기준 창 크기에서 텍스트 잘림 (위젯 sizeHint가 실제 크기를 초과)이 없으며**, 오류 본문이 §1.4의 코드→템플릿 매핑 렌더와 일치하고, sink 런타임 assert가 발동하지 않음을 확인한다 (raw 표면은 검사하지 않음).
- **회귀:** 기존 particle 단위·스모크·E2E 전부 통과 + vendor SHA-256 (§0) 대조 + 5탭 스크린샷 대조.
- **크로스 PC:** 맥미니·LG 그램·맥북프로에서 동일 fixture 입력 + 동일 실험 정체성 manifest로 실행. 대조 필드: ECD 두 모집단 블록과 L̄ 블록의 status (완전 일치), N_all·두 모집단의 N (완전 일치), 두 모집단의 ECD mean/median·L̄ (양쪽에 존재할 때 상대차 0.1% 이내; 존재 여부 자체가 일치해야 함). **패키지 게이트:** PyInstaller 패키지본으로 (i) particle E2E fixture 실행, (ii) **동결된 G1 fixture 이미지 전부를 패키지본의 analyze 경로로 분석하고, 그 산출 (라벨 맵·summary)을 테스트 측 G1 평가 코드로 채점해 객체 단위 지표와 이미지별 합격 판정이 소스 실행과 일치함을 확인** (집계 필드 허용차 대조만으로 끝내지 않는다), (iii) 패키지 안에서 각 로케일 카탈로그를 로드해 sentinel 렌더를 Windows·macOS에서 각각 확인한다. 패키지본의 CLI 호출 규약: 패키지 실행 파일에 grain_cli와 같은 인자를 넘기면 CLI 진입점으로 디스패치한다 (기존 --run-analyzer 자기 디스패치 패턴과 동일 방식).

## 7. 리스크와 미결 질문
- 출판 그림 해상도 편차 → 원본 그림 파일 (출판사 제공 최고 해상도)만 사용, 썸네일·스크린샷 금지.
- 운영 범위 밖 (ECD < 90 nm 또는 > 2 µm)은 기본 prior로 검증 주장 불가.
- 미결 (월요일 이월, 기본값으로 진행): (a) 제품명 유지 여부 — 기본값 유지. (b) 추가 언어 확대 시점 — 기본값 수요 후.
- 한계 총괄: SE-SEM의 groove 도메인 측정 (결정학적 결정립 아님), ROI 완전 피복 가정, 절편은 plain segment 계수 (E112 가중 미적용·2방향·최소 50), 감사 액션 exclude만, Qt 기본 위젯 영어 잔존, 언어 전환 재시작 필요, 문헌 비교는 단일 패널 대 다필드 평균의 집계 차이 가능. Methods·README에 1회 명시한다.
- **i18n sink 방어 구성:** (i) 기본-포함 AST 구성 규칙, (ii) sink 이원화 타입 규율 (번역 sink = TranslatedText, raw sink = RawText; lint + 테스트 빌드 런타임 assert), (iii) 자동 도출 인벤토리 전수 스모크, (iv) 오류 코드 레지스트리 전수 매핑. 데이터 파일에서 온 내용 문자열 자체는 §1.4의 raw 표면으로 설계상 번역 대상이 아니다 (템플릿의 인자로만 들어간다).
- **confirmatory의 정의:** 이 명세에서 confirmatory는 "측정 전에 프로토콜·코드·등록이 고정됐고, 그 고정이 검증 가능한 형태 (원격 커밋 + 타임스탬프 토큰 + 동결 해시)로 남아 있다"는 뜻이며 **조작자로부터의 독립을 주장하지 않는다**. 검증 보고서의 지위 표기는 이 정의와 함께 쓴다. 사전등록·타임스탬프·동결·전수 로그가 이 분야의 표준 확증 설계다 (registered report·공개 사전등록도 발급 주체는 연구자 본인이다).
- **documented residual (실행 attestation):** 배치 실행이 등록 이후에 처음 수행됐는지는 타임스탬프 토큰 2개 + 동결 해시 + 탐색·편입 전수 로그로 경계를 정하지만, 원격 CI에서 등록 커밋으로부터 실행하는 방식 같은 독립 실행 증명은 v1 범위 밖이다. 조작자가 등록 전에 같은 그림을 비공식 측정해 편입 판단에 활용한 경우, 그 영향은 방법 기반 편입 규칙과 전수 로그가 정하는 범위로 한정되며 이 잔여를 한계로 명시한다. 검증 주장은 이 경계 안에서만 한다.
