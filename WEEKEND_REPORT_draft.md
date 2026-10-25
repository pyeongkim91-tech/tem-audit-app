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
- 정식 G1: r66 무결 판정이 나면 그 코드로 확정. 현 단계 (v68): 맥미니 PASS 12/12 (아래 6절), VM 실행 중.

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

- 명세: ~/workspace/tem-audit-app/FEATURE_SPEC_i18n_grain_v68.md (최신)
- 리뷰 전 기록: ~/workspace/tem-audit-app/review_notes_spec_r1.md
- 문헌: grain_validation/ (LITERATURE_CANDIDATES.md, EXPANSION_CANDIDATE_REGISTER.md, methods_check/METHODS_CHECK_batch1.md)
- 코드: audit_app/grain_core.py, grain_cli.py, grain_reference.py; 테스트 tests/test_grain_units.py, test_grain_judge.py

## 6. 2026-10-24 저녁 — 세션 일원화와 v58-v68

- **세션 일원화 (사용자 지시 20:42)**: TEM 작업 창구를 이 세션으로 단일화. 오전에 다른 세션이 진행한 v60-v64 작업 (grain_view.py, G1 9/12 등)은 전부 디스크 원본으로 재검증한 뒤 인수했다.
- r59-r62 (Codex·Kiro): pooled 비율 반례 → 단계 B2 신설 (r60), B2 분모 교정 (r61), attempts 종결 판정 체인 + paper_field_count (r63), 예비 등록 2-커밋 정의 (v64).
- r63 Codex: MAJOR 2 — B2 hull 오류 (끊긴 도달 집합을 볼록 껍질로 판정) → branch-union 판정으로 교체; 무마커 전경 성분의 침묵 흡수 → step 3b fail-closed 도입 (v65).
- r64: Codex CRITICAL (진단 게이트 45 nm와 primary 90 nm 사이에서만 발화하는 종료를 단계 A가 이미 처리한다는 명세 문장이 거짓) → diagnostic_failed 처분 + A2 캡; MAJOR (N=1 branch가 FAIL을 구제) → branch 보고 가능성 규칙. Kiro HIGH (sub-gate 성분들의 누적 흡수) → 합계 기준 (v66).
- r65: Codex MAJOR 2는 규칙 변경 없이 명세 명시로 처분 (pooled 임계는 집계 개체군 기준; aggregation_unmatched는 연산자 재현이 대상). Kiro HIGH (흡수 오염) → 마스킹 채택 (v67).
- **정정 보고 2건**: (1) 단위 테스트 "83건 통과"는 오류였다 — 3-인자 check() 호출이 스위트를 중간에 중단시켜 해당 검사가 실행된 적이 없었고, 캡슐형 테스트 도형도 능선 피크 때문에 스스로 시딩되고 있었다. 전부 고쳐 재실행 (84건). (2) VM GUI 스모크 통과 기록은 철회 — VM에는 libEGL이 없어 Qt 실행 자체가 불가했고, GUI 검증은 맥미니에서 수행 (GrainView 제외 E2E + MainWindow 스모크 통과).
- **G1 프로브가 설계를 뒤집었다 (v68)**: v67 코드로 fixture를 돌리자 12개 중 4개가 unseeded_foreground로 종료. 해부 결과 그 성분은 폭 불균일 모집단에서 τ 아래로 떨어진 온전한 GT 결정립 셀 (55,822 px, DT 62.3 < τ 72.3). 세 라운드에 걸쳐 쌓은 종료·마스킹 처분은 정상 이미지를 거부하는 것이어서 폐기하고, 마커 없는 성분에 DT argmax 시드를 주는 component seeding으로 근본 교체했다. 함께 발견·수정한 것: fixture 무결과 시 판정 코드 크래시 (무결과 = 사유 기록 + G1 실패로 규정), FIXTURE_BASELINE의 플랫폼별 항목화 (PNG 바이트는 CPU 아키텍처 간 비휴대 — GT·경계·조건은 일치 실측).
- **검증 (v68)**: 판정표 53 · 단위 84 전부 통과. **맥미니 G1 PASS 12/12** (플랫폼 항목 명시 생성 후). VM (linux-x86_64) 항목 재생성 + 판정 실행 중.
- r66 (v68 + 구현 코드 첨부): Codex Sol · Kiro 실행 중.

## 7. 2026-10-24-25 밤 — G1 프로브 이후와 r66

