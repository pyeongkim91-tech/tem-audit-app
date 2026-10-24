# 주말 작업 보고서 — 초안 (작성 중, 2026-10-24)

대상 작업: TEM Object Audit 앱 확장 — (1) i18n, (2) grain size 모듈.
사용자 지시 (2026-10-24 00:03): 설계 메모 → 리뷰 루프 무결까지 → grain 프로토타입 → 문헌 검증 → 리뷰 루프 반복. 월요일 전 개입 요청은 필수인 경우만.

## 1. 명세 리뷰 루프 (FEATURE_SPEC_i18n_grain)

- v1-v53: (이전 세션에서 누적 — review_notes_spec_r1.md에 라운드별 기록)
- v54: 시도 로그 (append-only) + 환경 잠금 해시 도입.
- r54: Kiro 3건 = 기결정 잔여 재론으로 기각 (근거 기록). Codex (v39 이후 첫 실질 리뷰) = CRITICAL 1 + MAJOR 5 + MINOR 3 → v55.
  - v55: 배치 1 시간선 단일화, 로그 계보 분리, 단계 E 쌍별 구간 검사 신규, 프레임/행 이탈 우선순위, sink 3분류, 분해 용어 정정, BUILD_REPORT macOS 기록 보강.
- 코드 검증 라운드 5 (독립, 보고 전용): v53-v55 주장 7건 전부 CONFIRMED-FIXED. judge 32/32, units 49/49 독립 재현.
- r55 Kiro: CRITICAL 2 + HIGH 1 → v56 (원격 호스트 의미 판정 — 127/8 전체 + 자기 인터페이스 해석 거부; 단계 B 쌍 집합 문언 정합). 시도 로그 원자성 요구는 기각 (책임 경계 = 첫 측정 단계인 진단; 진단 없는 예비 등록은 판정을 만들 수 없음).
- r55 Codex: CRITICAL 1 + MAJOR 5 + MINOR 3 → v57.
  - **CRITICAL: v55의 쌍별 구간 검사가 고정 모집단을 가정** — 캘리브레이션 스케일 변화 시 90 nm 게이트 출입으로 평균이 구간 밖으로 점프. 수치 반례 (A: 50개@90.5 + 59개@145 → ×1/1.01에서 143.56; B@×1/0.99 = 141.41 → 역전)를 직접 재계산해 확인. 검사를 게이트 인지 envelope으로 교체, 반례를 판정 테스트 #29로 고정.
  - manifest 결과/이탈 판별 스키마, 시도 로그 prefix-extension 검증, 마감 전이 열거, 니모닉 sink 확장, 라벨 해시 바이트 인코딩 + 테스트 벡터.
- r56: Kiro = CRITICAL 2 + HIGH 1 (ssh -G 하드닝만 부분 채택, 나머지 기결정 잔여 기각). Codex = CRITICAL 0 + MAJOR 2 + MINOR 4 — "측정 정의의 코어는 정합적" 명시. MAJOR 2건 (A2 캡이 trend secondary를 막음, 디지타이즈 값 스키마 부재)은 실재 → v58. 분석 후 적격 이탈의 기록 경로 부재 (MINOR로 분류됐으나 실구멍)도 findings 명령으로 구현.
- 코드 검증 라운드 6 (v58): 주장 5건 중 4건 CONFIRMED, 결함 3건 (finalize의 args.results 크래시, refusals 게이트 뒤 findings로 집행 불가, ssh 트리거가 git@ 전용) 전부 수정 + 회귀 테스트.
- r57: Kiro = CRITICAL 1 + HIGH 1 + MEDIUM 1 (계보 분리 우회, ssh 프록시, pooled envelope 부정확) 전부 범위 한정 채택. Codex = MAJOR 4 + MINOR 2 (동결 폴백 시간선, findings 판별 충돌, 재실행 권위, tr() 리터럴, 열 목록, 대화상자 예외) 전부 채택 → v59. 판정은 재실행 산출물로 계산하도록 finalize를 실제로 바꿨다.
- 코드 검증 라운드 7 (v59): 4건 CONFIRMED, pooled envelope 소멸 의미 결함 1건 수정 (검증자 합성 케이스를 회귀 테스트로 고정).
- r58: Kiro HIGH 1건 + Codex도 같은 모순을 독립 지목 — v59의 로그 승계가 이전 계보의 "성공한" 예비 등록까지 포기 기록을 요구해 후계 배치를 전부 거부하는 자기모순. 마감 manifest가 명명하는 예비 등록은 종결로 면제하는 규칙으로 수리 (검증 가능한 기록으로만 면제).
- 현재 스위트: units 68개·judge 37개 전부 통과 (VM, 수리분 포함 여부는 최종 실행으로 확정).

