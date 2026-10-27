# BUILD_REPORT — TEM Object Audit 데스크톱 앱

작성 2026-10-22. 스펙 `SPEC.md` 기준으로 구현·검증한 결과. 실패·우회 사항도 그대로 기록한다.

## 구현 완료

| 구성 요소 | 파일 | 내용 |
|---|---|---|
| 진입점 | `run_app.py` | QApplication + MainWindow 실행 |
| 메인 창 | `audit_app/main_window.py` (288줄) | 좌측 탭 목록(데이터셋/설정 · 실행 · 결과 · 감사) + QStackedWidget, 탭 간 배선(설정→실행 경로 전달, 실행 성공 시 결과·감사 자동 로드, 감사→재실행 요청 연결). RunPanel 포함: config/데이터셋/출력 경로, bootstrap(기본 20000)·seed(기본 20260723) 스핀, `--actions` 재실행 체크+경로 자동 채움, 실행/취소, 로그 뷰 |
| 설정 편집 | `audit_app/config_editor.py` (460줄) | 데이터셋 폴더 선택, config 불러오기/템플릿 신규/다른 이름으로 저장. identity 전용 편집: dataset_name, instrument, data_height_px, scale_bar_nm, bmp_shape(nullable), primary_magnification, expected_field_count(nullable), cross_magnification_pair, conditions 테이블(prefix/code/label/color + 색상 다이얼로그), field_exclusions, representative_fields. frozen 방법은 읽기 전용 패널로 표시. prefix/code 유일성 검증 |
| 실행 래퍼 | `audit_app/runner.py` (123줄) | QProcess(MergedChannels)로 `vendor/tem_object_audit.py --config --dataset-root --out [--actions] [--bootstrap] [--seed]` 실행, 로그 스트리밍, 취소(terminate→3초 후 kill). `build_command` 정적 메서드로 헤드리스 테스트 공유 |
| 결과 뷰 | `audit_app/results_view.py` (201줄) | QC 오버레이 갤러리, Figures 갤러리, 결과 표 탭(02_RESULTS/tables CSV 전체, raw 문자열, 5000행 캡) |
| 감사 뷰 | `audit_app/audit_view.py` (898줄) | risk ranking CSV 우선 로드(없으면 accepted 테이블 폴백), accepted & analysis_included 필터, risk 내림차순 정렬, 조건 필터, 표시 개수. 카드: 원본 BMP crop(centroid ±52 px, 노란 십자 + 빨간 ECD 원, ×3 NEAREST) — manifest의 bmp_path 사용, 실패 시 QC 오버레이 crop 폴백(분석기와 같은 스케일 규칙), OS 캐시 디렉터리에 crop 캐시. 기존 ledger의 force_reject를 centroid 최근접 ≤12 px로 카드에 복원(source=previous) |
| 감사 모드 3종 | 감사 뷰 + `audit_app/ai_audit.py` (436줄) | ① 수동: 유지/force_reject 토글 + 사유 입력. ② AI(API): OpenAI/Anthropic 클라이언트(urllib, 이미지 첨부), provider/model/API 키(비밀번호 에코, 로컬 `app_settings.json`에만 저장 명시). ③ AI(CLI): `shutil.which`로 claude/codex 탐지, 없으면 라디오 비활성+사유 표시. 공통: 판정은 제안으로 표시(카드별 적용/무시), "제안 자동 적용" 체크 시 즉시 반영, QThread 워커로 순차 처리+진행률+중단 |
| AI 프롬프트 | `ai_audit.build_prompt` | RUNBOOK Stage-4 판별 규칙을 실질 그대로 인코딩: merged doublet = 밝은 코어 2개 또는 neck-valley, AR ≳1.6, ECD ≳ 조건 중앙값 1.4배 → force_reject; 균일한 밝기의 cuboidal 단결정은 유지; circularity 단독으로는 reject 금지. JSON-only verdict 요구 |
| ledger I/O | `audit_app/actions_io.py` (78줄) | 분석기 정확 스키마 `action,image_key,y,x,reason,review_actor` (순서 고정). force_reject 행만 기록, review_actor = gui-manual / gui-ai-api / gui-ai-cli / gui-previous-ledger |

벤더 무결성: `vendor/tem_object_audit.py`는 수정하지 않았다(sha256 앞 16자 `0e618f268107da49`). 분석기는 subprocess로만 호출한다.