- **G1 PASS (v68 코드)**: 맥미니 · VM 양 플랫폼 12/12. component seeding이 종료되던 fixture 4개를 전부 구했다.
- **r66 (Codex NOT-READY: CRITICAL 2 · MAJOR 11 · MINOR 1 / Kiro CRITICAL 2 · HIGH 7)**: 문서만 보던 라운드와 달리 코드를 첨부하자 등록·finalize 기계의 미실행 경로에서 실결함이 나왔다. 대표: 마감 manifest가 자기 커밋 해시를 담는다는 순환 (등록 커밋의 출처를 attestation으로 단일화), 예비↔마감 동등성이 CSV 해시 대조뿐이던 것 (트리 대 트리 전이 강제로 교체), 원격 도달 가능성이 선언 원격과 무관하게 판정되던 것, finalize가 결과 트리를 커밋과 대조하지 않던 것, B2 소멸 규칙의 FAIL 후보 누락, trend 기록이 수치 flip과 혼선되던 것, 등록 열거형 미검증 (판정표 테스트 도우미의 잘못된 기본값이 캡을 우회하고 있었다). Kiro의 CRITICAL 1건은 리뷰 패킷에 grain_reference.py를 빠뜨린 내 누락이라 기각 (저장소에는 존재).
- **v69 발행 + 전수 수정**: 판정표 57 · 단위 104 전부 통과 (git 결합부는 임시 repo로 직접 검증). 기준선은 v69 코드로 양 플랫폼 재생성 중, G1 재실행 중. r67 (Codex · Kiro) 실행 중.
- 솔직한 잔여: 진단·배치·finalize의 명령 수준 실해피패스는 아직 없다 — §6 크로스 PC 게이트의 "판정 재현 세트"가 그 자리이며, 배치 1이 primary 부재로 시작 자체를 못 하는 동안에는 만들 대상 (실등록 패키지)이 없다. 등록 repo 원격 (GitHub vs 맥북 bare)과 묶어 월요일 결정 사항으로 남긴다.

## 8. 2026-10-25 새벽 (r66-r68, G1 v70-v71, 자체 발견 결함)

- r66 (v68 대상): Codex NOT-READY (CRITICAL 2·MAJOR 11·MINOR 1), Kiro CRITICAL 2·HIGH 7. 등록 attestation 자기참조, 마감 전이 트리 대조, 원격 도달 가능성 결합, B2 소멸 분기, enum 검증 등 17건 채택·구현 → v69. 판정표 57·단위 104.
- v69 G1: VM PASS. 맥미니 FAIL — fixture는 통과했으나 내장 단위 스위트가 macOS에서 4건 실패. 원인은 git 경로의 /var 심볼릭 링크 경계 (rev-parse 실경로와 호출자 경로의 relpath 불일치). realpath 정본화로 수정, 맥미니 스위트 전수 통과. **크로스 플랫폼 실행이 실제로 결함을 잡은 사례.**
- r67 (v69 대상): Codex NOT-READY (CRITICAL 3 — B2 풀링 소멸 상태 누락, 진단의 예비 커밋 결합 부재, 후보 등록부 부재 허용), Kiro CRITICAL 1·HIGH 4. 전수 검증 후 13건 채택·구현 → v70. 행 수준 입력 이탈 분리 (load 4-tuple), 진단 트리 결합, 트리 양방향 대조 + labels.tif 실독, 도달 가능성 prune fetch 포함. 판정표 59·단위 117.
- r68 (v70 대상): Codex NOT-READY (CRITICAL 2 — TSA "Accuracy: unspecified"를 0초로 파싱하던 결함, NaN 보고 SD가 단계 D를 우회해 INCONCLUSIVE를 PASS로 바꾸던 실증 사례), Kiro HIGH 3. → v71. 풀링 보고 하한의 조건 수준 판정 (N=20+20 풀링 보고 가능), 행 이탈 분리 완성, 인벤토리 완결성, 등록부 내용 계약, panel_bbox 검증, 섭동 정규화 패널별화 포함. 판정표 61·단위 126.
- **자체 발견 (리뷰어 아님)**: v69의 run_id 공식 변경 (JSON 목록 → 연결 해시)이 GUI의 재계산 함수에 반영되지 않아, Grain 탭이 CLI 실행을 전부 stale로 거부하던 결함. 어느 리뷰 채널도 잡지 못했고, GUI E2E를 재실행하는 과정에서 드러났다. 공식 통일 + 단위 테스트 고정 + 맥미니 GUI E2E 재실행 통과 (제외 62→61, stale 원장 fail-closed).
- G1 v70: VM PASS (12/12 + 두 스위트). v71 기준선 재생성·양 플랫폼 G1·r69는 진행 중.

