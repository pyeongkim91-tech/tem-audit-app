1. **[CRITICAL] 보고서 본문이 실제로 소실돼 있습니다.**  
   [초안 79행](/Users/study/tem_grain_impl/tem-audit-app/grain_validation/VALIDATION_REPORT_DRAFT.md:79)은 “§4.1은 샘플링 요소 중 하나라도 미확인”에서 끊기며, 마지막 80행은 문자 그대로 `...[truncated 10528 chars]`입니다. 머리말이 예고한 5절·전략 B 자리표시자가 없고, 3.3절의 “전략 B 대상이 됐다(5절)” 참조도 연결되지 않습니다. 배치 2의 질의·등록 건수와 논문별 결과는 **초안 본문 부재로 미검증**입니다.

2. **[MAJOR] 동결 명세 §4와의 직접 대조는 미검증입니다.**  
   초안은 “FEATURE_SPEC_i18n_grain_v132 §4가 정본”이라고 명시하지만([초안 10행](/Users/study/tem_grain_impl/tem-audit-app/grain_validation/VALIDATION_REPORT_DRAFT.md:10)), 해당 파일을 작업 폴더와 프로젝트 하위에서 확보하지 못했습니다. 따라서 2.1–2.3절에 대해 **동결 정본과 일치한다는 판정은 불가**합니다. 마감 술어와 증거 등급이 배치 2 설계·프로토콜에 부합한다는 것까지만 확인했습니다.

3. **[MAJOR] 방법 확인 절차가 E1 증거만 허용하는 것처럼 서술돼 있습니다.**  
   [초안 19행](/Users/study/tem_grain_impl/tem-audit-app/grain_validation/VALIDATION_REPORT_DRAFT.md:19)은 “논문 본문과 SI 전문을 읽어 … 그 문장을 등록표에 인용할 수 있을 때만 primary”라고 합니다. 그러나 [배치 2 설계](/Users/study/tem_grain_impl/tem-audit-app/grain_validation/BATCH2_DESIGN.md:50)는 공개 산출물로 추정량을 확인하는 경로를, [같은 설계의 저자 확인 규칙](/Users/study/tem_grain_impl/tem-audit-app/grain_validation/BATCH2_DESIGN.md:68)은 보관된 저자 회신을 허용합니다. 초안 자체의 E2·E3 설명과도 충돌합니다. 출처별 확인 경로를 명시해야 합니다.

4. **[MAJOR] “판정 파이프라인”에 실제 수치 판정 절차가 빠져 있습니다.**  
   2.1절은 획득·호환성·등록 단계를 설명하지만, [문헌 후보 기록](/Users/study/tem_grain_impl/tem-audit-app/grain_validation/LITERATURE_CANDIDATES.md:6)이 명시한 “comparison interval from calibration and reported precision”, “PASS/BOUNDARY/FAIL/INCONCLUSIVE”, 조건 추세 재현을 설명하지 않습니다. 측정 미실시 보고서라면 제목을 ‘획득·편입 절차 요약’으로 좁히거나, 실행하지 않은 판정 단계도 구분해서 요약해야 합니다.

5. **[MAJOR] ‘전문 수준 방법 확인 21건’은 개별 기록보다 강한 표현입니다.**  
   [초안 48행](/Users/study/tem_grain_impl/tem-audit-app/grain_validation/VALIDATION_REPORT_DRAFT.md:48)은 전체를 “전문 수준”이라고 부릅니다. 그러나 ACS Energy Letters 확인 기록에는 “ACS paywall; abstract + bibliographic record establish the framing”이라고 명시돼 있습니다([재실행 기록 90행](/Users/study/tem_grain_impl/tem-audit-app/grain_validation/RERUN_SCREENING_batch1.md:90)). **21건이라는 집계는 일치하지만, 전부 전문 확인을 완료했다는 주장은 지지되지 않습니다.** 접근 제한 사례를 분리해야 합니다.

6. **[MAJOR] 전략 B의 종료 상태와 최종본 승격 조건이 부정확합니다.**  
   [초안 12행](/Users/study/tem_grain_impl/tem-audit-app/grain_validation/VALIDATION_REPORT_DRAFT.md:12)은 “두 배치 모두 문헌 획득 단계에서 종료”됐다고 하지만, [전략 B 상태 기록](/Users/study/tem_grain_impl/grain-batch2/strategyB_status.md:3)은 회신 창이 2026-11-24까지임을 명시합니다. 종료된 범위를 검색·방법 확인 경로로 한정해야 합니다.  
   또한 머리말의 “회신이 오면 … 최종본으로 승격”에는 무응답 마감 경로가 없습니다. 설계는 “No reply … → the batch-1 disposition stands”라고 규정하며([설계 68행](/Users/study/tem_grain_impl/tem-audit-app/grain_validation/BATCH2_DESIGN.md:68)), 회신이 와도 전문 보관·인용·호환성 판정이 필요합니다. 현재 문구는 무응답이면 결론을 불필요하게 유보하고, 회신 도착만으로는 승격 조건을 너무 약하게 설정합니다.

