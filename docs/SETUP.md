# Windows 로컬 실행 관리 도구 및 부분 패키징

Windows 10/11 기준. 기존 FastAPI와 Ollama API, 프롬프트는 변경하지 않습니다.
BAT는 Python을 호출하며 PowerShell 스크립트를 사용하지 않습니다.

## 1. 요구 환경

- 일반 CPython 3.10 이상 4.0 미만의 정식 버전 (3.13t 등 Free-threaded 빌드 제외, 의존성 호환성은 별도 확인): https://www.python.org/downloads/
- Ollama: https://ollama.com/download/windows — 미설치 시 동의 후 WinGet 설치를 시도합니다.
- 선택한 Qwen 모델을 저장할 여유 공간 및 최초 설치용 인터넷.
- **Node.js는 소스에서 부분 패키지를 빌드할 때만 필요합니다.** Node.js 22.12+ LTS 권장: https://nodejs.org/ . 미설치/지원되지 않는 버전이면 동의 후 WinGet을 이용합니다.
- WinGet이 없다면 해당 프로그램을 공식 배포처에서 설치하고 CMD를 다시 열어 진행합니다. Python 자체는 직접 설치해야 합니다.

소스 체크아웃 또는 전달받은 부분 패키지의 루트에서 `launcher.bat`을 실행합니다. 관리자 권한 및 PowerShell 실행 정책 변경은 원칙적으로 필요 없습니다. 외부 설치 프로그램이 UAC를 요청할 수 있습니다.

이전 v2 사용자는 기존 `.env`와 호환되는 `.venv`를 삭제할 필요 없습니다. 세 BAT 진입점은 공통 Python 선택기를 통해 설치된 인터프리터를 탐색하고, 확인된 일반 CPython 중 가장 높은 버전을 사용합니다. 기존 일반 CPython 가상환경은 재사용합니다. 이번 변경으로 setup/start는 Vite를 실행하지 않습니다. 수동 개발 모드가 필요하면 기존 frontend/README.md를 참고하세요.

## 2. CLI 메뉴

| 메뉴 | 기능 |
| --- | --- |
| 1 | 설치 상태 확인 (변경 없음) |
| 2 | 최초 설정: backend/.env, 가상환경, requirements.txt, Ollama 및 선택 모델 설치 |
| 3 | 모델 목록 확인 및 선택 모델 다운로드 |
| 4 | 모드, 모델, 백엔드 포트, 로컬 CORS 설정 변경 (저장 전 확인) |
| 5 | FastAPI와 Ollama 실행, Swagger UI 열기 |
| 6 | 부분 패키지 웹 실행 (backend/web/index.html 필요) |
| 7 | backend unittest 또는 실제 AI 생성·조합·재조합 검증 |
| 8 | 소스 체크아웃에서 부분 패키지 빌드 |
| 0 | 종료 |

`setup.bat`은 메뉴 2와 동일하고, `start.bat`은 소스에서는 API 단독, 부분 패키지에서는 웹 실행입니다. 실행 상태에서 Enter 또는 Ctrl+C로 종료하고 메뉴로 돌아갑니다. 기존 Ollama는 재사용하며 관리 도구가 새로 실행한 프로세스만 종료를 시도합니다. 창을 강제 종료하면 정리가 보장되지 않습니다. 중복 실행/포트 충돌 시 기존 프로세스를 강제 종료하지 않습니다.

## 3. 백엔드 단독 실행 (Node.js 불필요)

1. `launcher.bat` → 2. 첫 설치에서 demo 또는 normal을 선택합니다. 기본은 demo입니다.
2. Ollama 미설치 시 공식 WinGet 패키지 설치를 확인합니다. 선택한 모델만 다운로드합니다.
3. 5번으로 실행합니다. 기본 주소 http://127.0.0.1:8000/docs 에서 `POST /api/v1/generate`에 다음 예시를 입력하고 Execute합니다.

```json
{"keyword":"대학생 시간 관리","count":2,"category":"교육"}
```

응답의 아이디어 객체 2개를 복사해 `POST /api/v1/combine`의 `selected_ideas`에 넣고 `count: 1`로 요청합니다. 재조합 시 첫 카드와 새 카드를 사용합니다. 부모 ID가 각각의 원본 ID와 일치해야 합니다. 실제 추론은 시간이 걸릴 수 있습니다.

7번의 실제 AI 테스트는 위 요청을 자동으로 수행하며, 기존 포트에 서버가 실행 중이면 중복 실행하지 않습니다. 현재 모드와 모델, 생성·조합·재조합 각 단계의 성공/실패 및 소요 시간, HTTP 오류 상태와 응답 본문, 이번 실행의 실제 로그 경로를 표시합니다. 단계별 시간은 HTTP 요청부터 결과 검증까지의 시간이며 모델 순수 추론 시간과 다릅니다. 기존 Ollama 서버를 재사용하면 해당 서버의 로그는 CLI에서 관리하지 않습니다. unittest는 AI 없이 실행 가능합니다. 관리 도구 자체 테스트는 루트에서 `python -m unittest discover -s scripts -p test_automation.py -v` 로 실행합니다.

## 4. 부분 패키지 생성 및 사용

**빌드 기기 (전체 소스 체크아웃)**