## 9. 2026-10-25 (r69-r74, v72-v76, G1 전 버전 양 플랫폼 PASS, 디스크 사건 2건)

- **리뷰 루프 계속**: r69 (v71) → v72, r70 (v72) → v73, r71 (v73) → v74, r72 (v74) → v75, r73 (v75) → v76, r74 (v76) 진행 중. 라운드마다 Codex Sol + Kiro 병렬, 라운드당 실질 결함 5-11건 채택·수정, 스위트와 G1로 검증. 반복 재제기 항목 (확증성의 조작자 독립성, i18n 하드코딩 문자열, 외부 레지스트리)은 문서화된 잔여로 처분을 유지했고, r73에서 Codex가 i18n 항목은 "설계 결함 아님"으로 명시 동의했다.
- **대표적 실질 결함들**: G1 보고서가 스위트를 검사만 하고 인증하지 않던 문제 (스위트 소스 해시를 기준선에 동결·대조하도록 교체), pooled 집계와 캘리브레이션 엔벨롭의 의미론 불일치 2건 (빈 패널 처리), 진단 면적의 픽셀 풀링 (해상도 의존 캡), finalize 재실행 대조의 범위 부족 (절편 블록·입자별 기록), second_calibration이 스키마에 없어 공급 자체가 불가능하던 문제, 등록 식별자 규칙이 제외 행의 빈 panel_id를 오거부하던 자기 회귀.
- **G1 게이트**: v71-v76 전 버전 VM + 맥미니 양 플랫폼 PASS 12/12 (스위트 포함). v75부터는 게이트가 git 커밋 바인딩까지 요구하고, v76부터는 작업 트리·추적·HEAD blob 일치가 게이트 전제다.
- **디스크 사건 1 (맥미니)**: 2026-10-25 01:40경 G1 실행이 여유 122 Mi로 실패 (Errno 28). 내 작업물은 3 GB 수준이었고 원인은 미확인. 이후 같은 날 02:58·05:37 실측에서 Data 볼륨 여유 97-98 Gi로 회복된 것을 확인했다 (원인 미확정으로 기록).
- **디스크 사건 2 (VM /tmp)**: VM의 /tmp는 512 MB tmpfs라 단위 스위트의 fixture 쓰기가 가득 차 Errno 28로 중단됐다. 이후 모든 스위트 실행은 TMPDIR을 workspace 아래로 고정한다.
- **구현 단계 부채 (명세 결함 아님, 구현 단계에서 처리)**: i18n 문자열 국제화 (grain_view 포함), §2.7 GUI 캘리브레이션·ROI 저작 워크플로우 (2클릭 스케일바, ROI 그리기).

## 10. 2026-10-25 오전 (r74-r76, v77-v78)