## 검증 결과 (실측)

### 1. 단위 테스트 — `tests/test_units.py` — 24/24 PASS
- ledger 왕복: GUI가 쓴 CSV를 분석기와 같은 방식(`pd.read_csv().dropna(how="all")`)으로 재독 — 헤더 순서·값 일치, 빈 ledger 스키마 일치, apply_actions 규칙(최근접 centroid ≤12 px) 재현 확인.
- verdict 파싱: 순수 JSON / 코드펜스 JSON / 산문 속 JSON / 대소문자·별칭(reject, FORCE REJECT) 정규화 / 쓰레기 입력 → VerdictError. MockAIClient 흐름(응답 소진 시 마지막 응답 재사용).
- 프롬프트에 판별 규칙 핵심 문구 9건 포함 확인. CLI 탐지 dict 형태. runner 명령행 구성 정확성.

### 2. 오프스크린 스모크 — `tests/smoke_offscreen.py` — PASS
- MainWindow 구성, 4개 탭 스크린샷 저장(`tests/screenshots/tab_0..3_*.png`, 1340x860, non-null). 기본 출력 폴더 자동 채움, 빈 폴더에 대한 결과/감사 뷰의 graceful 처리, 템플릿 config 로드 확인.
- **환경 우회 명시**: 이 VM에는 배포판 libEGL.so.1이 없고 apt 미러가 장시간 응답하지 않아(2회 시도, 8분+ 무응답으로 중단), QtWidgets 임포트 자체가 실패했다. 대안으로 찾은 Chromium 번들 libEGL은 `eglQueryString` 등 심볼이 없어 사용 불가. 최종적으로 **링크 심볼 스텁 libEGL.so.1**(/tmp/qtlibs, egl* 18개가 0/EGL_SUCCESS 반환)을 LD_LIBRARY_PATH로 걸고 실행했다. 이 앱은 GL surface를 전혀 만들지 않는 raster 위젯 앱이라 스텁 함수는 호출되지 않으며, 스모크 목적(위젯 구성·렌더링·신호 흐름)에는 영향이 없다. **일반 데스크톱 배포판(libegl1 설치 환경)에서는 이 우회가 필요 없다.** README_APP.md에도 시스템 GL 라이브러리 요구를 명시했다.

### 3. 로드된 상태의 GUI 스모크 — `tests/smoke_audit_loaded.py` — 13/13 PASS
실제 분석 결과(fixture_out 복사본)를 GUI에 로드해 전 흐름을 검증:
- 결과 탭 QC 갤러리 4개 로드, 감사 탭 accepted 65개 로드 → 표시 60장 카드 렌더링, crop 60/60 생성(`tests/screenshots/tab_2_results_loaded.png`, `tab_3_audit_loaded.png` — crop에 십자+ECD 원, 지표 줄, 유지/force_reject 버튼 시각 확인).
- MockAIClient 주입 + 자동 적용: 표시 카드 60장 전부 판정, force_reject 정확히 1건, progress "검토 60 / 전체 65 · force_reject 1건".
- 저장된 ledger: 헤더 정확, 행 1건 — `force_reject,1-2,173.0,75.0,two bright cores with neck,gui-ai-api`.
- 참고: 이 테스트 초판은 앱 코드가 아니라 테스트 쪽 버그 2건(속성명 오기, modal QMessageBox가 헤드리스에서 블로킹)으로 실패했고, 테스트를 고쳐 통과했다. 앱 코드는 변경 없음.

### 4. 엔드투엔드 — `tests/make_fixture.py` + `tests/run_e2e.py` — PASS
합성 픽스처: 512x568 BMP 4장(데이터 512행 + 스케일바 밴드, x0=380·폭 100 px·높이 8 px 백색 런 = 20 nm), 밝은 정사각형/원(ECD 약 5-11 nm) + 겹친 원 doublet 1개, JEOL 사이드카(`$CM_MAG 1200000`, `$CM_ACCEL_VOLT 200`), 조건 2개 x 필드 2개 config.
- 분석기(GUI의 build_command 경유, bootstrap 200) 종료 코드 0 — 필드별 accepted 16/16, 16/16, 18/18, 16/16 = **66개**, 조건 평균 ECD SQA 7.258 nm / SQB 7.268 nm, QC 오버레이 4장, risk ranking, 정확 헤더의 빈 ledger 자동 생성 확인.
- 감사 루프 폐쇄: risk ranking 1위 객체를 actions_io로 force_reject 기록 → `--actions` 재실행 종료 코드 0 → accepted **66 → 65** (정확히 1 감소), 대상 객체 accepted 테이블에서 소멸 확인.
- 부수 관찰: scipy가 합성 데이터(거의 동일한 값)에 대해 RuntimeWarning(precision loss)을 냈으나 분석 결과에는 영향 없음. 실제 데이터에서는 발생하지 않을 것으로 본다.