## 2. G1 게이트

- 스파이크 (E 구성): 12/12 PASS (설계 교체 근거).
- 예비 G1 (리뷰 전 코드): 12/12 PASS (2026-10-24 06:32, 맥미니).
- 정식 G1 (최종 동결 코드): [실행 후 기입]

## 3. 문헌 검증 — 방법 확인 결과 (11건)

수치 primary 확보: **0건** (ECD 0, intercept 0). 기준 완화 없음.

| 논문 | 판정 | 사유 |
|---|---|---|
| HGB, Small Science 2023 | trend/secondary | ImageJ 추정량 미기재 (본문·SI 전수 확인) |
| AIP Advances 2022 | trend/secondary | ImageJ 사용만 명시, 추정량 없음 |
| SCPA, Nanomaterials 2022 | trend/secondary | 세는 규칙 (선 길이/입자 수)은 동결 추정량과 일치하나, 선 샘플링 (개수·방향·배치)이 본문·SI·Fig. S1 어디에도 없음 — Fig. S1은 요약 차트 |
| ACS AEM 2025 | trend/secondary | "ASTM-E112" 라벨뿐, SI에 절차 전무 + ImageJ 추정 서술과 충돌 |
| JMCC 2025 | trend/secondary | 절차 온전히 문서화됐으나 경계 교차점 계수 (E112)라 동결 구간 계수와 추정량이 다르고 무작위 선 샘플링 |
| RSC Adv 2015 spray | trend/secondary | 추정 방법 자체가 없음 |
| EES 2024 nanogel | trend/secondary | 본문·ESI 모두 추정 절차 없음 |
| Nanomaterials 2024 | trend/secondary | 캡션의 ImageJ 언급뿐 |
| Molecules 2021 | primary 제외 | Feret 평균 — 두 추정량 계열 모두와 비호환 (문서화됨) |
| Adv. Electron. Mater. 2021 | primary 제외 | 단일 조건, 근사값 1개 |
| EPJ PV 2024 | 제외 (약한 trend) | 방법 서술 전무 |

- 구조적 소견: 이 분야는 ImageJ 평균의 추정량과 절편법의 샘플링 기하를 거의 보고하지 않는다. 동결된 확인 가능성 기준이 정확히 그 지점에서 걸러낸다.
- 남은 절차 (사전등록된 프로토콜 안): 동결 커밋 후 8개 질의 재실행 + 예비 큐 (JPCL 2025 등). 방법 확인 예산 40건 중 11건 소진.

## 4. 미결 질문 (월요일)

1. **G2 배치 구성 불가 시 방향**: 재실행·예비 큐까지 소진해도 수치 primary가 없으면 배치 마감 술어를 채울 수 없다. 선택지 — (a) trend 수준 검증 + 부족분 기록으로 모듈을 내고 검증 범위를 정직하게 표기, (b) 문헌 풀을 인접 분야 (비페로브스카이트 박막)로 넓히는 명세 개정, (c) 자체 합성 bulk 필름 SEM으로 1차 데이터 확보. 권고는 (a)+(c) 병행.
2. GitHub 비공개 repo 개설 (원격 도달 가능성 요건) — 맥북 bare repo로도 요건은 충족하나, 공개 전환 계획 (Paper 2 투고 시점)과 묶으면 GitHub가 낫다. 사용자 계정 작업 필요.
3. [리뷰 결과에 따라 추가]

## 5. 산출물 위치

- 명세: ~/workspace/tem-audit-app/FEATURE_SPEC_i18n_grain_v57.md (최신)
- 리뷰 전 기록: ~/workspace/tem-audit-app/review_notes_spec_r1.md
- 문헌: grain_validation/ (LITERATURE_CANDIDATES.md, EXPANSION_CANDIDATE_REGISTER.md, methods_check/METHODS_CHECK_batch1.md)
- 코드: audit_app/grain_core.py, grain_cli.py, grain_reference.py; 테스트 tests/test_grain_units.py, test_grain_judge.py
