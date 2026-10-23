# SPEC review round 1 - working notes (2026-10-24)

## Muse (muse-spark, low weight) - input was TRUNCATED at section 2.7 (packet too long via stdin/argv). Findings on sections 3-5 = UNVERIFIED by that channel.
Valid / accepted for v2:
1. Versioning explicit: v1.0.0 tag must point to particle-only code state; features ship as v1.1.0. Add tag strategy paragraph.
2. Settings location: SPEC.md (v1.0) is stale - implementation uses QStandardPaths (2026-10-23 portability pass). Add note superseding SPEC.md on this point.
3. Tab count becomes 5 - update section 1.2 rationale text.
4. Border population for intercept vs ECD: SPECIFY - intercept lines run over the full label map incl. border grains (ASTM practice); ECD stats exclude border grains. Populations differ by design; state it + comparison rule note.
5. d_expected circularity (strongest finding): freeze ONE d_expected (300 nm) for the whole literature batch; add pre-registered sensitivity analysis (0.7x/1.0x/1.4x) - batch conclusion must be stable; synthetic fixture uses ground truths 150/300/600 nm with the SAME frozen d_expected.
6. Scope narrowing: v1 target = SE-SEM only (drop STEM from 2.1); morphological gradient footprint specified = disk(1).
7. Calibration: min bar length guidance (>=50 px, warn below), clicked px distance recorded in provenance, unit via dropdown (nm/um) not free text, precedence: image sidecar > dataset default (state it), error-budget note.
8. Parameter provenance table for all magic numbers (source: inherited / fixture-tuned / literature).
9. compactness 0.001: not assumed scale-invariant - fixture gate covers 3 scales explicitly.
Pending Codex Sol + Kiro round-1 before writing v2.

## Kiro r2 (gpt-5.6-terra) - 11 findings, all accepted in substance:
1. L40 MEDIUM calibration worst case = 4% (2 endpoints x 2px), fix number.
2. L45 HIGH ROI/annotation: batch requires ROI or recorded annotation-free confirmation per image.
3. L50 HIGH write d_expected_px = d_expected_nm / nm_per_px explicitly; all px gates derive from it.
4. L54 MEDIUM intercept grid origin deterministic (anchored to ROI origin, first line at spacing/2); fail-closed if total intercept events < 30.
5. L55 HIGH triple point: event counts 1.5 INSTEAD of 1 (no double count); line-end 0.5 defined once per line end inside a grain.
6. L62 HIGH L-bar is a full-field statistic: audit exclude does NOT recompute L-bar; ECD stats get pre/post-audit blocks.
7. L67 HIGH fixture truth must pass through the SAME gates/border policy before computing truth stats.
8. L105 HIGH crop/ROI: deterministic rule + timestamped registration BEFORE measurement; re-crop = protocol deviation, first result kept.
9. L110 CRITICAL batch verdict: >20% mismatch = FAIL by default; post-hoc explanations downgrade batch to INCONCLUSIVE, never PASS. Exclusions only via pre-registered checkable criteria.
10. L114 HIGH sensitivity flip => image not validated; batch PASS requires zero flips.
11. L130 MEDIUM cross-PC: compare grain outputs across machines (stats within 0.1%, same manifest).
Muse r2 fixes already applied (2.7 isolation wording, 1.1 supersession line, 1.2 evidence pointer).
Waiting: Codex Sol r2 verdict -> then write SPEC v2 in one pass -> round 3.

## Round 3 (v2 대상) — Codex Sol NOT-READY 17건, Kiro 6건, Muse 1건(패킷 증거 부재)
핵심: (1) HGB/AIP의 ImageJ estimator 미검증 -> primary 편입은 등록 단계 방법 검증 후로 (2) SCPA "line/grains"는 segment 계수 — L-bar 추정량을 E112 segment 규약(1/0.5/1.5)으로 교체 (3) G2 결정표 완비 (이미지 상태 6종 x 배치 매핑 + 최소 분모 미달 시 INCONCLUSIVE) (4) 적격성은 등록 시점에 잠금, 사후 발견은 배치 INCONCLUSIVE 상한 (5) 동결 = config+코드 커밋+이미지 해시+라이브러리 버전 (6) primary 시리즈 내 추세 재현을 PASS 조건에 복원 (7) ECD/L-bar 가용성 분리, fixture 진실도 분리 (8) fixture 생성기 완전 명세 + 이미지 단위 판정 (9) BOUNDARY 밴드 = 승법 구간으로 재정의 (10) 전처리 퇴행 케이스 명세 (11) pore/full-occupancy 적격성 (12) 입출력 스키마 절 신설 (13) i18n lint 게이트 + packaged 양 경로 스모크 (14) v1.0.0 정체성 = 릴리스 플랜 §2 절차 + vendor 해시 게이트 (15) 2um 상한 out-of-range 상태 필드 (16) zero percentile span -> no_grains.
-> SPEC v3 작성, r4 패킷에 BUILD_REPORT.md 추가.

## Round 4 — Muse findings (Codex/Kiro 대기 중)
1. 4.1 문구: HGB/AIP는 "방법 검증 대상" — primary "예정"으로 읽힘. -> 배치 구성 절차로 명시: 후보를 방법 검증 순으로 내려가며 primary >= 2편/3장을 확보한 뒤 등록 마감. SCPA만 primary 확정 표기.
2. vendor 해시: SPEC.md에 없음, BUILD_REPORT에는 앞 16자만. -> 전체 sha256을 SPEC에 직접 박는다 (실측 0e618f... 파일에서 계산).
3. 태그 순서: 3단계-6은 v1.1.0 릴리스 태그, 5절의 v1.0.0은 착수 전 단계 0으로 분리 표기.
4. sentinel: 5번째 탭 이름 없음 -> 탭 5개 영어 소스 제목 + 창 제목을 SPEC에 명시, assert는 카탈로그 값 대조로.
5. percentile 도메인: 전 연산은 ROI crop 배열 위에서만 (한 문장으로 동결).
6. 삼중점 2x2 앵커 정의: 전이 anchor 픽셀쌍을 포함하는 두 2x2 윈도우 중 하나라도 제3 라벨 포함 시 삼중점. 수직선은 전치. 손계산 가능하게.
7. u 기본 1%: 배치 판정에는 bar-click 실측 u만 사용, 직접입력 기본값은 UI 선언값임을 명시.
8. 알고리즘 핀 추가: Otsu는 ROI 내 B에서, peak_local_max exclude_border=False.

## Round 4 — Kiro findings
1. CRITICAL 4.1 동일 지적 (Muse와 수렴).
2. HIGH BOUNDARY 구간은 역수형 [r/(1+u), r/(1-u)]이 정확 — 수용.
3. CRITICAL 4.4 자기모순: 사전등록된 민감도 실행이 "측정 후 config 변경 = DEVELOPMENT 강등"에 걸림 -> 실험 정체성에 primary + 민감도 2종 config를 등록 세트로 포함, 강등은 등록 외 변경에만.
4. HIGH 집계 불일치: PASS 자격 = 20% 이내 AND (집계 일치 OR 논문 SD 존재 + 평균±1SD 이내). SD 없는 집계 불일치는 INCONCLUSIVE(aggregation_unmatched).
5. MEDIUM 삼중점: 라인을 가로지르는(straddle) 2x2 윈도우로 한정해 근접 통과 오검출 축소.

