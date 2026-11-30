"""Windows manager: run, test and build are separate actions."""
import subprocess
import sys
import common as c
from setup import setup
from start import start, start_menu
from status import status
from config import config
from model import model
from build import build
from test import test


def launcher():
    if run_action(c.check_python):
        return 1
    actions = {'1': status, '2': setup, '3': model, '4': config,
               '5': start_menu, '6': test, '7': build}
    while True:
        print('\n=== AI 브레인스토밍 플랫폼 관리 도구 ===')
        print('실행 환경:', '배포 패키지' if c.MANIFEST.is_file() else '원본 프로젝트')
        try:
            s = c.project_settings()
            print(f'실행 모드: {c.mode_label(s.demo)} | 모델: {s.model} | 주소: {s.url}')
        except (OSError, ValueError, RuntimeError) as exc:
            print(f'설정 확인 필요: {exc} (메뉴 2 또는 4)')
        print('[1] 환경 및 설치 상태 확인')
        print('[2] 초기 설치 및 백엔드 의존성 구성')
        print('[3] AI 모델 관리')
        print('[4] 실행 환경 설정')
        print('[5] 프로그램 실행 (Swagger 또는 웹 UI)')
        print('[6] 기능 검증 및 테스트')
        print('[7] 배포용 패키지 생성' + (' (원본 프로젝트에서만 가능)' if c.MANIFEST.is_file() else ''))
        print('[0] 종료')
        try:
            choice = input('실행할 메뉴 번호: ').strip()
        except (EOFError, KeyboardInterrupt):
            return 0
        if choice == '0':
            return 0
        action = actions.get(choice)
        if action is None:
            print('잘못된 선택입니다. 메뉴 번호를 입력하세요.')
        else:
            run_action(action)


def run_action(action):
    try:
        action()
        return 0
    except KeyboardInterrupt:
        print('\n작업을 취소했습니다.')
        return 130
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, EOFError, subprocess.SubprocessError) as exc:
        print(f'[실패] {exc}', file=sys.stderr)
        print('메뉴 1에서 환경을 확인하거나 docs/SETUP.md의 문제 해결 항목을 참고하세요.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(launcher())
