import { useEffect, useState } from 'react'
import { isBoardBusy, useIdeaStore } from '../store/useideastore'
import { boardIsDirty } from '../services/boardAutosave'

export default function TopicHistory() {
  const history = useIdeaStore((state) => state.history)
  const activeId = useIdeaStore((state) => state.activeBoardId)
  const remote = useIdeaStore((state) => state.databaseBoards)
  const total = useIdeaStore((state) => state.databaseTotal)
  const offset = useIdeaStore((state) => state.databaseOffset)
  const loading = useIdeaStore((state) => state.isLoadingDatabase)
  const error = useIdeaStore((state) => state.databaseError)
  const localLoadFailed = useIdeaStore((state) => state.historyLoadFailed)
  const localSaveFailed = useIdeaStore((state) => state.historySaveFailed)
  const busy = useIdeaStore(isBoardBusy)
  const newBoard = useIdeaStore((state) => state.newBoard)
  const openLocal = useIdeaStore((state) => state.openBoard)
  const openRemote = useIdeaStore((state) => state.openDatabaseBoard)
  const remove = useIdeaStore((state) => state.deleteDatabaseBoard)
  const load = useIdeaStore((state) => state.loadDatabaseBoards)
  const [deleting, setDeleting] = useState(null)
  useEffect(() => { load() }, [load])
  const active = history.find((board) => board.id === activeId)
  const entries = remote.map((board) => ({ ...board, remoteId: board.id,
    local: active?.serverId === board.id ? active : history.find((local) => local.serverId === board.id), key: `server-${board.id}` }))
  const included = new Set(remote.map((board) => board.id))
  const seen = new Set()
  for (const local of history) {
    if (local.serverId && included.has(local.serverId)) continue
    if (!local.serverId && !boardIsDirty(local)) continue
    const key = local.serverId ? `server-${local.serverId}` : `local-${local.id}`
    if (seen.has(key) || !local.ideas.length) continue
    seen.add(key)
    entries.push({ topic: local.topic, key, local, remoteId: local.serverId,
      revision: local.serverRevision, updated_at: local.createdAt })
  }
  const timestamp = (entry) => Math.max(Date.parse(entry.updated_at) || 0, Date.parse(entry.local?.createdAt) || 0)
  entries.sort((a,b) => timestamp(b) - timestamp(a))
  return <nav className="topic-history conversations" aria-labelledby="topic-history-heading">
    <button type="button" className="new-conversation" disabled={busy} onClick={newBoard}>＋ 새 브레인스토밍</button>
    <h2 id="topic-history-heading">이전 브레인스토밍</h2>
    {loading && <p role="status">목록을 불러오는 중…</p>}
    {error && <p role="alert">이전 목록을 불러오지 못했습니다. <button type="button" onClick={() => load(offset)}>다시 시도</button></p>}
    {!entries.length && !loading && <p>시작한 브레인스토밍이 여기에 표시됩니다.</p>}
    <ul>{entries.map((entry) => {
      const local = entry.local
      const selected = entry.remoteId ? active?.serverId === entry.remoteId : activeId === local?.id
      return <li key={entry.key}>
        <button type="button" aria-current={selected ? 'true' : undefined} disabled={busy}
          title={entry.topic || '제목 없는 브레인스토밍'} onClick={() => {
            if (selected) return
            if (local && (boardIsDirty(local) || local.autoSaving)) openLocal(local.id)
            else if (entry.remoteId) openRemote(entry.remoteId)
            else openLocal(local.id)
          }}>
          <span className="topic-history-title">{local?.topic || entry.topic || '제목 없는 브레인스토밍'}</span>
          <span className="conversation-meta">{local?.autoSaving ? '저장 중…' : local?.syncError ? '이 기기에 보관 중' : local && boardIsDirty(local) ? '저장 대기' : '저장됨'}</span>
        </button>
        {entry.remoteId && (deleting === entry.key ? <div className="conversation-delete">
          <span>이 브레인스토밍을 삭제할까요?</span>
          <button type="button" disabled={busy || local?.autoSaving || boardIsDirty(local)} onClick={async () => {
            const ids = new Set(useIdeaStore.getState().history.filter((board) => board.serverId === entry.remoteId).map((board) => board.id))
            await remove(entry.remoteId, local?.serverRevision ?? entry.revision)
            if (useIdeaStore.getState().notice?.type === 'success') useIdeaStore.setState((state) => ({
              history: state.history.filter((board) => !ids.has(board.id)),
              ...(ids.has(state.activeBoardId) ? { activeBoardId: null, topic: '', ideas: [], positions: {}, selectedIds: [] } : {}),
            }))
            setDeleting(null)
          }}>삭제 확인</button>
          <button type="button" onClick={() => setDeleting(null)}>취소</button>
        </div> : <button type="button" className="conversation-remove" disabled={busy || local?.autoSaving || boardIsDirty(local)}
          aria-label={`${entry.topic} 삭제`} onClick={() => setDeleting(entry.key)}>삭제</button>)}
      </li>
    })}</ul>
    {total > 50 && <div className="conversation-pages">
      <button type="button" disabled={busy || loading || offset === 0} onClick={() => load(Math.max(0,offset-50))}>이전</button>
      <button type="button" disabled={busy || loading || offset+50 >= total} onClick={() => load(offset+50)}>다음</button>
    </div>}
    {localLoadFailed && <p role="status">일부 저장 기록을 불러오지 못했습니다. 정상 기록은 계속 사용할 수 있습니다.</p>}
    {localSaveFailed && <p role="status">이 기기에 임시 보관하지 못했습니다. 서버 저장 상태를 확인해 주세요.</p>}
  </nav>
}
