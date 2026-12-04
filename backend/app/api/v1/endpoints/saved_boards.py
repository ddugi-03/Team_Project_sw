"""Local server board CRUD; every update/delete checks the client's revision."""
from contextlib import contextmanager
import sqlite3
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from pydantic import ValidationError
from app.repositories.boards import get_board_repository, BoardNotFound, BoardConflict
from app.schemas.board import BoardDocument
from app.schemas.saved_board import SavedBoardSummary, SavedBoard, SavedBoardList, UpdateBoardRequest

router = APIRouter(prefix='/boards', tags=['saved boards'])


@contextmanager
def database_errors():
    try:
        yield
    except BoardNotFound:
        raise HTTPException(404, detail='저장된 보드를 찾을 수 없습니다.') from None
    except BoardConflict:
        raise HTTPException(409, detail='다른 창에서 보드가 변경됐습니다. 다시 불러오거나 새 사본으로 저장해 주세요.') from None
    except (sqlite3.Error, OSError, ValueError, ValidationError):
        raise HTTPException(503, detail='보드 DB를 사용할 수 없습니다. 현재 작업은 유지됩니다.') from None


@router.post('', response_model=SavedBoardSummary, status_code=201)
def create_board(document: BoardDocument, client_id: UUID | None = Header(default=None, alias="X-Client-Board-ID"), repository=Depends(get_board_repository)):
    with database_errors():
        return repository.save(document, client_id=str(client_id) if client_id else None)


@router.get('', response_model=SavedBoardList)
def list_boards(limit: int = Query(default=50, ge=1, le=100), offset: int = Query(default=0, ge=0),
                repository=Depends(get_board_repository)):
    with database_errors():
        return repository.list(limit, offset)


@router.get('/{board_id}', response_model=SavedBoard, response_model_exclude_none=True)
def get_board(board_id: UUID, repository=Depends(get_board_repository)):
    with database_errors():
        return repository.load(str(board_id))


@router.put('/{board_id}', response_model=SavedBoardSummary)
def update_board(board_id: UUID, request: UpdateBoardRequest, repository=Depends(get_board_repository)):
    with database_errors():
        return repository.save(request.document, str(board_id), request.expected_revision)


@router.delete('/{board_id}', status_code=204)
def delete_board(board_id: UUID, expected_revision: int = Query(ge=1), repository=Depends(get_board_repository)):
    with database_errors():
        repository.delete(str(board_id), expected_revision)
    return Response(status_code=204)