1. 4번 메뉴에서 normal/demo와 모델을 확인합니다. 웹 모드는 빌드 시 고정됩니다. 패키지에는 선택 모드의 기본 모델 설정이 들어가며 개인 모델 설정을 복사하지 않습니다.
2. 8번 메뉴 실행. Node.js를 확인(필요 시 동의 후 설치)하고 `npm ci` 및 `npm run build`를 실행합니다.
3. `dist/brainstorming-partial-<mode>-<id>/` 아래 새 패키지를 생성합니다. 기존 배포 폴더는 덮어쓰지 않습니다.
4. 해당 폴더 전체를 다른 기기에 복사하거나 직접 ZIP으로 압축해 전달합니다.

**사용 기기 (부분 패키지 폴더)**

1. Python이 설치되어 있어야 합니다. Node.js는 설치하지 않아도 됩니다.
2. `setup.bat` 실행: Python 라이브러리, Ollama, 해당 모드의 모델을 설치합니다.
3. `start.bat` 실행: 브라우저에 웹 화면이 열립니다. 기본 http://127.0.0.1:8000/ . `/docs`도 동일 서버에서 이용할 수 있습니다.
4. 다른 모드로 바꾸려면 원본 소스에서 다시 빌드합니다. 패키지의 백엔드 모드와 웹 모드 불일치 실행은 차단됩니다.

빌드된 React는 상대 API 주소 `/`를 사용하며, FastAPI의 기존 API 라우터 다음에 정적 파일을 제공하는 `web_app.py`를 별도 진입점으로 추가했습니다. Vite 서버는 필요하지 않습니다. 개발용 Vite API 설정은 변경하지 않습니다. 개인 `.env`, 가상환경, node_modules 및 모델 파일은 패키지에 포함하지 않습니다. 설치 없는 독립 EXE는 이번 범위가 아닙니다.

## 5. 설정

`backend/.env`만 CLI 실행에 사용합니다. 기존 파일은 초기 설치 시 보존하고 메뉴 4번의 명시적인 저장에서만 수정합니다. 일반적인 단일 줄 KEY=value 형식을 사용하세요.

| 키 | 기본값 / 제약 |
| --- | --- |
| OLLAMA_MODEL | normal: qwen2.5:7b / demo: qwen3:1.7b |
| OLLAMA_DEMO_MODE | true 또는 false |
| OLLAMA_BASE_URL | 로컬 11434 고정 (localhost/127.0.0.1) |
| APP_PORT | 8000, 1024~65535 중 11434 제외 |
| CORS_ALLOW_ORIGINS | 로컬 주소만 쉼표로 구분, 빈 값은 비활성화 |

모델 변경 시 메뉴 3번에서 새 모델을 설치하세요. CLI는 로컬 구성을 위한 것이며 외부 공개/원격 Ollama 및 임의 CORS 호스트는 수동 실행 구성을 이용해야 합니다. 타임아웃·재시도 설정은 기존 서버 동작을 유지합니다.

## 6. 문제 해결

- Python 인식 실패: 설치 후 CMD를 다시 열고 `py -0p` 또는 `python --version` 확인. Free-threaded(예: 3.13t), 3.9 이하 및 미리보기 빌드는 지원하지 않습니다. `py -3`은 초기 탐색기 실행에만 쓰일 수 있으며 실제 실행 환경은 ABI를 검사해 선택합니다.
- 가상환경 오류: `backend\.venv\Scripts\python.exe -c "import sysconfig; print(sysconfig.get_config_var('Py_GIL_DISABLED'))"`의 출력이 1이면 Free-threaded 빌드입니다. CLI를 종료한 후 `ren backend\.venv .venv_old` (기존 백업 폴더가 없는 경우)로 이름을 변경하고 초기 설정을 다시 실행합니다. CLI는 호환되지 않거나 불완전한 가상환경을 자동 삭제/덮어쓰기하지 않습니다.
- Node.js 인식 실패: **빌드에서만** 발생합니다. 설치 후 CMD를 다시 열고 8번 재시도.
- `npm ci` 실패: `package.json`과 `package-lock.json` 및 네트워크 오류 확인. 스크립트가 락 파일을 재작성하지 않습니다. 프론트 담당자와 버전을 맞추세요.
- Ollama 미인식: 설치 후 CMD를 다시 열고 `ollama --version` 확인. 기존 Ollama가 실행 중이면 그대로 사용합니다.
- 모델 없음: 메뉴 3에서 다운로드. 최초 다운로드에는 인터넷이 필요합니다.
- 포트 사용 중: 메뉴 4에서 백엔드 포트 변경 또는 기존 서버를 직접 종료.
- 서버 시작/추론 실패: 실제 AI 테스트가 출력한 `FastAPI stderr` 및 `stdout` 경로를 확인하세요. `HTTP 503`의 응답 본문(`error_code`, `message`, `detail` 등)과 `[AI Timeout]` 로그로 원인을 구분합니다. CLI의 HTTP 대기 오류는 `CLI HTTP timeout` 또는 `CLI HTTP transport error`로 표시됩니다. 기존 타임아웃 및 재시도 정책은 변경하지 않습니다. `READY`는 서버 준비 확인이지 AI 추론 성공 보장은 아닙니다. 7번 또는 Swagger로 검증하세요.
- 패키지 화면 없음: 패키지 전체 폴더를 옮겼는지, `backend/web/index.html`이 있는지 확인.
- PowerShell 실행 정책: 이 버전에는 .ps1이 없으므로 정책을 변경하지 않습니다. Windows 자체의 실행 제한 정책이 있는 경우 관리자와 확인합니다.