## Round 4 — Codex Sol NOT-READY 15건 (Kiro 5, Muse 8과 수렴·추가)
CRITICAL 2: (1) fixture 600nm/1nm-per-px에서 N=4 site -> 전부 경계 접촉 -> GT N_used=0. -> 필드 크기 = max(1024, 6 x target_px)로 확장 + GT N_used >= 10을 fixture 유효성 조건으로. (2) 동결 범위 vs 민감도/GUI 코드 — 동결은 과학 코어(grain_core+cli)로 한정, 민감도 config는 등록 세트 내부.
MAJOR: 정체성에 등록표·캘리브레이션 해시 포함 / SCPA 추정량은 plain segment count로 (0.5·1.5 가중을 primary에서 내리고 E112 §13.3 적합 주장 철회, fail-closed 임계 50으로) / 모집단 호환 (논문 히스토그램에서 sub-90nm 비율 > 10%면 등록 단계 제외, 경계 비율 > 30% 플래그) / 상태 우선순위 (수치 FAIL 우선, 그 다음 편차·flip이면 INCONCLUSIVE; no_result는 등록된 통계에만 적용) / 역수 구간 / 전 연산 ROI crop 도메인 / CLI에 --roi 입력 필수 + 종료코드 혼합 규칙 / i18n placeholder 패리티 게이트 / N_all·N_used 정의 고정 / vendor 전체 해시를 SPEC에 박음 / 설정 파일명은 BUILD_REPORT·구현 정본으로 위임 / 보조 정의 (히스토그램 원점 0, solidity 하위 10%, secondary 추세는 보고만).
-> SPEC v4 작성.

## Round 5 — Kiro 3건 (수렴 중), Muse 채널 2회 연속 빈 출력 (참고 가중치 최하, 기록만)
1. CRITICAL 후보 경로 표기: 패킷 루트와 repo 상대경로 혼동 -> "앱 repo 루트 기준" 명시로 해소.
2. HIGH estimator 호환표 신설: area 기반 등가직경 -> mean ECD, line intercept -> L-bar만 수치 비교 허용. Feret/수동 직경은 secondary 강등.
3. HIGH v1.0.0: 태그 전 릴리스 체크리스트 실행 + 결과를 BUILD_REPORT에 기록하는 절차를 게이트로. 커밋 단위 provenance는 재구성 불가임을 한계로 명시 (가짜 게이트 금지).
Codex r5 대기 중 -> v5 작성.

## Round 5 — Codex Sol NOT-READY 14건 (CRITICAL 1)
1. CRITICAL SD 있고 범위 밖 케이스 무상태 -> INCONCLUSIVE(sd_outside) 신설 + 상태 결정 절차를 단계형(A 무결과 -> B 이탈 캡 -> C 수치 -> D 집계 캡 -> E 민감도 캡)으로 재작성, 최종 = FAIL > INCONCLUSIVE > BOUNDARY > PASS, 사유 코드 병기.
2. flip 전이표 동결 (수치 카테고리 변화·순서 역전·무결과 출현) + 공통 모집단 분해 (segmentation effect / population effect) 정의.
3. 등록 완전성: 인정된 논문의 적격 조건 전부 등록 (누락은 제외 사유 필수), 다패널 조건은 전 패널 등록 후 조건값 = 패널 평균.
4. SCPA 앵커 격하: SI 전문으로 계수 규약 확인 시에만 L-bar 수치 primary, 아니면 추세 전용 + ECD 논문으로 분모 구성. 조사 문서의 "ASTM E112" 라벨은 2.4 plain 정의로 대체됨을 명시.
5. 모집단 진단: 등록 단계에서 절단을 낮춘 진단 실행으로 sub-90nm 비율 추정, > 10%면 population_mismatch 제외. 경계 포함/제외 두 모집단 평균 차 > 10%면 population_sensitive (논문 정책과 일치하는 모집단이 확인될 때만 그 값으로 비교).
6. 피크 분기 v1에서 제거 (게이트된 추정량만 사용).
7. 순서 교정: grain_cli 골격을 1단계로 (G1의 종료코드 테스트와 정합).
8. 생성기 핀: default_rng, 최근접 사이트 래스터화, gradient +x 선형 1.00->0.85, clip [0,1], N2 = round(N x 1.15).
9. 패키지 게이트: 패키지본 analyze로 동결 fixture를 분석해 필드 대조 + 패키지 CLI 호출 규약.
10. i18n 표면 표 (번역 대상 vs raw 영어 설계) + en 로케일은 카탈로그 예외 명시.
11. v1.0.0: 태그 전 체크리스트 (vendor 해시 + 회귀 + 릴리스 플랜 2절 절차)를 BUILD_REPORT에 기록. 커밋 단위 재구성은 게이트 범위 밖임을 명시.
12. 경로 표기 "앱 repo 루트 기준" + estimator 호환표 (Kiro r5).
-> v5 = v4 복사 + 표적 편집.

## Round 6 — Kiro 4건 (CRITICAL 없음)
1. HIGH G1 객체 수준 검증 추가: GT/pred 1:1 매칭 (IoU >= 0.5), 매칭률 >= 90%, 평균 IoU >= 0.7 동결.
2. HIGH uncertainty_rel 검증: 유한 + 0 <= u < 1, 아니면 캘리브레이션 하드 에러.
3. MEDIUM 절편 라인 좌표식 동결: y_k = round(spacing/2 + k*spacing), spacing_px = max(1, round(min(H,W)/8)), 전폭 스캔.
4. MEDIUM 생성기 초기 강도 1.0 + 연산 순서 (경계 어둡게 -> 그라디언트 -> blur -> 노이즈 -> clip) 동결.
Codex r6 대기 중.