- **r74 (v76 대상)**: CRITICAL 2건이 모두 직전 수정에서 온 내 결함이었다. finalize 입자 대조가 작성자 계약에 없는 필드를 색인해 전 판정이 죽는 문제 (작성자 계약 통일로 처분), pooled 0-기여 규칙이 분석 종료 패널까지 삼켜 조건이 PASS할 수 있던 문제 (종료 플래그 분리로 처분).
- **r75 (v77 대상)**: CRITICAL 1건도 내 v77 수정의 회귀 — 완료 상태인 partial을 무결과로 취급해 유효 조건을 버렸다 (완료 어휘 {ok, partial}로 처분). GUI underlay도 같은 라운드에서 잡혔다 (반환값 unpack 버그, 맥미니 차분 프로브로 픽셀 검증 완료, 평균 채널차 112).
- **패턴에 대한 자체 평가**: 최근 라운드의 결함은 원본 설계보다 "직전 라운드 수정의 부작용" 비중이 커졌다. 처분할 때마다 그 수정이 닿는 계약 전체 (작성자↔소비자, 상태 어휘, 집계 의미론)를 먼저 전수 확인하는 것으로 절차를 바꿨다.
- **G1**: v77·v78 모두 양 플랫폼 PASS 12/12 (스위트 판정 70 · 단위 164 수준으로 성장).
- **r76 (v78 대상)**: Codex NOT-READY (CRITICAL 1 — G1 보고서 인증이 per_image를 보지 않아 verdict만 PASS인 빈 보고서가 batch 전제를 충족하던 문제; MAJOR — 음수 TSA accuracy의 순서 판정 역전, 이탈 행 산출물 검사의 repo 전체 과잉 스코프, underlay 무인증 합성; 구현 간극 2건) / Kiro CRITICAL 1 (accuracy 역전과 동일 건) · HIGH 2 (risk_flags 미인증 캐시, i18n 재제기) · MEDIUM 1. → v79로 처분: 인증에 per_image 대조 추가, accuracy 정의역 강제, 부재 검사를 결과 서브트리로 한정, underlay 해시 바인딩 + 실패 경고, risk_flags 재계산 대조, 소수 초 6자리 초과 수용, status 부재 summary의 fail-closed, fixture 무결과 분기의 독립 프로브 (스위트 내 게이트 재귀 회피).
- **G1**: v77·v78 모두 양 플랫폼 PASS 12/12 (스위트 판정 70 · 단위 167 수준으로 성장). v79 G1은 양 플랫폼 PASS 12/12로 확정됐고 (VM 기준선 커밋 ad794e5 바인딩), fixture 무결과 프로브도 통과했다 (코어를 종료로 스텁하면 12장 전부가 사유를 기록한 FAIL로 남는다). 도중에 내 정리 명령이 실행 중이던 VM 게이트의 출력 폴더를 지워 게이트 1회가 중단됐고 재실행으로 복구했다 — 실행 중 산출물 폴더를 정리 대상에 넣은 내 실수다. r77 (v79 대상) 판정이 무결이면 그 트리가 동결 트리이고 G1 보고가 동결 증거가 된다.
- **범위 판단 재료 (월요일 결정용)**: r74-r76 세 라운드 연속으로 CRITICAL이 인증·판정 껍데기 (§2.6/§2.9/§4.x)에서 나왔고, 그중 상당수는 직전 라운드 수정의 회귀였다. 측정 코어 (§2.3)와 판정 의미론은 v68 이후 안정적이다. 선택지: (a) 루프를 무결까지 계속 (현재 경로), (b) 인증 계층을 DEVELOPMENT 등급으로 문서화하고 동결 범위를 측정 코어 + 판정표로 좁혀 문헌 검증을 추세 수준으로 먼저 닫는 범위 축소. 어느 쪽이든 문헌 배치 1의 수치 primary 0건이라는 병목은 별개로 남아 있다 (방법 기술 부재가 원인, 기준 완화 없음).

## 11. 2026-10-25 오후 (r77-r79, v80-v82, r80 진행 중)

- **r77 (v79 대상)**: Codex는 ChatGPT 사용 한도로 판정 없이 무효 종료됐다 (한도 해제 후에도 재시도분 같은 오류). Kiro 단독 판정으로 처분: HIGH 1 — v79의 risk_flags 재계산이 summary 기록 중앙값을 신뢰해 중앙값+플래그 동시 편집이 통과했다 → 중앙값을 인증된 입자 목록에서 재계산·대조. MEDIUM 2 — ROI 크롭 부재·형상 불일치의 조용한 폴백 (명시 경고로 승격), fixture 생성기 Voronoi 동률 규칙 (§2.6 최저 인덱스) 미보장 → 정확 동률만 재계산하는 헬퍼로 분리, 동결 산출물 불변 확인. → v80.
- **r78 (v80 대상)**: Codex 무효 2회차 (한도). Kiro HIGH 2: ① `used`/면적이 summary·CSV 텍스트에만 기대던 본체 결함 — groove 마스크를 산출물 (groove_mask.tif)로 저장하고 그 정본 해시를 run_id 7번째 성분으로 결합, 불러오기에서 면적·게이트 멤버십을 픽셀 규칙으로 전수 재계산하도록 바꿨다. 잔여는 "마스크·ledger·run_id까지 일괄 위조"로 축소돼 §2.5에 명시. ② i18n 재제기 — 종전 처분. MEDIUM: analyze 진입점의 헤더 읽기가 코드화 오류 밖 → image_load_failed로 감쌈. → v81, G1 양 플랫폼 PASS.
- **r79 (v81 대상)**: Codex 복귀 — NOT-READY (CRITICAL 1 · MAJOR 4 · MINOR 1), Kiro HIGH 5 (채택 3 · 축소 채택 1 · 기각 1). CRITICAL은 재현으로 확정한 실질 결함이다: 캘리브레이션 envelope가 구간 끝점과 겹치는 경계점의 내부 쪽 프로브를 만들지 않아, 끝점에서 진입하는 작은 입자들의 직전 모집단 branch 상한 (222.2 nm)이 사라지고 허용 가능한 추세 반전이 판정을 통과했다 (계산값 212.1 nm). 처분으로 판정 케이스 75를 추가해 동결했다 (양 조건 INCONCLUSIVE [calibration_sensitive]). MAJOR 4건: GUI가 캘리브레이션·config 값을 기록 해시 대조 없이 사용하던 문제 (값에서 해시 재계산 대조로 처분), finalize의 groove_mask.tif 미인증, 예비→마감 조상 관계 미강제, 잘린 PNG의 디코드 예외 누출. Kiro의 argv 지적 1건은 라인 순서 오독으로 기각 (재작성은 parse_args보다 앞선다), 시도 로그 헤드 검증은 축소 채택 (genesis 헤드 요구로 무효 로그 차단, 로그 통째 교체는 §7 운영자 공모 잔여).
- **G1 v82**: 양 플랫폼 PASS 12/12, 스위트 종료 코드 0/0, 스위트 해시 (판정 75케이스 · 단위 175 PASS) 양 플랫폼 동일. 동결 트리: VM d4ca16b, 맥미니 5dd088c. GUI E2E·overlay 프로브도 v82 코드로 재통과.
- **현재 상태**: r80 (Codex Sol + Kiro, v82 대상) 판정 대기 중. 무결 (양 채널 CRITICAL/MAJOR 없음)이 나오면 v82 트리가 동결 트리이고 G1 v82 보고가 동결 증거다. r80에서도 인증 계층 MAJOR가 다수 나오면 §10의 범위 축소 선택지를 월요일에 정식으로 올린다.
- **병목 재확인**: 측정·판정 코어는 v68 이후 동결 수준으로 안정적이고 결함은 계속 인증 껍데기에서만 나왔다. 문헌 배치 1은 수치 primary 0건이 확정 병목이다 (11건 방법 확인 전수 trend/secondary 강등 — 분야의 방법 기술 관행이 원인이며 기준은 완화하지 않았다). 동결 이후 확장 탐색 재실행 (~29건 예산 잔여)으로 primary 확보를 시도하고, 끝내 없으면 배치 1은 시작하지 않고 부족분을 기록한 채 월요일 결정을 받는다.

