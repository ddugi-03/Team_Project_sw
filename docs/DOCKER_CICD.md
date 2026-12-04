# 노트북용 Docker·CI/CD

## 구조와 범위

브라우저 → `localhost:8080` → Docker의 React 화면 + FastAPI → 노트북 Ollama.
프론트와 백엔드를 한 이미지에 묶어 같은 주소에서 제공합니다. 노트북에는 프로젝트용 Python/Node를 따로 설치할 필요가 없고 Docker Desktop과 Ollama가 필요합니다. 모델 파일은 이미지에 포함하지 않습니다.

- **CI:** PR과 dev/main 변경 시 백엔드·실행 도구·프론트 검사 → 도커 이미지 빌드 → 실제 컨테이너 화면/API 검사.
- **CD(지속적 전달):** dev/main 병합 후 검사를 통과한 이미지를 GHCR에 업로드합니다. 노트북에서는 이미지 업데이트를 직접 실행합니다.
- 노트북 자동 배포용 self-hosted runner는 설치하지 않습니다. 현재는 **이미지 전달 자동화 + 노트북 수동 반영**이며 완전 자동 배포라고 발표하지 않습니다.
- CI는 생성·임베딩 응답을 대체합니다. 실제 모델 품질·추론 속도, 30쌍 재현을 검증하는 과정은 아닙니다.

## 최초 준비

1. [Docker Desktop for Windows](https://docs.docker.com/desktop/setup/install/windows-install/)를 설치하고 실행합니다. Linux containers 모드를 사용하며, WSL 관련 설치/재부팅이 필요하면 설치 안내를 따릅니다.
2. Ollama에서 사용할 두 모델을 준비합니다. 기본 시연 이미지는 **실제 추론**을 하는 `qwen3:1.7b` 모드이며 고정 응답이 아닙니다.

```powershell
ollama pull qwen3:1.7b
ollama pull bge-m3
```

3. 컨테이너에서 노트북 Ollama에 접근할 수 있어야 합니다. 기본 loopback 바인딩으로 연결되지 않으면 트레이의 Ollama를 종료한 후 별도 PowerShell 창에서 실행합니다.

```powershell
$env:OLLAMA_HOST = '0.0.0.0:11434'
ollama serve
```

이 창은 시연 중 유지합니다. 11434 포트를 인터넷에 공개하거나 공유기에서 포트 포워딩할 필요는 없습니다. 앱 포트는 Compose에서 노트북의 127.0.0.1에만 연결합니다.

## 소스로 빌드·실행

프로젝트 루트에서 실행합니다. 기존 런처와 동시에 실행할 필요는 없습니다.

```powershell
docker compose up -d --build
docker compose ps
```

브라우저에서 **http://localhost:8080** 을 엽니다. 기본 8000 포트의 기존 실행과 구분하기 위해 8080을 사용합니다.

```powershell
docker compose logs --tail 100 app
docker compose down
```

컨테이너 healthy 표시는 웹/API가 실행 중이라는 뜻입니다. Ollama와 모델까지 준비되었다는 의미는 아닙니다. 실제 생성·조합·두 개 이상의 조합 결과 비교를 별도로 시연하세요. 아이디어 기록은 브라우저 localStorage에 저장되므로 기존 localhost:5173/8000 기록을 옮기려면 보드 JSON을 내보내고 새 주소에서 불러옵니다.

## GitHub 이미지로 업데이트

PR 병합 후 저장소의 **Actions → Test, build and deliver**에서 test와 demo/normal container 작업 성공을 확인합니다. 업로드가 완료되어야 다음 명령을 사용할 수 있습니다.

```powershell
docker compose pull app
docker compose up -d --no-build --wait app
```

이미지 경로는 `ghcr.io/ddugi-03/team_project_sw:dev-demo`입니다. dev-normal, main-demo, main-normal 및 커밋별 태그도 발행합니다. main 이미지는 main에 병합될 때 생성됩니다. GHCR 패키지가 비공개이면 권한 있는 계정으로 `docker login ghcr.io`가 필요하며, 공개 다운로드를 원하면 패키지 관리자가 GitHub Packages에서 공개 여부를 직접 설정합니다. 토큰을 코드나 채팅에 붙여 넣지 않습니다.

일반 모델을 쓰려면 프로젝트 루트에 `.env`를 생성해 다음 값을 넣습니다. 이 파일은 Git에 올라가지 않습니다.

```dotenv
APP_IMAGE=ghcr.io/ddugi-03/team_project_sw:dev-normal
DEMO_MODE=false
OLLAMA_MODEL=qwen2.5:7b
```

`ollama pull qwen2.5:7b` 후 다시 빌드하거나 해당 normal 이미지를 pull합니다. `DEMO_MODE`는 **빌드 시** 프론트와 백엔드에 함께 반영됩니다. 기존 이미지의 모드를 런타임 환경변수만으로 바꾸지 않습니다. `backend/.env`는 기존 런처용이며 Compose가 자동으로 읽지 않습니다.

발표 전 검증한 이미지를 고정하려면 APP_IMAGE를 `ghcr.io/ddugi-03/team_project_sw:<병합 커밋 전체 SHA>-demo`로 지정합니다. 되돌릴 때도 이전에 성공한 커밋 태그를 지정하고 pull/up합니다. 업데이트는 컨테이너를 교체하므로 진행 중인 AI 요청이 끝난 뒤 실행하세요.

## 첫 GitHub 실행 확인

워크플로 파일을 담은 PR에서도 CI가 실행됩니다. 워크플로에 패키지 쓰기 권한을 선언했으며 별도 서버 비밀키는 필요하지 않습니다. 저장소 정책이 Actions/패키지 게시를 막으면 Settings → Actions에서 해당 정책을 확인해야 합니다. PR에서는 이미지 게시를 하지 않습니다.

Docker Desktop이 없는 환경에서는 컨테이너 빌드/실행을 검증했다고 말할 수 없습니다. GitHub Actions 실행 결과와 실제 노트북 시연 결과를 각각 확인하세요.

참고: [Docker Desktop 호스트 연결](https://docs.docker.com/desktop/features/networking/networking-how-tos/), [Ollama 서버 설정](https://docs.ollama.com/faq), [GitHub 이미지 게시](https://docs.github.com/en/actions/tutorials/publish-packages/publish-docker-images).