## Round 6 — Codex Sol NOT-READY 13건 (CRITICAL 3)
1. CRITICAL CLAHE float 범위: 배경 나눗셈 후 >1 값에서 skimage CLAHE 예외 (Codex가 실측 재현). -> 파이프라인 단계별 범위 동결: 나눗셈 -> percentile rescale [0,1] -> CLAHE -> I_f.
2. CRITICAL G2 PASS에 confirmatory 지위를 명시 전제로.
3. CRITICAL 모집단 선택을 단계 B 이전으로: 등록 시 비교 모집단 확정, summary에 경계 포함/제외 두 변형 출력, 민감도도 같은 모집단.
4. 진단 config 동결 (d_expected 유지, 게이트 계수만 0.15) + 진단 해시를 등록 전에 기록.
5. 진단 비율의 의미 정정 (45-90 구간 비율 = 관측 가능한 하한 지표) + 제외는 ECD 비교에만 적용.
6. 분해 항등식 3항으로 교정 + 공통집합 공집합 규칙.
7. 구간은 분할 고정 조건부임을 명시 + 캘리브레이션 섭동 실행 (nm_per_px x (1+-u))을 민감도 세트에 추가해 실제 효과를 실행으로 커버. u는 끝점 오차의 가정 상한으로 표현 교정.
8. 다패널: 조건 구간 = 패널 구간들의 합집합 경계, 패널 무결과 시 조건 INCONCLUSIVE.
9. i18n lint를 파일 단위가 아니라 API/호출 지점 단위로 (setter 패턴 검사), 런타임 검증 경로 3개 명명.
10. v1.0.0 태그 의미를 pre-feature baseline으로 한정, Paper 2 동일성 주장은 릴리스 시점 provenance 확인으로 분리.
11. 태그 전 체크리스트 범위 한정. 12. Feret min 내보내기 삭제 (regionprops 표준 필드로), centroid 좌표계·라인 길이 규약 명시. 13. operating_range 플래그를 above_declared_prior로 개명 + 실증 커버리지를 검증 보고서에 명시.
+ Kiro r6 4건 병합 (객체 매칭 G1, u 검증, 라인 좌표식, 생성기 순서).
-> v6 작성.

## Round 7 — Codex NOT-READY 11건 (CRITICAL 1), Kiro 3건
1. CRITICAL 동결 시점: 진단은 G1 통과로 동결된 코어로만 실행. 동결 시계 = G1 통과 시점부터. 배치 config는 SPEC 기본값 그대로 (자유도 제거), 이탈 시 처음부터 DEVELOPMENT.
2. 섭동 계수는 역수형 1/(1+-u). 민감도·섭동 판정은 point ratio 카테고리로 통일 (이중 계산 제거), flip = point 카테고리 변화·순서 변화·무결과 출현.
3. 다패널 구간은 평균의 구간 (패널 경계의 평균).
4. 분해는 등록된 비교 통계·모집단에 한정. L-bar는 segment 총수·변화율만 보고.
5. border_included도 완전한 블록 계약 + G1·크로스PC 대조에 포함.
6. i18n: 표시 문자열은 생성 시점에 tr() (GUI 모듈 규칙), 코어 에러는 코드로 올리고 GUI가 템플릿에 매핑. 스모크 경로에 stale-ledger 추가.
7. 등록 CSV 스키마 + 경로 해석 (등록 파일 기준 상대경로) + sidecar u 정합 검사.
8. GUI 캘리브레이션 워크플로: 클릭 -> sidecar 즉시 저장 (확인 표시), 실행 패널에 유효 캘리브레이션 출처·값 표시.
9. PAPER2_ATTACHMENT 문구 정합은 v1.1.0 릴리스 체크리스트 항목으로. 단위 명시 (feret/axis = nm).
10. ROI 경계 검증 (Kiro), 매칭은 Hungarian 최대 총 IoU + 동률 규칙 (Kiro).
-> v7 작성.

## Round 8 — Kiro 6건 (HIGH 5), Codex는 사용량 한도로 최종 메시지 없이 종료 (03:20 KST 리셋 예정 — 그 뒤 확인 라운드 1회)
중간 신호로 남긴 Codex 지적 2개도 반영: 캘리브레이션 섭동의 주입 경로 (sidecar 우선순위와의 관계), i18n 변수 경유 문자열.
v8 수정: 입력 이미지 변환 계약 / CLAHE 전 파라미터 동결 / 매칭 비용행렬 구성 명시 / 객체 검증을 두 모집단 모두로 / 등록 스키마에 series_id·condition_rank 추가 + 추세 규칙을 rank 기준으로 / lint를 "GUI 모듈에서 표시 문자열 리터럴은 tr() 안에서만" 구성 규칙으로 강화 / 섭동은 --nm-per-px-override 주입 경로 명시.
-> v8 작성, Kiro r9 즉시, Codex 확인은 03:20 이후.

## Round 9 — Kiro 4건 (CRITICAL 1), Codex는 한도로 03:25 재실행 예약됨
1. CRITICAL 풀 실현가능성: 검증된 primary가 SCPA 1편뿐이라 G2 (primary >= 2편)를 초기 풀만으로 못 채울 수 있음 — 풀은 닫힌 집합이 아니라 시작 집합으로 명시, 같은 문서화 기준으로 후보 확장이 등록 절차에 포함, 등록 마감 조건 = 검증된 primary >= 2편 확보.
2. HIGH 추세 방향: rank 단조 가정이 틀림 (감소 시리즈 존재) — 보고값 쌍별 방향과 측정값 쌍별 방향의 일치로 교체, condition_rank 삭제.
3. HIGH 진단 제외의 자기봉사성: 진단은 조건을 분모에서 빼지 않는다. 비율 > 10%면 그 ECD 비교는 INCONCLUSIVE (population_mismatch)로 캡하고 수치 결과는 그대로 보고한다.
4. MEDIUM 마커 구성 명시: 좌표 (y,x) 정렬 순으로 단일 픽셀 시드에 라벨 부여한 라벨 영상을 watershed 마커로.
-> v9 작성. Codex r9 (v8 대상 예약분)는 v9 완성본으로 교체 실행한다.

## Round 10 — Kiro 3건 (HIGH 2, MEDIUM 1), CRITICAL 없음
1. reported_value 단위 필드 필수 (um/nm 혼선 방지) — 등록 시 nm로 정규화해 기록.
2. eligibility false는 analyze/batch 하드 거부 + 테스트 항목 추가.
3. population_sensitive 상대차 분모를 border_excluded 평균으로 고정, 0인 경우 단계 A 무결과로 귀결 명시.
-> v10 작성.

## Round 11 — Kiro 1건 (HIGH)
동결 입력 해시의 실행 시점 강제 부재: batch는 모든 실행 직전 이미지·ROI·캘리브레이션 파일과 코어 파일의 SHA-256을 등록값과 대조하고, 불일치 시 실행 거부 + 배치 DEVELOPMENT (input_changed). 코어 해시도 등록 대상에 포함.
-> v11 작성.

## Round 12 — Kiro 5건 (HIGH 3, MEDIUM 2)
참고: r12 실행 직전 로컬 wc/md5가 stale하게 읽혔으나, 이후 md5 전수 대조로 미니 수신본 = 로컬본 동일 확인 (Kiro는 올바른 v11을 리뷰함).
1. 절편 격자 banker's rounding 중복 — y_k = spacing//2 + k*spacing 정수식으로 교체.
2. G1 진실의 자기검증 — L-bar GT는 테스트측 독립 참조 구현으로, ECD GT는 GT 라벨 기하에서 테스트측 계산으로 (생산 함수 호출 금지).
3. G2 PASS 조건에 추세 검사가 실제로 도는 다조건 primary 시리즈 >= 1개 요구 추가.
4. 분해의 공통집합 C를 IoU 1:1 매칭으로 정의.
5. i18n 규칙 범위를 표시 표면 소비 모듈 전체로 + 스모크를 표면 인벤토리 전수 렌더로 확장.
-> v12 작성.