## 12. 2026-10-25 저녁 (r80, v83, G1 v83, r81 진행 중)

- **r80 (v82 대상)**: Codex NOT-READY (CRITICAL 0 · MAJOR 4 · MINOR 1), Kiro HIGH 2 · MEDIUM 1 (1건 기각). CRITICAL이 사라진 첫 라운드다. MAJOR 4건은 전부 실질 결함으로 확인했다: ① GUI 인증의 수치 구멍 3종 (NaN이 공차 비교를 무력화, ECD 블록 N: null 통과, summary grain_label 미대조), ② 표시값 미인증 (ROI 크롭 직사각형과 절편 블록이 인증 없이 표시됨), ③ 계보 승계가 이전 계보를 현재 경로로 찾아 규격대로 파일명을 나누면 승계 불가, ④ 같은 조건의 서로 다른 편차 코드가 배치 전체를 무효화 (§4.4 위반). Kiro의 기준선 경로 지적은 패킷 배치 착시로 기각 (실제 repo에서 G1 통과로 반증).
- **v83 처분**: 유한성 전면 강제 + label·N 대조, 표시값 재계산 인증 (groove 분율·절편 블록·ROI 직사각형 재도출, ROI 문서는 summary의 given_path로 해시 확인), 계보 내용 기준 탐색, 편차 코드 집합화, 손상 기준선의 INVALID 판정. 검증 중 탬퍼 프로브가 내 수정 자체의 결함 (지역 import가 모듈 import를 가려 GUI 불러오기 전체가 NameError로 죽는 상태)까지 잡아냈다 — 프로브가 없었다면 그 상태로 동결될 뻔했다. 프로브 9/9, 단위 179 PASS, 판정 76건, GUI E2E·overlay 재통과.
- **G1 v83**: 양 플랫폼 PASS 12/12 (VM 3173ad0 / 미니 00cd516), 스위트 해시 동일. r81 (Codex + Kiro) 판정 대기 중.
- **누적 패턴 평가 (월요일 판단 재료)**: 결함은 여전히 인증 껍데기에서 나오지만, 라운드당 강도는 CRITICAL 2건 (r74) → CRITICAL 1 (r75·r76) → CRITICAL 0 (r80)으로 낮아지고 있고, 측정 코어와 판정 의미론은 v68 이후 한 번도 흔들리지 않았다. r81에서 무결이 나오면 v83이 동결 트리다. 무결이 또 미뤄지면 §10의 범위 축소안을 정식으로 결정해 주시길 요청한다 — 루프 자체는 계속 돌릴 수 있지만, 기회비용 (문헌 확장 탐색·크로스 PC 검증·i18n이 전부 이 동결 뒤에 줄 서 있다)을 감안한 판단이 필요하다.
