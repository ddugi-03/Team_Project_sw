"""Interactive Windows manager. Backend-only commands require no Node.js."""
import subprocess
import sys
import common as c
from setup import setup
from start import start
from status import status
from config import config
from model import model
from build import build
from test import test


def launcher():
    if run_action(c.check_python):
        return 1
    actions = {'1': status, '2': setup, '3': model, '4': config,
               '5': lambda: start(web=False), '6': lambda: start(web=True), '7': test, '8': build}
    while True:
        print('\n=== AI Brainstorming Platform Manager ===')
        print('[1] Environment status')
        print('[2] Initial setup / backend dependencies')
        print('[3] Ollama model management')
        print('[4] Execution settings')
        print('[5] Start backend only (Swagger)')
        print('[6] Start packaged web application')
        print('[7] Tests / real AI / Web UI integration')
        print('[8] Build partial package (source checkout only)')
        print('[0] Exit')
        try:
            choice = input('Select: ').strip()
        except (EOFError, KeyboardInterrupt):
            return 0
        if choice == '0':
            return 0
        action = actions.get(choice)
        if action is None:
            print('Invalid selection.')
        else:
            run_action(action)


def run_action(action):
    try:
        action()
        return 0
    except KeyboardInterrupt:
        print('\nCancelled.')
        return 130
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, EOFError, subprocess.SubprocessError) as exc:
        print(f'FAILED: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(launcher())