## Round 13 — Kiro 3건 (CRITICAL 1, HIGH 2)
1. CRITICAL 사전등록 시점 앵커: 등록 패키지를 git 커밋으로 고정하고 커밋 해시를 앵커로 명시 (로컬 이력 재작성은 위협 범위 밖으로 정직하게 명시).
2. run_id를 내용 파생 ID로 정의 (이미지·ROI·캘리브레이션·config·코어·labels 해시 결합), ledger 적용 시 전 항목 대조.
3. i18n 게이트에서 카탈로그 재생성 후 추출 키 전수가 각 카탈로그에 finished로 존재함을 assert.
-> v13 작성.

## Round 14 — Kiro 5건 (CRITICAL 1, HIGH 3, MEDIUM 1)
1. CRITICAL 등록 앵커를 원격 push로 강화: 등록 커밋을 원격 (GitHub)에 push한 뒤에만 측정 시작, 배치는 원격 도달 가능성을 확인, 결과 커밋은 등록 커밋의 후손.
2. 라이브러리 버전 강제: manifest 기록에서 비교까지 — 불일치 시 거부/DEVELOPMENT.
3. 동결 해시 범위를 grain_cli에서 import로 도달 가능한 전체 분석 소스 집합으로 확장.
4. HIGH groove 픽셀 면적 팽창: 위상 (watershed 라벨)은 전 ROI 유지, 면적·ECD는 groove_mask (B의 Otsu 전경) 제외 픽셀만 계수. fixture 진실도 생성기가 아는 경계 마스크로 같은 제외 의미론 적용 — 탐지기-진실 독립성 유지.
5. 원문과 동일한 번역 항목은 면제 목록 외 거부.
-> v14 작성.

## Round 15 — Kiro 4건 (HIGH 4)
1. float 입력은 유한 + [0,1] 범위일 때만 허용, 위반 시 하드 에러.
2. primary 편입에 top-view SE-SEM 취득 증거 (검출기·형상)를 등록 필수로 — BSE·불명은 primary 제외.
3. 보고 정밀도 필드 추가, 동률 = |보고값 차| <= max(정밀도 쌍).
4. batch 캘리브레이션은 바 클릭 방식만 허용, 직접 입력 레코드는 batch에서 거부.
-> v15 작성.

## 비고 (r16): 스키마 편집 1건이 old_text 불일치로 r16 발송본에서 누락 -> 정정본을 v16으로 분리. r16 결과는 v15 초안 기준으로 취합하고, 확정 판정은 v16으로 재확인한다.

## Round 16 (v15 초안) — Kiro 5건 / Round 17 (v16) — Kiro 5건
r16: 사전등록 attestation을 RFC 3161/OpenTimestamps 토큰으로 / GUI 좌표 역변환 + 원본 px 저장 / sidecar에 이미지 해시·치수 결합 / i18n 검사 집합을 기본-포함 (제외 목록 방식)으로 / fixture·GT·생성기 기준 해시 고정.
r17: SPEC.md의 commit/push 금지와 충돌 — 구축 세션 한정 지시임을 §0에서 명시적으로 대체 / 진단 config를 동결 config 세트에 추가 / 등록 유일성 제약 (이미지 해시 중복 금지) / reported_precision을 수치 비교 구간에도 반영 (I2) / 오류 코드 레지스트리 전수 매핑 게이트 + sink 잔여 리스크는 §7 documented residual로 종결.
-> v17 작성.

## Round 18 — Kiro 4건 (CRITICAL 2, HIGH 2)
1. 순서 deadlock: GUI 좌표 테스트를 G1에서 단계 3 이후 GUI 게이트로 이동.
2. reported_precision 기계적 도출: 보존된 원문 숫자 문자열 (reported_verbatim)에서 자리값으로 계산, batch가 재계산해 대조. 그래프 디지타이즈 값은 primary 불가.
3. batch 전제조건에 해시 검증된 G1 보고서 (동결 코어 결합) 요구.
4. i18n sink 종결안: 인벤토리 자동 도출 (패키지 내 QWidget/QDialog 전수 introspection) + sink는 TranslatedText 타입만 수용 (lint + 테스트 빌드 런타임 assert). §7 residual을 이 기계적 방어로 교체.
-> v18 작성.

## Round 19 — Kiro 3건 (HIGH 1, MEDIUM 2), CRITICAL 없음
1. 절편 호환에 라인 방향·배치·샘플링 양립까지 요구, 아니면 secondary 강등.
2. 원문 동일 번역 면제는 비언어 토큰 + 등록 고유명사의 닫힌 허용목록으로 기계 검사.
3. 스모크는 발견된 대화상자마다 등록된 factory가 있어야 하고, 없으면 게이트 실패.
-> v19 작성.

## Round 20 — Kiro 3건 (CRITICAL 1, HIGH 2)
1. 결과 커밋 후손 검사는 실행 전이 아니라 판정 전 사후 게이트로 분리.
2. 모집단 진단 보강: 논문이 분포를 공개하면 그 분포의 90 nm 미만 비율로 교차 확인을 의무화하고 10% 초과 시 같은 population_mismatch 캡. 분포·정책이 없는 경우 진단 proxy가 사전등록 규칙 (한계 명시) — 확인 불가능한 문서화를 PASS 전제로 요구하지는 않는다.
3. 단계 C 이탈은 단계 B 결과와 무관하게 INCONCLUSIVE — 깨진 프로토콜에서의 FAIL은 알고리즘 증거가 아니다. 배치 PASS는 어차피 전부 PASS라 게이밍 경로 없음.
-> v20 작성.

## Round 21 — Kiro 6건 (CRITICAL 1, HIGH 4, MEDIUM 1)
1. ECD 최소 N = 30 사전등록, 미달 시 insufficient_grains (무결과 취급).
2. FIXTURE_BASELINE에 평가 코드 (GT 통계·매칭·판정) 해시 포함.
3. sidecar에 클릭 끝점 2개를 원본 px로 저장, 거리 재계산 대조.
4. batch 전제: G1 보고서의 config 해시 = fixture 표준 config, 배치 primary = SPEC 기본 config와 일치 검증.
5. 스케일바 띠 제외 규칙을 바·캡션 bbox + 8 px 마진 + 등록 기록으로 객관화.
6. 시리즈 내 통계·모집단 동질성 강제.
-> v21 작성.

