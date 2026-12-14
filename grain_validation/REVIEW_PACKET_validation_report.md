# 리뷰 패킷 — 문헌 검증 최종 보고서 초안

당신은 독립 리뷰어다. 대화 맥락은 공유되지 않았다. 아래 파일들만 근거로 리뷰하라.

## 리뷰 대상
- `grain_validation/VALIDATION_REPORT_DRAFT.md` (문헌 검증 최종 보고서 초안, 2026-11-03 작성)

## 대조할 근거 기록 (초안 머리말이 인용한 정본)
- `grain_validation/LITERATURE_CANDIDATES.md`
- `grain_validation/methods_check/METHODS_CHECK_batch1.md`
- `grain_validation/EXPANSION_CANDIDATE_REGISTER.md`
- `grain_validation/RERUN_SCREENING_batch1.md`
- `grain_validation/BATCH2_DESIGN.md`
- `grain_validation/BATCH2_CANDIDATE_REGISTER.md`
- `grain_validation/METHODS_CHECK_batch2.md`
- `grain-batch2/BATCH2_PROTOCOL.md`
- `grain-batch2/strategyB_drafts.md`
- `grain-batch2/strategyB_status.md`
- 동결 명세: `FEATURE_SPEC_i18n_grain_v132.md` §4 (판정 절차·호환표·마감 술어의 정본)

## 리뷰 지시
1. 결함이 있다고 가정하고 찾는다. 발견은 [CRITICAL]/[MAJOR]/[MINOR]/[OK]로 등급을 매기고, 각각에 근거 파일명과 인용(문장 또는 수치)을 붙인다. 근거로 확인 못 한 주장은 "미검증"이라고 쓴다. 근거 없는 pass 금지.
2. 초안의 모든 수치·건수·날짜·커밋 해시·논문별 보고값과 처분을 근거 기록과 전수 대조한다. 특히: 방법 확인 건수(21건 = 11+10), 확장 탐색 결과 건수(55건), 예산(40건 중 10건), 배치 2의 질의·등록 건수, 논문별 보고값(nm)과 처분(trend/secondary, 제외, 비호환)의 기록 일치 여부.
3. 내부 정합성을 본다: 머리말이 예고한 구성(5절 전략 B 자리표시자, 최종본 승격 조건)과 실제 본문이 일치하는지, 절 번호 참조(3.3→5절 등)가 실재하는지, 표의 행 수와 본문 서술(초기 풀 10건 등)이 맞는지.
4. 동결 절차 서술의 정확성: 2.1-2.3절이 동결 명세 §4의 판정 파이프라인·호환표·마감 술어·증거 등급을 왜곡 없이 요약했는지.
5. 과보수·과장 양방향을 본다: 기록이 지지하는 것보다 약하게 쓴 곳(결론 유보)과, 기록에 없는데 단정한 곳을 둘 다 찾는다.
6. 말미에 반드시 쓴다: (a) 전체 판정 한 줄 (READY / NOT-READY와 이유), (b) "현재 기록으로 가능한 가장 강한 정당한 주장" 한 문장.

## 출력
- 발견 목록 (등급순), 각 발견에 근거 인용.
- 대조를 마친 수치 중 일치 확인된 것은 건수만 요약한다 (전수 나열 금지).