## 한계와 TODO

- AI 실연동(실제 OpenAI/Anthropic API, 실제 claude/codex CLI)은 이 환경에 키·CLI가 없어 **미검증**이다. 클라이언트 코드 경로는 Mock으로 대체 검증했고, 네트워크·키·CLI 부재 시 오류 메시지로 graceful 실패하도록 구현했다. 실사용 전 각 provider로 1장 테스트 필요.
- CLI 모드: claude는 `claude -p <prompt> --allowedTools Read`(프롬프트에 crop 절대경로 포함), codex는 `codex exec --image <crop>` 규약으로 구현 — CLI 버전별 플래그 차이는 실물 CLI로 확인 필요(TODO).
- 오프스크린 스모크의 libEGL 스텁은 이 VM 한정 우회다(위 참조). 배포 대상 기기에서는 배포판 Qt 의존성으로 해결된다.
- 감사 카드 crop은 BMP 우선이 원칙이나, manifest의 bmp_path가 실행 기기에서 닿지 않으면 QC 오버레이로 폴백한다(해상도 낮음). 데이터셋을 옮긴 뒤 감사할 때는 원본 BMP 경로 접근성이 필요하다.
- 패키징(PyInstaller 등 단일 실행파일)은 범위 외 — 현재는 venv + `run_app.py` 실행 방식. 배포 단계에서 필요하면 추가.
- 조건별 중앙값(median ECD)은 AI 프롬프트의 "1.4x 중앙값" 규칙용으로 로드된 객체들로부터 계산한다 — 표시 범위를 줄이면 중앙값 표본도 줄어든다. 전체 accepted 기준이 필요하면 TODO로 분리 가능.

---

## Cross-platform pass (2026-10-23) — Windows + macOS 공개 릴리스 준비

사용자 결정: Windows에서도 동작해야 인용이 확산되고, 앱은 Paper 2에 붙여 공개한다. 이 패스는 GUI 코드(`audit_app/*.py`, `run_app.py`)의 이식성 수정 + 벤더 분석기 read-only 감사 + 릴리스 스캐폴딩이다. **실제 Windows 기계에서 테스트한 것이 아니다** — 코드 수준 이식성 + CI 정의가 산출물이며, Windows 실기 검증은 릴리스 CI(windows-latest)와 사용자 맥/PC에서 해야 한다. 벤더 분석기는 무수정 (sha256 `0e618f268107da49…` 재확인).

### 변경 파일과 이유

