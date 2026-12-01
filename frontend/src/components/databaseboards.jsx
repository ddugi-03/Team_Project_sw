import { useEffect, useState } from 'react'
import { isBoardBusy, useIdeaStore } from '../store/useideastore'

export default function DatabaseBoards() {
  const boards = useIdeaStore((state) => state.databaseBoards)
  const total = useIdeaStore((state) => state.databaseTotal)
  const offset = useIdeaStore((state) => state.databaseOffset)
  const loading = useIdeaStore((state) => state.isLoadingDatabase)
  const error = useIdeaStore((state) => state.databaseError)
  const busy = useIdeaStore(isBoardBusy)
  const active = useIdeaStore((state) => state.history.find((board) => board.id === state.activeBoardId))
  const load = useIdeaStore((state) => state.loadDatabaseBoards)
  const save = useIdeaStore((state) => state.saveDatabaseBoard)
  const open = useIdeaStore((state) => state.openDatabaseBoard)
  const remove = useIdeaStore((state) => state.deleteDatabaseBoard)
  const [deleting, setDeleting] = useState(null)
  useEffect(() => { load() }, [load])

  return <section className="database-boards" aria-labelledby="database-boards-heading">
    <h2 id="database-boards-heading">DB 보드</h2>
    <p>현재 작업을 서버에 보관합니다. 브라우저 자동 저장과 별도로 DB 저장을 눌러 주세요.</p>
    <div className="database-actions">
      <button type="button" disabled={busy || !active} onClick={() => save()}>DB 저장</button>
      {active?.serverId && <button type="button" disabled={busy} onClick={() => save({ asNew: true })}>새 사본 저장</button>}
      <button type="button" disabled={busy || loading} onClick={() => load(offset)}>목록 새로고침</button>
    </div>
    {loading && <p role="status">DB 목록을 불러오는 중…</p>}
    {error && <p role="alert">{error}</p>}
    {!loading && !error && total === 0 && <p>DB에 저장한 보드가 없습니다.</p>}
    <ul>
      {boards.map((board) => <li key={board.id}>
        <button type="button" className="database-open" disabled={busy} onClick={() => open(board.id)}>
          <strong>{board.topic.trim() || '제목 없는 보드'}</strong>
          <span>카드 {board.idea_count}개 · {new Date(board.updated_at).toLocaleString('ko-KR')}</span>
        </button>
        {deleting === board.id ? <div className="database-actions">
          <span>DB에서 삭제할까요?</span>
          <button type="button" disabled={busy} onClick={async () => { await remove(board.id, board.revision); setDeleting(null) }}>삭제 확정</button>
          <button type="button" disabled={busy} onClick={() => setDeleting(null)}>취소</button>
        </div> : <button type="button" disabled={busy} onClick={() => setDeleting(board.id)} aria-label={`${board.topic || '제목 없는 보드'} DB 삭제`}>삭제</button>}
      </li>)}
    </ul>
    {total > 50 && <div className="database-actions">
      <button type="button" disabled={busy || loading || offset === 0} onClick={() => load(Math.max(0, offset - 50))}>이전</button>
      <span>{offset + 1}–{Math.min(offset + 50, total)} / {total}</span>
      <button type="button" disabled={busy || loading || offset + 50 >= total} onClick={() => load(offset + 50)}>다음</button>
    </div>}
  </section>
}
