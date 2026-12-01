# 보드 DB 저장

## 사용 흐름

왼쪽 **DB 보드**에서 **DB 저장**을 누르면 현재 주제, 카드 내용, 태그, 조합 연결선, 카드 위치를 서버에 저장합니다. 목록에서 보드를 누르면 불러올 수 있습니다. 불러오기 전의 작업도 브라우저 기록에 남습니다. 같은 보드에서 다시 DB 저장하면 수정 저장하며 **새 사본 저장**은 별도 보드를 만듭니다. 목록은 최근 수정 순으로 50개씩 표시합니다.

브라우저 자동 저장은 작업 임시 보관이고 DB 저장은 명시적 저장입니다. 기존 브라우저 기록이나 JSON 파일을 DB로 자동 이동하지 않습니다. 원하는 기록을 열거나 파일 복원 후 DB 저장하세요. DB 삭제는 화면에서 두 번 확인하며 브라우저의 작업 사본은 지우지 않습니다.

이 DB는 로그인 없는 노트북 단일 서버용 공용 보관함입니다. 같은 서버에 연결하는 브라우저는 같은 DB 목록을 봅니다. 사용자별 소유권·접근 제어를 구현한 것으로 발표하지 않습니다. Docker는 기존처럼 127.0.0.1에 앱 포트를 연결합니다.

## SQLite 선택

노트북에서 별도 DB 서버 설치 없이 실제 관계형 저장·트랜잭션을 사용할 수 있도록 Python 표준 sqlite3를 사용합니다. 테스트와 서버 재시작 후에도 유지되는 파일 DB이며 메모리 DB나 브라우저 저장을 DB라고 부르지 않습니다. 다중 사용자 공개 서비스로 확장할 때는 인증·소유권과 PostgreSQL 같은 서버 DB 도입을 별도로 검토합니다.

| 테이블 | 저장 내용 | 관계 |
|---|---|---|
| boards | UUID, 주제, 파일 형식·버전, 저장 revision, 생성·수정 시간 | 보드 기본 정보 |
| ideas | 보드 ID, 기존 카드 ID, 제목·설명, 태그 JSON, 선택적 평가 JSON, 순서 | boards에 속함 |
| edges | 보드 ID, 자식 카드 ID, 부모 카드 ID, 부모 순서 | 같은 보드의 실제 카드 두 개를 외래키로 참조 |
| positions | 보드 ID, 카드/주제 ID, x·y | boards에 속함; 주제 카드는 topic으로 보관 |

카드 ID는 보드 안에서 유일하므로 서로 다른 보드에 같은 카드 ID가 있어도 됩니다. 모든 카드 삽입 후 연결선을 삽입해 파일의 카드 순서와 무관하게 복원합니다. 기존 BoardDocument 검증으로 중복·없는 부모·순환·잘못된 위치를 거절한 뒤 저장하며, 불러올 때도 검증합니다. 저장 도중 실패하면 카드·연결선·위치·revision을 모두 되돌립니다. 삭제는 외래키 cascade로 해당 보드 데이터만 함께 삭제합니다.

DB의 PRAGMA user_version은 1입니다. 알 수 없는 버전의 DB는 덮어쓰거나 임의 변환하지 않고 오류를 알립니다. 다음 스키마 변경 시 명시적인 마이그레이션이 필요합니다. 점수·실측 로그·모델 파일은 이 DB에 저장하지 않습니다. 현재 화면의 AI 참고 점검은 검증 완료 기록으로 영구 저장하지 않습니다.

## 저장 위치와 Docker 유지

- 직접 실행/런처 기본: `backend/.runtime/idea-note.sqlite3`
- 직접 실행 환경변수 또는 런처의 `backend/.env`에 BOARD_DB_PATH를 지정하면 경로를 바꿀 수 있습니다. 다른 상대 경로 혼동을 피하려면 절대 경로를 사용하세요.
- Docker 이미지: `/app/data/idea-note.sqlite3`, Compose의 `board-data` named volume에 보관합니다.
- `docker compose down` 및 이미지 pull/up은 볼륨을 유지합니다. **`docker compose down -v`나 볼륨 삭제는 DB도 지우므로 발표 준비 중 사용하지 마세요.**
- 기존 소스 실행 DB와 Docker 볼륨 DB는 별도입니다. 옮길 보드를 JSON으로 내보내고 새 실행 주소에서 복원 → DB 저장하면 됩니다.

SQLite WAL을 사용하므로 실행 중인 DB 파일만 탐색기로 복사해 백업하지 않습니다. 프로젝트 Python 환경에서 아래 명령은 실행 중에도 일관된 백업을 만들며, 이미 존재하는 대상 파일을 덮어쓰지 않습니다.

```powershell
python scripts/backup_boards.py --out backups/idea-note-before-presentation.sqlite3
```

DB 경로를 바꿨다면 `--source 실제_DB_경로`를 함께 지정하세요. 백업 도구는 backend/.env를 자동으로 읽지 않습니다.

Docker DB를 백업할 때는 실행을 잠시 멈춘 뒤 볼륨의 전체 DB 관련 파일을 함께 보관하거나, 컨테이너 안에서 sqlite3 backup API로 별도 파일을 만든 뒤 꺼내세요. 발표용 보드는 JSON 파일도 함께 내보내 보관하는 것이 간단합니다.

## 충돌 처리

수정·삭제 요청은 읽어 온 revision을 함께 보냅니다. 다른 창이 먼저 수정했으면 HTTP 409로 거절하고 DB를 덮어쓰지 않습니다. 현재 브라우저 작업은 유지되므로 **새 사본 저장**하거나 최신 DB 보드를 다시 불러와 비교합니다. 없는 보드는 404, 잘못된 보드/ID는 422, 잠김·권한·DB 파일 문제는 503으로 안내합니다. DB 오류 응답에 파일 경로나 내부 SQL은 노출하지 않습니다.

## API

| 요청 | 내용 |
|---|---|
| POST /api/v1/boards | BoardDocument로 새 보드 생성, 201 |
| GET /api/v1/boards?limit=50&offset=0 | 목록·total 조회, limit 최대 100 |
| GET /api/v1/boards/{UUID} | 메타데이터·document 조회 |
| PUT /api/v1/boards/{UUID} | `{expected_revision: 1, document: ...}`로 수정 |
| DELETE /api/v1/boards/{UUID}?expected_revision=1 | 해당 버전 삭제, 204 |

기존 `/board/validate`, `/board/export`는 파일 검증 API로 유지하며 DB를 변경하지 않습니다.

## 확인 방법

DB 저장 → 카드 이동 → 다시 DB 저장 → 페이지 새로고침 → DB 목록에서 복원 → 앱/컨테이너 재시작 → 같은 카드·연결선·위치 확인. 두 창에서 같은 보드를 불러와 순서대로 수정하면 두 번째 창의 이전 revision 저장이 거절되어야 합니다. 삭제는 테스트용 사본으로 확인합니다.

CI는 실제 SQLite 파일, 서로 다른 Python 프로세스의 프론트/API 왕복, 동시 수정·실패 롤백을 검사합니다. Docker 검사에서는 임시 볼륨에 저장한 뒤 컨테이너를 제거·재생성하고 복원·충돌·삭제를 확인합니다. 실제 노트북의 Docker·Ollama 시연까지 검증한 것은 아닙니다.

근거: [Python sqlite3](https://docs.python.org/3.12/library/sqlite3.html), [Docker volumes](https://docs.docker.com/engine/storage/volumes/).
