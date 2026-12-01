import { requestSaveBoard } from './api'
import { toBoardDocument, checkSavedMetadata } from '../utils/boardDocument'

export const boardIsDirty = (board) => Boolean(board) && (board.localRevision ?? 1) > (board.savedLocalRevision ?? 0)

// Serialize each board independently. A response for a previous board never changes the current canvas.
export function createBoardAutosaver(store, { delay = 600, save = requestSaveBoard } = {}) {
  const timers = new Map()
  const running = new Map()
  const controllers = new Set()
  let stopped = false
  const boardAt = (id) => store.getState().history.find((board) => board.id === id)
  const update = (id, transform) => store.setState((state) => ({
    history: state.history.map((board) => board.id === id ? transform(board) : board),
  }))
  const schedule = (id, wait = delay) => {
    clearTimeout(timers.get(id))
    if (stopped) return
    timers.set(id, setTimeout(() => { timers.delete(id); persist(id) }, wait))
  }
  const persist = async (id) => {
    if (stopped || running.has(id)) return
    let snapshot = boardAt(id)
    if (!snapshot || (!snapshot.ideas.length && !snapshot.serverId) || !boardIsDirty(snapshot) || snapshot.syncConflict) return
    if (store.getState().isDatabaseBusy) { schedule(id, 250); return }
    if (!snapshot.serverId && !snapshot.pendingServerId) {
      update(id, (board) => ({ ...board, pendingServerId: crypto.randomUUID() }))
      snapshot = boardAt(id)
    }
    const revision = snapshot.localRevision ?? 1
    const controller = new AbortController()
    controllers.add(controller)
    update(id, (board) => ({ ...board, autoSaving: true, syncError: '' }))
    const operation = (async () => {
      try {
        const saved = checkSavedMetadata(await save(toBoardDocument(snapshot), snapshot.serverId,
          snapshot.serverRevision, snapshot.pendingServerId, controller.signal))
        if (stopped) return
        update(id, (board) => ({ ...board, serverId: saved.id, serverRevision: saved.revision,
          savedLocalRevision: revision, autoSaving: false, syncError: '', syncConflict: false }))
        await store.getState().loadDatabaseBoards()
      } catch (error) {
        if (stopped) return
        const conflict = error.response?.status === 409
        update(id, (board) => ({ ...board, autoSaving: false, syncConflict: conflict,
          syncError: conflict ? '다른 창에서 변경되었습니다. 이 기기의 변경 내용은 보관 중입니다.'
            : '서버에 저장하지 못했습니다. 이 기기에 변경 내용을 보관 중입니다.' }))
      }
    })()
    running.set(id, operation)
    try { await operation } finally {
      running.delete(id)
      controllers.delete(controller)
      const latest = boardAt(id)
      if (!stopped && latest && !latest.syncConflict && (latest.localRevision ?? 1) > revision) schedule(id)
    }
  }
  if (store.getState().history.some((board) => board.autoSaving)) {
    store.setState((state) => ({ history: state.history.map((board) => board.autoSaving ? { ...board, autoSaving: false } : board) }))
  }
  const unsubscribe = store.subscribe((state, previous) => {
    for (const board of state.history) {
      const old = previous.history.find((item) => item.id === board.id)
      if (!old || board.localRevision !== old.localRevision || board.autosaveRetry !== old.autosaveRetry
        || (state.activeBoardId === board.id && state.activeBoardId !== previous.activeBoardId)) schedule(board.id)
    }
  })
  if (store.getState().activeBoardId !== null) schedule(store.getState().activeBoardId)
  return {
    flush: async (id = store.getState().activeBoardId) => {
      clearTimeout(timers.get(id)); timers.delete(id)
      if (running.has(id)) await running.get(id)
      await persist(id)
    },
    dispose: () => {
      stopped = true; unsubscribe()
      for (const timer of timers.values()) clearTimeout(timer)
      for (const controller of controllers) controller.abort()
    },
  }
}