## Round 22 — Kiro 4건 (HIGH 3, MEDIUM 1)
1. rgb2gray는 BT.709 가중 — 명시 공식 BT.601 luma로 교체 (라이브러리 위임 금지).
2. G1 실행 전 대조 대상에 평가 코드 해시를 문장으로도 명시.
3. 타임스탬프를 등록 토큰 + 결과 토큰 2개 체계로 — 양쪽 다 TSA 발급이라 순서가 신뢰 가능. 사전 엿보기 잔여는 동결·해시 체계가 막는 범위를 한계로 명시.
4. 판정 단위를 조건으로 통일 (다패널 조건 = 1단위), 배치 PASS 셈도 조건 수 기준.
-> v22 작성.

## Round 23 — Kiro 4건 (HIGH 3, MEDIUM 1)
1. 풀 확장에 사전등록된 탐색 프로토콜 (DB·질의·기한) + 검토한 전 후보의 편입 결과·사유를 보고서에 전수 기록 의무화 — 결과 기반 선택 경로 차단.
2. 원격 CI 실행 강제는 채택하지 않음 (같은 주제 4라운드째 — ROI 판단): 동결·해시·탐색 로그로 경계가 정해지는 잔여로 §7에 명시하고, CI 실행은 장래 강화 옵션으로 기록. 사용자 연구 자세 (한계와 결함의 구분) 적용.
3. ROI 입력에 modality (SE-SEM-top-view) 필수 필드 + 거부 규칙.
4. 끝 0 도출 precision이 보고값의 10%를 넘으면 rounding_dominated로 수치 판정 캡 (추세는 유지), 도출 경로 (소수점/끝 0)를 등록에 기록.
-> v23 작성.

## Round 24 — Kiro 3건 (HIGH 3)
1. fixture 유효성을 ECD 두 모집단 GT N >= 30으로 상향, 예측 insufficient_grains는 G1 실패로 명시.
2. 캘리브레이션 섭동은 행별 오버라이드 manifest (등록값에서 결정적으로 생성, 해시 기록)로.
3. i18n 리터럴 예외는 sink에 닿지 않는 리터럴에만 허용 (sink-bound는 예외 없음), 스모크는 등록된 이벤트 경로까지 실행.
-> v24 작성.

## Round 25 — Kiro 5건 (CRITICAL 1, HIGH 4)
1. sink를 TranslatedText 전용과 RawText 전용으로 이원화 (raw 표면 표시가 불가능해지는 과잉 규칙 정정). sink 분류는 API 단위.
2. reported_verbatim 파싱값과 reported_value 정규화 대조를 등록 검증에 추가.
3. 띠는 패널 가장자리에 있을 때만 — 유지 영역 = 여집합 직사각형. 내부 띠 패널은 primary 부적격.
4. batch를 2단계로: batch (결과·manifest 생성, 판정 없음) -> 커밋 + 결과 토큰 -> batch finalize (검증 후 판정 발급).
5. v1.0.0 태그 충돌 해소: 기준선 태그를 pre-v1.1-baseline로 분리, v1.0.0은 투고 시점 릴리스 절차 전용으로 유보.
-> v25 작성.

## Round 26 — Kiro 3건 (CRITICAL 1, HIGH 2)
1. G1-동결 교착 해소: CLI 전체 명령면 (analyze/fixture/batch/finalize/등록 검증)을 G1 전에 구현·동결. §3 단계 1-2 재작성 (단계 2는 구현이 아니라 배치 실행).
2. 추세 역전 귀속: 역전 쌍의 양쪽 조건 모두 FAIL (trend_reversed).
3. population_sensitive는 두 모집단 평균 중 하나라도 없으면 캡 발동으로 간주 (미확인 통과 금지).
-> v26 작성.

## Round 27 — Kiro 3건 (HIGH 3) + Codex r10 sleeper 실패 확인
- Codex r10 (v9 대상, 03:25 sleeper): zsh PATH 문제로 "command not found: codex" — 실행 자체가 안 됨. 낡은 v9 리뷰 대신 현재 버전으로 Codex를 새로 돌리기로 함 (r28과 병행).
1. 존재하지만 무효한 sidecar는 하드 에러 — 폴백은 파일이 없을 때만.
2. 등록 스키마에 acquisition_quote (취득 증거 인용 + 출처) 필수 열 추가.
3. finalize도 결과 커밋의 원격 도달 가능성을 검증.
-> v27 작성.

## Round 28 — Kiro 3건 (CRITICAL 2, HIGH 1)
1. §2.9 CLI 계약에 batch finalize 명시 (입력·출력·거부 조건).
2. 데이터셋 기본 캘리브레이션 스키마를 sidecar와 분리해 정의 (이미지 결합 필드 없음, 적용 범위·우선순위 명시).
3. confirmatory 독립성 요구는 5라운드째 같은 주제의 최대주의 확장 — 채택하지 않음. 대신 confirmatory의 정의를 명문화: "측정 전에 프로토콜·코드·등록이 고정되고 그 고정이 검증 가능하게 남는다"는 뜻이며 조작자 독립을 주장하지 않는다. 사전등록 + 타임스탬프 + 동결 + 전수 로그가 이 분야의 표준 확증 설계 (registered report·OSF 사전등록도 전부 자기 발급)이며, §7 documented residual과 함께 간다.
-> v28 작성.

## Round 29 — Kiro 2건 (CRITICAL 1, HIGH 1)
1. finalize 검증에 해시 세트 전수 대조 추가 (결과 manifest의 코어·config·행별 입력 해시 = 등록 manifest). 재실행·독립 attestation 요구는 기존 잔여로 유지.
2. 모집단 진단에 두 번째 관측량 (게이트 아래 전경 면적 비율 > 10% 시 같은 캡) 추가 — 마커 병합 사각을 면적으로 경계.
-> v29 작성.

## Round 30 — Kiro 3건 (HIGH 2, MEDIUM 1)
1. 상수 B 맵 (span 0)도 no_grains_detected로 종료 (Otsu 전 검사).
2. sidecar 끝점은 유한 + 이미지 픽셀 도메인 안일 때만 거리 재계산.
3. 진단의 전경 정의를 라벨 집합 기준으로 확정 (아래 Codex 6과 함께 풀링 정의로 통합).

## Round 28-Codex (v27 대상, Sol) — MAJOR 11 + MINOR 1. 전부 채택:
1. ECD 호환표에 면적 규약 행 추가 (임계 분리된 입자 내부 면적 = 호환, 채운 윤곽 = 비호환) + 이미지별 groove 면적 비율을 summary에 보고.
2. 다패널 집계는 논문의 집계 방식에 맞춤 (pooled vs mean-of-means를 등록하고 그 방식으로 계산).
3. 효과 분해는 d_expected 민감도에만 적용. 캘리브레이션 섭동은 분해 없이 정규화 비율 + flip만.
4. G1 보고서에 FIXTURE_BASELINE 해시 + 라이브러리 버전 기록, batch 전제조건에 대조 추가.
5. 등록을 2단계로: 예비 등록 커밋 (진단 입력 동결) -> 진단 실행 -> 마감 커밋 + 토큰.
6. 진단 비율·모집단 캡은 조건의 전 패널 풀링으로 계산.
7. 등록 마감 술어에 "동률 아닌 평가 가능 쌍을 가진 2조건 이상 primary 시리즈 1개" 포함.
8. i18n 인벤토리에 호출 지점 (정적 메시지박스 등) 인벤토리 + 이벤트 경로 스모크 추가. 완결성의 본체는 sink 타입 lint.
9. §6에 결정 절차 수용 테스트 (데이터 구동 결정표) 게이트 추가 — 동결 전 통과 필수.
10. 타임스탬프는 RFC 3161을 순서 판정의 정본으로 (OpenTimestamps는 보조 증거만), 동시각은 confirmatory 불가.
11. G2 PASS에 ECD primary PASS >= 1 + intercept primary PASS >= 1 요구, 커버리지는 추정량별로 보고.
12. (MINOR) 채널 정규화 ([0,1])를 luma 계산보다 먼저.
-> v30 작성.