7. **[MAJOR] 배치 2 근거 기록도 반환 결과 전수성을 재구성하기에 부족합니다.**  
   [등록부 C3](/Users/study/tem_grain_impl/tem-audit-app/grain_validation/BATCH2_CANDIDATE_REGISTER.md:85)는 “7 results”라고 하지만 식별 가능한 결과는 6개이고, [C4](/Users/study/tem_grain_impl/tem-audit-app/grain_validation/BATCH2_CANDIDATE_REGISTER.md:90)는 “6 results”라고 하지만 식별자는 C4.1–5까지만 있습니다. 헤더 합계상 반환 결과는 102건이지만, 누락된 두 결과의 정체·처분은 **미검증**입니다. 이는 “every result … screened”라는 [프로토콜](/Users/study/tem_grain_impl/grain-batch2/BATCH2_PROTOCOL.md:18)의 이행 확인을 막는 근거 기록 결함입니다.

8. **[MINOR] SCPA의 값은 맞지만 ‘본문 진술 순서’라는 설명은 틀립니다.**  
   [초안 57행](/Users/study/tem_grain_impl/tem-audit-app/grain_validation/VALIDATION_REPORT_DRAFT.md:57)은 CPA/SCPA-1/SCPA-2/SCPA-3 순서로 값을 쓰고 “본문 진술 순서 기준”이라고 합니다. 정본 기록은 “256 / 317 / 510 / 635 … CPA / SCPA-1 / SCPA-3 / SCPA-2”라고 명시합니다([방법 확인 55행](/Users/study/tem_grain_impl/tem-audit-app/grain_validation/methods_check/METHODS_CHECK_batch1.md:55)). 조건별 매핑은 맞으므로 설명을 ‘조건 순서로 재배열’로 고치면 됩니다.

9. **[MINOR] 초기 풀과 누적 확인 건수의 집계 단위·처분을 더 명확히 해야 합니다.**  
   표의 초기 후보 4건과 말미의 나머지 6건은 초기 풀 10건에 맞습니다. 다만 “초기 조사 11건”이라는 방법 확인 집계와의 연결, 별도 Molecules 후보의 집계 소속은 설명되지 않습니다. **수치 불일치로 단정할 수는 없지만 집계 계보는 미검증**입니다.  
   아울러 “나머지 후보 … 처음부터 trend 전용”이라는 [초안 71행](/Users/study/tem_grain_impl/tem-audit-app/grain_validation/VALIDATION_REPORT_DRAFT.md:71)은 초기 기록을 과도하게 평탄화합니다. Cs₂AgBiBr₆ 기록은 “Trend value: None … absolute-value anchor only”이며([후보 기록 228행](/Users/study/tem_grain_impl/tem-audit-app/grain_validation/LITERATURE_CANDIDATES.md:228)), JMCC 2021의 “50 grains … measured”만으로 수동 **직경** 추정량까지 확정할 수는 없습니다([165행](/Users/study/tem_grain_impl/tem-audit-app/grain_validation/LITERATURE_CANDIDATES.md:165)).

10. **[OK] 현재 풀에서 수치 검증을 시작하지 못했다는 결론은 기록이 지지합니다.**  
    배치 1은 “ECD 0, intercept 0”, “Batch 1 does NOT start”라고 기록하고([재실행 결과](/Users/study/tem_grain_impl/tem-audit-app/grain_validation/RERUN_SCREENING_batch1.md:126)), 배치 2 역시 동일한 primary 부족과 예비 등록 미작성을 기록합니다([배치 2 집계](/Users/study/tem_grain_impl/tem-audit-app/grain_validation/METHODS_CHECK_batch2.md:120)). 이는 획득 단계의 부족을 지지하며, 모듈의 정확도나 문헌값 재현 실패를 입증하지는 않습니다.

일치 확인 건수: 배치 1 핵심 집계 주장 **8건**, 실제 보고값을 기재한 논문 **12개 묶음**, 표의 primary 편입 여부 **15건**, 운영 날짜·커밋 해시 **5개 고유값**입니다. SCPA의 순서 설명 오류는 별도입니다.

**전체 판정: NOT-READY — 소실된 본문 복구, 동결 정본 대조, 확인 범위·종료 조건 및 집계 추적성 수정이 필요합니다.**

**현재 기록으로 가능한 가장 강한 정당한 주장:** 완료된 동결 검색·방법 확인 기록에서는 ECD와 intercept 수치 primary가 모두 0건이어서 현재 풀로 정량 검증을 시작할 수 없으며, 전략 B 회신은 아직 열려 있고 모듈의 문헌값 재현 성능은 평가되지 않았다.