| 파일 | 변경 | 이유 |
|---|---|---|
| `audit_app/__init__.py` | `SETTINGS_PATH`(앱 옆 파일) 제거 → `settings_read_path()`/`settings_write_path()` 헬퍼 (QStandardPaths AppLocalDataLocation 우선, 구 `app_settings.json`은 읽기 폴백으로 유지 — 첫 저장 시 자동 마이그레이션). `__version__` 0.1.0 → 1.0.0 | Program Files 같은 읽기 전용 위치에 설치된 Windows 빌드에서도 설정 저장 가능. 기존 사용자의 API 키 유실 방지 |
| `audit_app/ai_audit.py` | 설정 로드/저장을 새 헬퍼로, 읽기는 `utf-8-sig` (BOM 관용). `wrap_windows_shim()` 추가 — Windows에서 `shutil.which`가返す `.cmd`/`.bat` shim (npm 설치 claude/codex)은 subprocess가 직접 실행 못 하므로 `cmd /c`로 감쌈 (POSIX는 무변경). CLI subprocess에 `encoding="utf-8", errors="replace"` 명시 + win32에서 `CREATE_NO_WINDOW` | 한국어 Windows 기본 콘솔 코드페이지 cp949로 CLI 출력을 디코딩하면 깨지거나 예외 발생. 창 없는(windowed) 부모에서 콘솔 창이 번쩍이는 것도 방지 |
| `audit_app/runner.py` | `build_command`: PyInstaller 동결 빌드에서는 `sys.executable`이 GUI 바이너리 자체이므로 `[exe, --run-analyzer, 분석기, ...]` 형태로 자기 재호출. 일반 실행은 종전대로 `sys.executable` + list-form 인자 (셸 문자열 없음) | 동결 빌드에서 분석기 실행이 성립하려면 필수. 공백·한글 경로도 list-form이라 안전 |
| `run_app.py` | `--run-analyzer` 디스패치 추가 (Qt 임포트 전에 runpy로 분석기 실행, SystemExit 코드 전파). `setApplicationVersion` 설정 | 위 runner 변경의 짝. 소스 실행 경로는 무변경 |
| `audit_app/audit_view.py` | crop 캐시: QStandardPaths CacheLocation이 빈 문자열이면 `tempfile.gettempdir()` 폴백. `run_parameters.json` 읽기 `utf-8-sig`. `pd.read_csv` 2곳에 `encoding="utf-8"` 명시. API 키 안내 문구를 새 설정 위치에 맞게 수정 | 캐시 위치 엣지케이스 + 인코딩 결정성 |
| `audit_app/config_editor.py` | config 읽기 2곳 `utf-8` → `utf-8-sig`. 데이터셋 placeholder의 POSIX 예시 경로 제거 | 한국어 Windows 메모장으로 config를 고치면 UTF-8 BOM이 붙어 plain utf-8 `json.loads`가 죽는 실제 버그 클래스 |
| `audit_app/results_view.py` | CSV 읽기 `utf-8-sig`. placeholder의 `/data/...` 예시 제거 | BOM 있는 CSV 관용 |
| `audit_app/main_window.py` | 로그 폰트 `QFont("Menlo")` → `QFontDatabase.systemFont(FixedFont)` | Menlo는 macOS 전용. Windows에서는 Consolas, macOS에서는 SF Mono/Menlo, Linux에서는 DejaVu급 고정폭으로 자동 해결 |
| `audit_app/actions_io.py` | `pd.read_csv(encoding="utf-8-sig")`, `to_csv(encoding="utf-8")` 명시 | pandas 기본값은 계약이 아님. 한국어 reason이 cp949 로캘 Windows와 macOS/Linux에서 동일하게 왕복해야 함 |
| `tests/test_units.py` | 섹션 6 추가 (설정 경로 해석, `.cmd` shim wrap의 win32/POSIX 분기, 설정 저장-로드 왕복) — 총 29개 검사 | 이식성 수정 회귀 방지 |
| `tests/run_e2e.py` | 시작 시 `fixture_out` 삭제 (hermetic rerun) | 아래 "재검증 중 발견" 참조 — 테스트 하네스 버그 수정, 앱 코드 아님 |
| `README_APP.md` | API 키 저장 위치 설명을 새 경로로 갱신 | 문서 정합성 |

### 벤더 분석기 감사 (read-only) — 전문은 `RELEASE_ANALYZER_NOTES.md`

발견 10건 (릴리스 repo 사본에만 적용할 최소 패치 제안 포함, VM 벤더는 동결 유지):

- **MEDIUM 3건**: ① config `read_text(encoding="utf-8")` (L60) — 메모장 BOM 저장 시 시작 즉시 JSONDecodeError → `utf-8-sig` 제안. ② ledger `pd.read_csv` 무인코딩 (L956) — Excel이 cp949로 저장한 ledger + 한글 reason이면 UnicodeDecodeError로 실행 중단 → `utf-8-sig` + cp949 폴백 제안. ③ `to_csv` 무인코딩 전 지점 — 파일 자체는 UTF-8이나 BOM이 없어 한국어 Excel에서 한글 라벨이 깨져 보임 (소비자 측 실패) → `utf-8-sig` 제안.
- **LOW 5건**: sidecar `read_text` 무인코딩 (L142, JEOL 사이드카는 ASCII라 실害 없음), matplotlib 폰트 목록에 CJK 폴백 없음 (L93-106, 현재 그림 텍스트는 전부 ASCII라 미래 리스크), Windows MAX_PATH (긴 출력 경로 — 코드 패치가 아닌 문서 대응), `STEM`/`*.bmp` 대소문자 처리의 OS 간 불일치 (L179-181), PIL `ImageFont.load_default()` (L490/L855, 캡션 렌더링의 빌드별 미세 차이).
- **Windows 무관 1건**: inventory 정렬 키가 정규식 필터보다 먼저 돌아 stray BMP 1개로 전체가 죽음 (L181) — 릴리스 하드닝 제안으로만 기록.
- **확인 OK**: `np.savez_compressed` 이식성, `np.load` 부재, multiprocessing 부재, pathlib 일관 사용, `plt.show()` 부재, 진행 print의 ASCII 전용 (cp949 파이프 안전).