## Round 31 — Kiro 6건 (CRITICAL 1, HIGH 3, MEDIUM 2)
- 채택: aggregation enum을 §4.2 값으로 통일 (스키마 sweep); 환경 동결을 해시 포함 잠금 파일 전체로 확장; 패키지 게이트에서 G1 평가 전체 (객체 단위·판정)를 패키지본 산출로 채점.
- 기각 (기록): 진단 자기참조 -> 논문 분포 증거를 ECD primary 자격으로 요구하는 안 (r20·r29에서 이미 규칙화된 주제의 재확장 — 분포가 있으면 교차확인 의무, 없으면 사전등록 진단 + 면적 관측량 + 한계 명시가 설계. 검증 보고서에 조건별 증거 등급 (published_distribution | diagnostic_only) 표기를 추가해 투명성만 보강). confirmatory 실행 attestation 요구 (6라운드째 — §7 정의·잔여로 종결). 부분 필드 + SD 통과를 항상 캡하라는 안 (사전등록된 ±1 SD 수용 관례 유지, 보고서에 panel-vs-aggregate 비교임을 명시).
-> Codex r31 결과와 합쳐 v31 작성.

## Round 31-Codex (v30 대상, Sol) — CRITICAL 1, MAJOR 7, MINOR 3. 전부 채택:
1. 진단은 batch가 아닌 별도 실행 계약 (예비 등록 입력, diagnose 명령) — 순환 해소.
2. 스키마에 population_basis (confirmed|defaulted), role, exclusion_reason 열 추가.
3. aggregation enum 통일 (Kiro r31과 동일 지적).
4. L̄ 풀링은 Σ선길이/Σsegment (N 가중 평균 아님). summary L̄ 블록에 line_length_total 추가.
5. 풀 확장 트리거를 마감 술어 전체로 일반화.
6. series_id는 논문의 조건 계열에 귀속 — 임의 분할을 등록 검증에서 거부.
7. 두 번째 관측량의 주장을 정정: 병합 사각은 진단으로 경계 지을 수 없음을 한계로 명시 (주장 과장이 결함이었음).
8. GUI 게이트에 grain 감사 E2E (선택->exclude ledger->재계산 표시) 추가.
9. fixture 확대 규칙을 결정적으로 (F x1.5 단계, 상한 16384).
10. summary에 groove_area_fraction, ROI 스키마에 띠 bbox 필드 추가.
11. i18n 스모크에 텍스트 잘림 검사 추가.
+ Kiro r31 채택분 (환경 잠금 파일, 패키지 G1 전수 채점, 조건별 증거 등급 보고).
-> v31 작성.

## Round 32 — Kiro 2건 + Codex 9건 (MAJOR 7, MINOR 2). 전부 채택 (기각 없음):
- Kiro: 부호 있는 정수 입력 거부 (Codex 7과 동일). 진단 결과는 제외 사유가 될 수 없음 + 후보 등록부가 마감 커밋에 포함 (체리피킹 주제의 구체적 메커니즘만 봉합, attestation 재요구는 §7 잔여 유지).
- Codex: (1) run_id에 유효 캘리브레이션 (오버라이드 적용 후) 해시 포함. (2) diagnose 전제조건 명시 (G1 보고서·예비 등록 원격 도달·입력 해시). (3) finalize는 실행 중인 자기 코어 해시도 대조. (4) role에 excluded 추가 + 역할별 필수 필드 차등 (secondary/excluded 행 표현 가능하게). (5) finalize 완전성 검사 (행 x 실행 종류별 결과 정확히 1개). (6) i18n sink 레지스트리 + 허용 패턴 + fail-closed + tr 컨텍스트 규칙. (8) 사전 제외 90 nm은 ECD 조건에만. (9) fixture 대비 모델 한계를 §7에 명시.
-> v32 작성.

## Round 33 — Kiro 3건 + Codex 10건 (CRITICAL 1, MAJOR 8, MINOR 1 + UNVERIFIED 1)
전부 채택 (UNVERIFIED 1건은 명세 결함이 아니라 문헌 단계의 작업 — 보고서에 플래그):
- sink 레지스트리에 QComboBox 아이템 API + 모델 headerData 생산자 명시 (Kiro·Codex 공통).
- 환경 강제를 잠금 파일 전체 대조로 sweep.
- ECD 보고값 > 2 um 조건을 사전 제외 (prior 상한).
- aggregation에 multi_field_unknown 상태 추가 (자동으로 aggregation_unmatched 캡).
- intercept 행의 population = all_labels로 표현, population_sensitive는 ECD 전용 명시.
- secondary modality 계약 정합 (거부는 primary만, secondary는 기록).
- 분포 증거 열 (distribution_evidence, sub90_fraction_reported, sub90_source) + 90 nm 걸침 bin의 비례 배분 규칙.
- §7 주장을 집계 일치로 축소 (실영상 객체 정확도는 fixture 범위만).
- 연산자 동결: 배경·fixture blur = scipy gaussian_filter (reflect, truncate 4.0), gradient = dilation-erosion disk(1), EDT = scipy, Otsu = skimage.
- TSA 신뢰 앵커를 등록 패키지에 고정.
- SD는 표본 표준편차 (ddof=1).
-> v33 작성.

## Round 34 — Kiro 4건 + Codex 7건 (CRITICAL 1, MAJOR 2-3, MINOR 4). 전부 채택:
- 판정 단계 재구성: 단계 A2 (비교 가능성 캡 — aggregation_unmatched/population_sensitive/population_mismatch/rounding_dominated)를 단계 B 앞에 둔다. multi_field_unknown은 A2에서 종료 (수치·추세 평가 없음). sd_outside는 단계 D에 잔류.
- population_sensitive의 두 평균은 조건의 등록 집계 방식으로 계산 (진단 풀링 비율과 구분 명시).
- FIXTURE_BASELINE에 G1 표준 입력 세트 (이미지별 cal·ROI + 표준 config) 해시 추가.
- G1 복원 오차 공식 명시 (|pred-truth|/truth, 원시 비율로 판정).
- 잠금 의미 정의 (이름·버전 집합 + 플랫폼 wheel 해시 대조).
- QGroupBox는 setTitle로 정정 + 생성자 제목 인자도 sink 분류.
- TranslatedText.format 의미 (재배열·반복 허용, 인자 재스캔 없음, 누락 시 assert) + 스모크 케이스.
- locale 영속성 동작 정의 + 저장-재시작 왕복 테스트.
- 잘림 검사를 헤더 섹션·콤보 아이템 단위까지.
-> v34 작성.

