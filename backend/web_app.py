"""Serve the compiled UI after registering all existing FastAPI routes."""
from pathlib import Path
from fastapi.staticfiles import StaticFiles
from main import create_app


def create_web_app():
    web = Path(__file__).resolve().parent / 'web'
    if not (web / 'index.html').is_file():
        raise RuntimeError('Missing built frontend: backend/web/index.html')
    application = create_app()
    application.mount('/', StaticFiles(directory=web, html=True), name='web')
    return application


app = create_web_app()