### 릴리스 스캐폴딩 — `release/`

- `LICENSE` (MIT, Copyright (c) 2026 Hwapyeong Kim)
- `CITATION.cff` (cff 1.2.0, TEM Object Audit, v1.0.0, MIT, repo URL은 `<GITHUB_ID>` placeholder)
- `.github/workflows/ci.yml` — matrix windows/macos/ubuntu-latest × Python 3.12, `pip install -r requirements-gui.txt` → `tests/test_units.py` → 오프스크린 스모크. Ubuntu에서만 Qt 런타임 라이브러리(libegl1 등) 설치 단계 포함. YAML 파싱 검증 완료. 릴리스 repo 루트 레이아웃 기준임 (파일 내 주석 명시)
- `packaging/tem-audit.spec` — PyInstaller one-folder `TEMObjectAudit`, `../run_app.py` 진입, `vendor/`를 데이터로 번들. OS별 네이티브 빌드 필수 (크로스컴파일 불가)를 스펙 주석에 명시. Python 문법 컴파일 검증 완료
- `README_REPO.md` — repo README 골격 (개요, 스크린샷 placeholder, Windows exe/소스 + macOS 설치·실행, 감사 3모드, frozen 방법 무결성 노트, Paper 2 인용 placeholder, 라이선스)

### 재검증 결과 (전부 실측)

- 환경 메모: `/tmp/qtlibs`의 libEGL 스텁이 사라져 있어 재생성함 (egl 스텁 C 소스 + gcc 빌드; 스텁이 없으면 이 VM에서 QtWidgets 임포트 자체가 불가 — 종전과 같은 우회).
- **단위 테스트 29/29 PASS** (기존 24 + 신규 5).
- **오프스크린 스모크 PASS** (탭 4개 스크린샷, 템플릿 로드 등 종전 항목 전부).
- **로드 상태 GUI 스모크 13/13 PASS** (카드 60장, crop 60/60, Mock AI 전수 판정, ledger 행 동일).
- **`--run-analyzer` 디스패치 실측**: `run_app.py --run-analyzer vendor/tem_object_audit.py --help`가 분석기 argparse 도움말을 출력하고 exit 0.
- **E2E 최종 PASS**: 66 → (force_reject 1건) → 65, 종전 기록과 동일.
  - 재검증 중 발견 (정직 기록): 수정 후 첫 E2E 재실행이 `65 -> 65`로 FAIL했다. 원인은 앱 회귀가 아니라 **테스트 비멱등성** — 분석기가 `--actions` 미지정 시 기존 `<out>/01_OBJECT_AUDIT/review_actions.csv`를 자동 로드하는데, 이전 실행이 남긴 ledger가 남아 있어 "1차 실행" 베이스라인이 66이 아닌 65로 오염됐고, 재실행에서는 구 대상이 풀리고 새 대상이 잡혀 순변화 0이 됐다. `run_e2e.py`가 시작 시 출력 폴더를 비우도록 고친 뒤 재실행해 PASS. 이 자동 로드 동작은 분석기의 설계된 동작이며 Windows 리스크는 아니다.
- 벤더 무결성: 작업 전후 sha256 동일 (`0e618f268107da49…`). 커밋/push 없음.

### 남은 한계

- **Windows 실기 미검증** (이 환경에 Windows 없음). `.cmd` shim wrap, QStandardPaths 경로, cp949 관련 수정은 전부 코드 수준이며, 실증은 릴리스 CI의 windows-latest 잡과 실기 1회 실행이 필요하다.
- PyInstaller 빌드 자체는 아직 실행해 보지 않았다 (스펙 + `--run-analyzer` 디스패치까지가 이번 범위). 첫 빌드에서 matplotlib/PySide6 훅 수집 결과를 확인할 것.
- AI 실연동 미검증은 종전과 동일 (Mock 대체).