## Round 35 — Kiro 3건 + Codex 9건 (CRITICAL 1 공통, MAJOR 5, MINOR 3). 전부 채택:
- 환경 검사 정정: 설치 시점 wheel 해시 검증 (pip --require-hashes 방식) + 실행 시점 (이름·버전) 집합 일치와 RECORD 무결성 대조로 분리. 아카이브 해시와 설치 파일 해시의 범주 오류 해소.
- 진단 모집단은 조건에 등록된 비교 모집단을 따름.
- 단계 순서 재배열: 이탈 (단계 C)을 수치·추세 (B) 앞의 자격 게이트로 — 이탈 조건이 낀 추세 쌍은 무효, 파트너에게 FAIL이 남지 않음.
- sink 레지스트리에 QListWidget 아이템·setPlaceholderText 추가. headerData는 앱 소유 (번역) vs 파일 유래 (raw)로 분리.
- 조건 그룹 불변식: 같은 (paper, condition) 행들은 보고값·집계·통계·모집단·role·series가 일치해야 함.
- diagnose의 G1 보고서 인증을 batch와 동일 수준으로.
- 오류 코드: 발생 지점도 레지스트리 대조 (미등록 코드로 예외를 만들면 테스트 실패), 미지 코드는 폴백 템플릿.
- locale 정규화표 (language 기준 매핑).
- 크로스 PC 상대차 공식 (쌍별 대칭 상대차) 명시.
-> v35 작성.

## Round 36 — Kiro 5건 (CRITICAL 1) + Codex 9건 (MAJOR 7, MINOR 2, UNVERIFIED 1). UNVERIFIED (문헌 적격성)는 문헌 단계 작업으로 기존 플래그 유지, 나머지 전부 채택:
- 마감 등록은 예비 등록과 입력·분류 내용이 동일해야 함 (추가 = 진단 산출물 + 마감 토큰뿐). 변경 필요 시 DEVELOPMENT로 재시작.
- aggregation_unmatched 캡에서 SD 조건 제거 — 재현할 수 없는 다필드 집계는 SD 유무와 무관하게 캡.
- ROI 검증에 스트립 기하 강제 (겹침 금지 + 스트립 있는 패널은 여집합 직사각형과 정확히 일치).
- 설치 무결성 정본 = 패키지 자신의 RECORD가 아니라 repo에 커밋된 파일 해시 manifest.
- batch/diagnose/finalize의 직접 입력 캘리브레이션 거부는 무조건 (analyze 전용임을 명시).
- §4.1·§4.2의 단계 D 잔재 참조를 A2로 sweep + 결정표 케이스 추가.
- 결과 manifest 항목 스키마: (row_id, run_kind) 키 + 항목별 config·override·산출 해시 바인딩.
- 합성 그림 패널 추출 계약: parent_sha256 + panel_bbox 기록, crop만 허용.
- 조건 불변식에 distribution_evidence 3필드 추가.
- reported_sd_verbatim + 파싱·검증 규칙.
- 논문별 condition inventory + axis_label로 series 분리 거부를 실행 가능하게.
- 데이터 인자 템플릿은 PlainText 렌더링.
- 빈 결과 의미: no_grains_detected는 라벨 0개만, 진단 비율 분모 0이면 null + 캡 미발동.
-> v36 작성.

## Round 37 — Kiro 4건 + Codex 8건 (CRITICAL 1, MAJOR 3, HIGH 2, MINOR 5). 채택 11건, 잔여 1건:
- 타임스탬프 다이제스트 = 등록 인덱스 (CSV·후보 등록부·조건 인벤토리 바이트 + 전 입력·config·코어 해시 전이 포함).
- u 정본은 검증된 sidecar 도출값; CSV bar_px·u는 사본으로 일치 강제.
- 패널 추출 검증: 원본 그림을 복호해 panel_bbox로 잘라 등록 패널 픽셀과 대조.
- 잠금·실험 정체성에 Python 구현·버전·ABI 추가 + 플랫폼별 설치 파일 manifest 선택 규칙.
- primary ROI: 전체 패널 + annotation_free_confirmed=true 이거나, 유효한 가장자리 스트립의 여집합과 정확히 일치 — 그 외 조합 거부.
- 90 nm 걸침 bin: 양쪽 극단으로 계산해 10% 판정이 갈리면 불확정으로 보고 캡 적용 (fail-closed).
- QFileDialog 캡션을 sink 레지스트리에 추가.
- 모집단 N=0 (N_all>0) = insufficient_grains로 명시.
- multi_field_unknown은 단계 A보다 먼저 A2로 종료.
- 릴리스 게이트: 태그·앱 버전·CITATION 버전 일치 검사.
- 기각·잔여 문서화 1건: 보고 정밀도의 끝 0 도출 규칙은 사전등록 규약이며 rounding_dominated 캡이 최악을 막는다 — §7 잔여로 명시 (재설계 요구는 기각).
-> v37 작성.

## Round 38 — Kiro 3건 + Codex 9건. attestation CRITICAL은 7회차 재요구로 기각 (§7 잔여 유지). 나머지 채택:
- 실험 정체성 분리: 플랫폼 중립 정체성 (코어·config·잠금 패키지 집합) + 플랫폼별 런타임 기록. 크로스 PC 동일성은 중립 부분으로 판정.
- 팔레트 PNG의 투명도 (tRNS)도 알파로 취급해 검정 합성.
- 민감도 순서 flip은 추세 규칙과 같은 비동률 쌍 집합에서만, 엄격한 역전만 flip (동률화는 아님).
- sub90_fraction_reported에 indeterminate 인코딩 추가 + A2 해석 규칙.
- 효과 분해는 조건의 등록 집계 방식을 따름; 공통 매칭이 빈 패널은 분해에서 제외하고 보고.
- finalize는 summary 내부 정체성 필드와 라벨 해시까지 항목 바인딩과 대조.
- G1 실행 전 대조에 표준 입력 세트를 명시 열거.
- i18n 게이트: 로드된 .qm에서 추출 키 전수 조회 assert.
- 감사 위험 점수 모집단 = border_excluded 게이트 통과 라벨 (제외 적용 전).
- vendor/ 트리 전체 해시 대조를 회귀·baseline에 추가.
-> v38 작성.

