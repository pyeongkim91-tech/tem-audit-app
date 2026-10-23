# Paper 2 부속 공개 패키지 — TEM Object Audit (2026-10-23 초안)

결정 (2026-10-23 사용자): tem_object_audit 분석기 + GUI를 Paper 2에 달아서 함께 공개한다.
크로스플랫폼 (Windows + macOS) 지원이 인용 확산의 핵심이라는 사용자 판단 반영.

## 1. 원고 삽입 문안 (영어, 그대로 사용 가능)

### Methods — Particle size analysis (TEM)
> Particle size distributions were measured from STEM dark-field images (JEM-2100F, 200 kV)
> with a fixed analysis pipeline (TEM Object Audit v1.0). After flat-background estimation
> (Gaussian filter, σ = 28 px) and subtraction, particles were segmented by Otsu thresholding
> with dual-threshold hysteresis (0.84/1.05 × Otsu), separated by distance-transform watershed,
> and accepted only when they met pre-set quality gates: equivalent circular diameter
> 3.0-14.0 nm, circularity ≥ 0.58, solidity ≥ 0.84, local contrast ≥ 0.045, local
> signal-to-noise ratio ≥ 1.15, and no contact with the field border. Accepted objects in
> high-risk ranks (aspect ratio, solidity) were then visually audited; merged doublets —
> objects showing two bright cores or a necked contour under a single outline — were rejected
> and every rejection was recorded in an auditable action ledger (image, coordinates, reason).
> Condition-level statistics were computed from the audited object set. The identical pipeline,
> thresholds and audit rules were applied to all conditions without per-condition adjustment.

### Code availability
> The TEM Object Audit software — the analysis engine and its cross-platform graphical
> interface for Windows and macOS — is available under the MIT License at
> https://github.com/<GITHUB_ID>/tem-object-audit. The exact version used in this work is
> archived at Zenodo (https://doi.org/<ZENODO_DOI>).

### SI (선택)
- 전체 게이트 표 + 감사 판별 규칙 전문 (RUNBOOK Stage 4) + 데이터셋별 감사 통계 (검토 수, force_reject 수와 사유 분포).

## 2. 공개 절차 체크리스트 (투고 시점 기준)
- [ ] GitHub 비공개 저장소에서 개발 → Paper 2 투고 시점에 public 전환
- [ ] 태그 v1.0.0 = Paper 2 수치를 만든 버전과 동일 코드 (이후 수정은 v1.0.1+ 로 분리)
- [ ] Zenodo 연동으로 v1.0.0 아카이브 + DOI 발급 → Code availability 문안에 삽입 (proof 단계 추가도 가능)
- [ ] 저장소 구성: README (스크린샷, Windows/macOS 실행법, 인용 문구), LICENSE (MIT), CITATION.cff, requirements, tests, 예제 합성 데이터셋 (fixture)
- [ ] 릴리스 자산: PyInstaller 빌드 (Windows .exe 폴더, macOS .app)를 GitHub Actions로 OS별 빌드해 첨부 — 파이썬 미설치 사용자도 실행 가능하게
- [ ] 원고 데이터 가용성 문구와 정합 확인 (raw TEM 이미지는 교신저자 요청 시 제공 등 저널 양식 따름)

## 3. 주의
- 공개 시점은 투고 전후 중 선택 가능하나, 감사 프로토콜이 방법론 경쟁력이므로 기본값은 투고 시점 공개.
- SNU 직무발명·소프트웨어 저작권 등록 여부는 산학협력단 규정 확인 후 결정 (공개 전 1회 확인 항목).
- 소프트웨어 논문 (JOSS 등) 별도 출판은 졸업 요건 (IF 15) 산입 불가 — 이 패키지의 목적은 Paper 2의 신뢰도·인용 확산임.