## Windows real-machine verification (2026-10-23, LG Gram)
- Host: desktop-d6u0uq8 (Windows 10 19045), Python 3.13.6, fresh venv, pip install -r requirements-gui.txt rc=0 (PySide6 6.12.0 + full stack).
- First run found 2 test-harness portability bugs (app itself unaffected):
  1. tests printed an em-dash separator that cp949 stdout cannot encode on Korean Windows -> UnicodeEncodeError masked results. Fixed: stdout reconfigure(utf-8, replace) in tests/test_units.py and tests/run_e2e.py.
  2. test_units "build_command shape" asserted a forward-slash path suffix; Windows builds use backslashes. Fixed: separator-normalized endswith.
- Hardening: audit_app/runner.py now pins the analyzer child's stdio via QProcessEnvironment PYTHONIOENCODING=utf-8 + PYTHONUTF8=1 (GUI decodes utf-8).
- After fixes, on the Gram: UNIT rc=0, SMOKE (offscreen) rc=0, E2E rc=0 (fixture 66 accepted -> force_reject 1 -> 65, E2E PASSED). VM suite re-run: ALL UNIT TESTS PASSED (no regression).
- Access note: OpenSSH Server installed on the Gram (sshd Running/Automatic, key auth via administrators_authorized_keys); VM wrapper ~/workspace/bin/gram. The Gram's SSH-session PATH lacked System32 (pgixs-era custom PATH); appended System32 dirs to the User PATH.

## 코드 리뷰 라운드 1 반영 (2026-10-24, 스펙 v47→v48)
독립 서브에이전트 코드 리뷰 (v44 코드 기준, MAJOR 8·MINOR 10) 전수 처리. 핵심: 섭동 배율을 스펙의 역수 끝점 (nm/(1∓u)) 으로 교정하고 단일 정의화; 판정 단계 C (이탈) 를 judge·batch·finalize에 실제 배선 (finalize가 이탈을 재유도해 검증); §4.4 효과 분해를 finalize 판정 기록에 구현 (공통 매칭 집합·등록 집계); 추세 판정을 sign 비교로 교정 (측정 동률 = 역전); 동결 집합을 AST import 클로저로 도구 산출; reported_sd verbatim 도출 검증·사전 제외 (ECD 90-2000 nm, 바 30 px)·ROI 내용 검증을 등록 단계에 강제; TSA 인증서 지문 고정 대조; 환경 잠금 (이름·버전) 집합 동등; 진단 관측량의 등록 모집단 적용; fixture 양자화 rhu·유효성 판정 reference화·baseline 명시 생성; 판정표 테스트 20개 신설 (tests/test_grain_judge.py, 전부 통과). 단위 테스트 전부 통과. 요약 스키마 키는 스펙 v48에 lbar_nm (ASCII) 으로 고정 명시.

## 코드 리뷰 라운드 2 반영 + 스펙 v50 (2026-10-24)
독립 리뷰 라운드 2: READY-for-G1 (조건부) — 라운드 1 MAJOR 전부 해소 확인, 신규 MINOR 10건 + M8 테스트 4행 부족. 전부 처리: 단계 E 2패스 대칭 귀속, v−p/2 거부 역할 확장, sub90 형식 계약 (등록+judge 가드), finalize 실행 오류의 DEVELOPMENT 기록 전환, 환경 잠금 플랫폼별 manifest 선택, batch --config 동결 대조, 배치 PASS 추세 증거의 primary-primary 요건, 판정표 테스트 27개로 확장, 단위 테스트에 insufficient_grains·종료 코드·finalize 거부 행 추가. 신규 테스트가 적발한 load_registration missing_input traceback도 교정. Kiro r49 (2 HIGH + 1 MEDIUM) 반영: 바 캘리브레이션 u = 4√2/bar_px (좌표당 ±2 px 상한), §0 버전 관리 근거 기록, 미지 오류 코드 fail-closed. 스펙 v50 발행.

