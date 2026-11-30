# feat: AI 호출 안정화 및 부분 패키지 Web UI 통합 검증

## 목적
- 4주차 BE-A의 실패 유형별 예외 처리, 재시도 및 전체 대기 시간 제한 구현.
- 기존 CLI의 부분 패키징 결과를 검증하고 실제 Web UI를 실행하여 수동 통합 검증할 수 있도록 개선.

## 변경 사항

| 파일 | 변경 내용 |
| --- | --- |
| `backend/app/core/ai_retry.py` (신규) | 유형별 재시도, 총 호출 상한, 요청 시간 제한 및 503/504 핸들러 |
| `backend/app/core/exceptions.py` | 기존 파싱 검증 유지, 공통 재시도 정책 사용, 연결 실패 502 |
| `backend/app/services/ai_service.py` | 공통 호출 정책 적용, 기존 프롬프트 및 모델 설정 유지, 신규 예외 분류 |
| `backend/main.py` | 타임아웃/모델 서버 오류 핸들러 등록 |
| `backend/tests/test_ai_retry_policy.py` (신규) | 재시도 횟수, 혼합 오류, 취소, 시간 제한, 파싱 검증 |
| `backend/tests/test_api_integration.py`, `test_backend_b.py` | 변경된 오류 계약과 실제 호출 횟수 검증 |
| `scripts/test.py`, `scripts/launcher.py` | 7→3 Web UI 통합 테스트, 동일 서버의 실제 AI 검증 및 브라우저 실행 |
| `scripts/web_verify.py` (신규) | 빌드 산출물, 모드, HTML 엔트리 자산, HTTP API 경로 점검 |
| `scripts/build.py` | 검증에 성공한 패키지만 최종 dist 폴더로 이동 |
| `scripts/test_automation.py` | 기존 24개 + 웹 검증 4개 테스트 |
| `docs/SETUP.md` | 실행·검증 방법 및 오류 정책 갱신 |

## 오류 정책

| 실패 | HTTP | error_code | 추가 재시도 |
| --- | --- | --- | ---: |
| 네트워크 연결/전송 실패 | 502 | OLLAMA_CONNECTION_ERROR | 1 |
| AI 응답 형식/개수 오류 | 502 | AI_PARSE_ERROR | 2 |
| Ollama HTTP 5xx(504 제외), 429 | 503 | AI_SERVER_ERROR | 2 |
| 모델 미설치 등 기타 4xx | 503 | AI_SERVER_ERROR | 0 |
| 타임아웃 (HTTP 504 포함) | 504 | AI_TIMEOUT | 0 |
| 예상치 못한 백엔드 오류 | 500 | FastAPI 기본 응답 | 0 |
| 사용자 요청 검증 실패 | 422 | FastAPI 기본 응답 | 0 |

최초 호출 포함 최대 3회, 0.5초 간격. 기존 HTTPX 60초는 유지, asyncio로 개별 호출에도 60초 제한을 두고 전체 처리에는 기본 185초 상한을 적용(기존 FE/CLI 240초보다 작음). 재시도 가능 오류가 섞여도 총 상한을 공유한다. HTTP 요청 취소가 Ollama의 내부 추론 즉시 중단을 보장하지는 않는다. 성공 응답 계약, 생성·조합 프롬프트 및 모델 옵션은 변경하지 않았다. 타임아웃 수치는 임시 기본값으로, 실측 후 팀 합의에 따라 조정 가능하다. 별도 로그 정책 변경은 보류한다.

## 검증 결과 및 남은 작업

- [x] Python 문법 검사
- [x] 기존 CLI 및 신규 웹 테스트 28/28 (Linux, 모킹 포함)
- [x] 재시도 정책 12/12 (Linux, dev 파서·스키마를 재현한 격리 테스트 환경; 전체 저장소 테스트 아님)
- [x] 실제 로컬 Uvicorn HTTP 정적 파일 제공 확인 (테스트용 HTML/JS/CSS, 최소 API 라우터)
- [ ] Windows에서 패치 적용 후 백엔드 전체 unittest 실행 (7→1)
- [ ] 실제 Ollama 경량 모드 검증 (7→2)
- [ ] 실제 React/Vite 빌드 및 패키지 파일 검증 (8)
- [ ] 패키지의 실제 Ollama + Web UI 통합 확인 (7→3)
- [ ] 별도 Windows 기기에 패키지 복사 후 setup/start 확인

## 적용 및 유의사항

기존 CLI partial + Python 호환성 + 진단 패치를 적용한 소스 체크아웃 기준. GitHub dev 트리 `2ae1eb0f4a4541fa003b365f078413352561d0b7`의 BE 코드와 비교했다. 컨테이너에서 전체 GitHub clone 및 npm 다운로드가 불가능하여 전체 회귀 테스트와 실빌드는 하지 않았다. 기존 package.json/lock의 @xyflow/react 항목 차이가 남아 있으므로 npm ci 실패 시 FE 담당자와 확인한다. 락 파일은 수정하지 않았다. 실제 .env, .venv, 모델 및 독립 실행형 EXE는 포함하지 않는다.

ZIP을 루트에 풀고 `py -3.13 apply_backend_stability.py --check`, 성공하면 `py -3.13 apply_backend_stability.py`를 실행한다. 이 임시 적용 도구는 기존 함수/테스트의 필요한 부분만 변경하고 소스 앵커가 맞지 않으면 쓰기 전에 중단한다. 적용 후 git diff를 검토하고 임시 도구는 삭제한다(커밋 대상 아님). 소스가 달라 검사 실패 시 강제 적용하지 않는다.