## Round 39 — Kiro 2건 + Codex 9건 (MAJOR 4). 중대: Codex가 명세 파이프라인을 직접 구현해 G1 조건에서 groove 마스크가 전체 픽셀의 55.5%를 차지 (진짜 경계 12.5%)해 ECD -15에서 -20%·N -43에서 -50%로 합격 불가함을 실증. 설계 수정으로 대응:
- groove 마스크 정의를 B (CLAHE 후 경계 증거 맵)의 Otsu에서 **평탄화 비율 R' = I / Gaussian 배경 (CLAHE 전)의 Otsu** 로 교체. CLAHE의 내부 노이즈 증폭이 마스크를 오염시키는 경로를 차단. B는 watershed 표면 전용으로 강등.
- 진단 산출물 해시를 마감 타임스탬프 다이제스트에 포함.
- 민감도 flip: 대상 쌍에서 변형 순서 관계가 primary와 다르면 (역전·동률화 모두) flip.
- 설치 파일 manifest 대조 정책: site-packages payload만, __pycache__·pyc·진입점 스크립트 제외.
- 생성기 완전 명세 보강 (RNG draw 레이아웃·픽셀 중심·동률 규칙·uint8 양자화).
- QMessageBox 정적 메서드는 데이터 인자 없는 메시지만; 기준 창 1340x860 고정, 스크린샷은 구조 대조.
- qtbase 카탈로그 포함 시 함께 로드.
- 풀 확장 검색 프로토콜은 배치 1 예비 등록과 같은 패키지에 사전 고정.
-> v39 작성. G1 실증은 구현 단계 게이트로 남아 있으며, 이 설계 수정이 합격한다는 보장은 없다 — 실패하면 설계 개정 라운드로 복귀한다 (월요일 보고서에 명시).

## Round 40 — Codex는 사용 한도 (08:11 KST 해제)로 결석. Kiro 3건 채택:
- finalize가 등록 입력으로 동결 코어를 재실행해 산출물 재현을 요구 (라벨 맵 바이트 동일, 수치 대칭 상대차 이내) — 판정은 재현 가능한 결과에만 발급. §7 attestation 잔여는 이에 맞춰 축소 서술.
- 스케일바 정체성: 등록에 bar_label_verbatim (그림에 인쇄된 바 라벨 원문)을 추가하고 입력값과 파싱 대조; 클릭 오버레이를 등록 패키지에 보존. 클릭-바 대응 자체는 조작자 선언으로 명시.
- fixture target은 mean-area 기준 공칭값임을 명시하고 조건별 GT mean/median 실측을 유효성 기록에 남김.
- 스파이크 리뷰 (subagent)에서 나온 명세 모호성 3건 고정: round는 round-half-up, percentile은 numpy 기본 (linear), peak_local_max는 skimage 기본 threshold.
-> v40 작성. 별도로 G1 feasibility 스파이크를 맥미니에서 실행 중 (v39 파이프라인 그대로 + 리뷰로 잡은 스파이크 결함 4건 수정).

## G1 스파이크 1차 결과 (2026-10-24 05:55, v39 파이프라인 충실 구현, 맥미니): 12장 중 완료된 8장 전부 FAIL.
- groove 비율은 정상화 (0.04-0.22)됐으나 과분할이 지배적: N 오차 +40%에서 +373%, 객체 매칭 0.16-0.62. DT 피크 마커가 긴 Voronoi 셀마다 복수 피크를 만들고, R' Otsu 마스크가 시드마다 불안정 (0.04 vs 0.216).
- 결론: 마커 전략과 마스크 안정화가 설계 수준에서 추가 개발이 필요하다. 동결 명세만으로 구현에 들어가는 것은 불가 — fixture를 테스트벤치로 설계 반복을 먼저 수행하고, 합격 구성을 명세에 동결한 뒤 리뷰 루프에 재상정한다 (월요일 보고서 핵심 항목).

## 스파이크 진단 (2026-10-24 06:05):
- 300/600 nm 조건 + core 마커 (core_frac 0.12): 분할 자체는 거의 완벽 (ECD 오차 0.3-4%, 매칭 0.96-1.00). 그러나 L̄ 오차 25-33% — 원인은 watershed 경계의 지그재그 (CLAHE 기반 B 표면의 노이즈)로 절편 segment 수가 부풀기 때문 (진단: GT 137 vs 생산 182 segments, 두 절편 구현은 서로 정확히 일치).
- 150 nm 조건: 병합 (마스크 간극, 작은 셀 사이 groove 누락)과 경계 변위가 겹쳐 매칭 0.72-0.84. d_expected 300 고정 하에서 코어 반경이 작은 셀에 비해 과대.
- 설계 반복 방향: (1) watershed 표면을 1 - R'_s (평활한 평탄화 비율)로 교체해 경계 지그재그 제거 시도, (2) 코어 임계를 DT 피크 높이 중앙값 기반 적응형으로 (마커는 알고리즘 내부 사항; 게이트·추정량은 d_expected 기준 유지).

## Round 41 — Kiro 1건 (CRITICAL 표기). 부분 채택:
- 분포 증거 없는 ECD 조건의 모집단 비교 가능성이 진단 관측량의 문서화된 사각 (병합된 sub-90 결정립)에 기대는 것은 사실이나, diagnostic-only 조건 전부를 INCONCLUSIVE로 만드는 요구는 r31/r32에서 정한 균형 (조건별 증거 등급 공개)을 뒤집는 재요구라 기각. 대신 검증 보고서가 PASS한 ECD primary를 distribution-backed / diagnostic-only로 나눠 첫머리에 명시하게 하고, §7에 diagnostic-only 조건의 모집단 주장이 그 사각만큼 제한됨을 명시 (v41 반영 예정 — 단, 스파이크 설계 반복 결과를 함께 반영해 v41을 한 번에 낸다).

## G1 스파이크 절제 실험 최종 결과 (2026-10-24 06:10, 맥미니, 12장 = 6조건 x 2시드):
- D (적응 코어 + CLAHE 표면): ECD/N/매칭 우수하나 Lbar 오차 25-31%로 전장 실패 — CLAHE 표면의 경계 지그재그가 segment 계수를 부풀림 (GT 137 vs 생산 182 segments로 진단 확정).
- E (적응 코어 + percentile rescale(1 - R_s) 표면): **12/12 합격** — ECD 오차 최대 4.5%, N 오차 최대 7.4%, Lbar 오차 최대 7.5%, 매칭 최소 93%, 평균 IoU 최소 0.97. 150 nm 조건 (prior 2배 불일치)도 여유 있게 통과.
- F (고정 코어 0.12 + 비율 표면): Lbar는 고쳐졌으나 150 nm 매칭 0.66-0.82로 실패 — 적응 코어의 필요성 확정.
- -> v41: §2.3 파이프라인을 E 구성으로 교체 (CLAHE/gradient 맵 제거, groove 마스크 = 평활 비율 Otsu, 마커 = DT 피크 중앙값 기반 적응 코어, 표면 = 비율 역수). Kiro r41 부분 채택 (증거 등급 명시)도 반영.