## v51 spec deltas implemented (2026-10-24, Kiro r50 follow-up)
Spec v51 (from Kiro r50: 4 HIGH) code changes in audit_app/grain_cli.py:
- Remote policy (spec 4.2): manifest declares remote_host; diagnose/batch/finalize refuse when it is missing or equals the executing hostname (remote_host_problem). runtime_record() now includes hostname.
- Pixel geometry (spec 2.2): registration CSV gains a required pixel_aspect column; measured rows must carry square_attested. Optional second_calibration_file column triggers the orthogonal-bar interval-overlap anisotropy check at registration.
- Excluded-row uniqueness (spec 2.9): image/panel uniqueness now applies to measured rows only; an excluded condition must have exactly one ledger row.
- Expansion freeze (spec 4.1): manifest expansion_protocol {file, sha256} is hash-checked at load and, in diagnose/finalize, verified byte-identical against the preliminary commit tree.
Regression tests added to tests/test_grain_units.py (5 v51 checks) — full unit suite and judge decision-table suite pass on the VM after these changes. NOTE: the Mac-mini formal G1 (2026-10-24 06:32) predates rounds 1-3 + v51 code changes; formal G1 must be re-run on the final frozen core before any literature batch (spec §3 step 1).

## Code review round 3 (2026-10-24) — READY-for-formal-G1-freeze
Independent verification round: all 11 round-2 fix claims CONFIRMED-FIXED (incl. the v51 deltas, which landed mid-review and were verified against a snapshot). Three new MINORs found and fixed the same day: registration_index_digest missing-inventory FileNotFoundError (now binds None), sub90 whitespace fail-open (stripped at load and in the judge), dead trend_pairs_run state removed. Regression tests: unit suite 35 checks, judge suite 28 checks, all passing on the VM. Formal G1 still to be re-run on this final code with deliberate --write-baseline creation.

## Spec v52 + code (2026-10-24, Kiro r51 follow-up)
Kiro r51 returned 2 CRITICAL + 2 HIGH on v51. Dispositions: (1) batch-1 expansion grandfather exemption REMOVED — the expansion search must be re-executed after the protocol-freeze commit and before the preliminary registration commit, or batch 1 is DEVELOPMENT by status (sequence corrected in spec v55/v56; the v52-era wording in this section originally recorded the superseded timeline); (2) timestamp tokens redesigned as attestations binding the commit hash ({registration_commit, index_sha256} / {results_commit, results_manifest_sha256}), token+attestation files live outside the package, batch/finalize verify attestation fields before the token (the remote-CI attestation demand was rejected with a recorded §7 rationale); (3) remote_url form rules (network URL only, no local path/file/loopback, declared remote_host must equal the URL host); (4) §4.3 stage order restated C → A → A2 → B → D → E (code already evaluated C first). Code: remote_host_problem URL validation, attestation_problem helper, batch/finalize attestation args. Unit suite now 40 checks, judge suite 28 — all passing on the VM. Code review round 3 (independent) had already returned READY-for-formal-G1-freeze on the pre-v52 code with 3 MINORs, all fixed same-day (digest inventory guard, sub90 strip, dead state removal) with regression tests.

## Code review round 4 (2026-10-24) — one defect, fixed same day
Independent verification of the v52 deltas: remote-URL rules, round-3 MINORs and the attestation field-binding/ordering all CONFIRMED-FIXED; both suites pass. Sole defect: a malformed attestation JSON escaped as a raw JSONDecodeError traceback (the "unreadable" branch never fired for parse errors). Fixed by converting JSON parse errors to GrainError("bad_json") inside _load_json (also closes the same latent path for manifest loads), plus an explicit batch refusal when registration_index.json is absent. Two round-4 regression tests added; suites green (41 unit + 28 judge checks).

## macOS real-machine verification (2026-10-23, record completed 2026-10-24)
Mac mini (macOS, arm64), working copy at ~/tem_audit_verify/tem-audit-app with a Python 3.14 venv: dependency install OK, unit tests ALL PASSED, offscreen GUI smoke OK, E2E audit run PASSED (66 objects -> 1 force_reject -> 65). This is the macOS execution record backing the three-platform completion claim in FEATURE_SPEC section 0 (the Windows Gram and VM records are in the sections above).

### 실행 전제 — OpenSSL (2026-10-27, r103 MINOR 반영)
- RFC 3161 타임스탬프 검증은 외부 `openssl` 실행 파일(ts/cms 서브커맨드)에 의존한다. 세 대의 검증 PC(Mac mini·MacBook Pro·LG그램) 모두에 OpenSSL 3.x가 PATH에 있어야 하며, 없으면 토큰 무효가 아니라 도구 부재(tool_unavailable)로 구분해 보고한다. macOS는 Homebrew openssl@3, Windows는 별도 설치가 전제다.
