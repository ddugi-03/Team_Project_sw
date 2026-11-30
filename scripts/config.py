"""Interactive edits of backend execution settings, with explicit confirmation."""
import common as c


def config():
    c.initialize_env()
    s = c.project_settings()
    fixed = c.package_mode()
    print(f'실행 모드: {"demo" if s.demo else "normal"} | 모델: {s.model}')
    print(f'백엔드: {s.url} | Ollama: {s.ollama} | CORS: {s.cors or "disabled"}')
    print('[1] 실행 모드 변경 (기본 모델도 변경)' if fixed is None else '[1] 실행 모드는 빌드 시 고정되어 변경 불가')
    print('[2] 모델 이름 변경')
    print('[3] 백엔드 포트 변경')
    print('[4] 로컬 CORS 허용 주소 변경')
    print('[0] 이전 메뉴')
    choice = input('선택: ').strip()
    if choice == '0':
        return
    if choice == '1' and fixed is None:
        demo = c.choose_mode()
        updates = {'OLLAMA_DEMO_MODE': str(demo).lower(), 'OLLAMA_MODEL': c.MODELS[demo]}
    elif choice == '2':
        updates = {'OLLAMA_MODEL': input('모델 이름 (예: qwen3:1.7b): ').strip()}
    elif choice == '3':
        updates = {'APP_PORT': input('백엔드 포트: ').strip()}
    elif choice == '4':
        updates = {'CORS_ALLOW_ORIGINS': input('쉼표로 구분한 로컬 주소 (빈 값은 CORS 비활성화): ').strip()}
    else:
        raise RuntimeError('잘못된 선택이거나 사용할 수 없는 항목입니다.')
    c.parse_settings({**c.read_env(c.BACKEND_ENV), **updates})
    print('변경 사항:', updates)
    if input('backend/.env에 저장하시겠습니까? [y/N]: ').strip().lower() == 'y':
        c.update_settings(updates)
        print('저장했습니다. 필요한 경우 메뉴 3에서 모델을 다운로드하세요. 모드 변경 후 웹 패키지는 메뉴 7에서 다시 빌드하세요.')
    else:
        print('변경하지 않았습니다.')
