import { create } from 'zustand'
import { requestIdeas, requestCombination, requestBoardExport, requestBoardValidation } from '../services/api'
import { downloadBoardFile, readBoardFile } from '../utils/boardFile'
import { requestSavedBoards, requestSavedBoard, requestSaveBoard, requestDeleteBoard } from '../services/api'
import { toBoardDocument, fromBoardDocument, checkSavedMetadata } from '../utils/boardDocument'
import { restoreTopicHistory } from '../utils/topicHistory'
import { affectedCardIds, cleanCardEdit } from '../utils/cardEditing'

const historyKey = 'idea-note:topic-history:v1'

function loadHistory() {
  if (typeof window === 'undefined') return {}
  try {
    return restoreTopicHistory(window.localStorage.getItem(historyKey))
  } catch {
    return { historyLoadFailed: true }
  }
}

function updateBoard(state, changes) {
  return {
    ...changes,
    history: state.history.map((board) => (
      board.id === state.activeBoardId ? { ...board, ...changes, localRevision: (board.localRevision ?? 1) + 1 } : board
    )),
  }
}

function activateNewBoard(state, { topic, ideas, positions, serverId, serverRevision }) {
  const usedIds = new Set(state.history.map((board) => board.id))
  let id = state.history.length + 1
  while (usedIds.has(id)) id += 1
  const board = { id, topic, ideas, positions, createdAt: new Date().toISOString(),
    ...(serverId ? { serverId, serverRevision } : { pendingServerId: crypto.randomUUID() }),
    localRevision: 1, savedLocalRevision: serverId ? 1 : 0,
  }
  return {
    activeBoardId: id,
    history: [board, ...state.history],
    topic,
    ideas,
    positions,
    selectedIds: [],
  }
}

export const isEditingLocked = (state) => state.isGenerating || state.isCombining || state.isRestoring || state.isDatabaseBusy

export const isBoardBusy = (state) => isEditingLocked(state) || state.isExporting

const normalize = (items) => items.map((item, index) => ({
  ...item,
  id: String(item.id ?? crypto.randomUUID()),
  title: item.title || `아이디어 ${index + 1}`,
  description: item.description || '',
  tags: Array.isArray(item.tags) ? item.tags : [],
  parentIds: Array.isArray(item.parent_ids) && item.parent_ids.length
    ? item.parent_ids
    : item.parentIds?.length ? item.parentIds : undefined,
}))

const errorMessage = (error) => {
  if (error.code === 'ECONNABORTED' || error.code === 'ETIMEDOUT') return '응답 대기 시간이 초과되었습니다. 잠시 후 다시 시도해 주세요.'
  if (error.code === 'ERR_NETWORK') return '서버에 연결할 수 없습니다.'
  const message = error.response?.data?.error?.message || error.response?.data?.message
  if (typeof message === 'string' && message.trim()) return message
  if (error.response?.data?.detail) {
    const detail = error.response.data.detail
    return typeof detail === 'string' ? detail : '요청 형식을 확인해 주세요.'
  }
  return '요청을 처리하지 못했습니다. 다시 시도해 주세요.'
}

export const useIdeaStore = create((set, get) => ({
  topic: '',
  ideas: [],
  selectedIds: [],
  positions: {},
  history: [],
  activeBoardId: null,
  draftEpoch: 0,
  historySaveFailed: false,
  historyLoadFailed: false,
  ...loadHistory(),
  isGenerating: false,
  isCombining: false,
  isExporting: false,
  isRestoring: false,
  isDatabaseBusy: false,
  isLoadingDatabase: false,
  databaseBoards: [],
  databaseTotal: 0,
  databaseOffset: 0,
  databaseRequest: 0,
  databaseError: '',
  loadDatabaseBoards: async (offset = 0) => {
    const request = get().databaseRequest + 1
    set({ isLoadingDatabase: true, databaseRequest: request, databaseError: '' })
    try {
      const result = await requestSavedBoards(offset)
      if (!Array.isArray(result.items) || !Number.isSafeInteger(result.total)) throw new Error('DB 목록 형식이 올바르지 않습니다.')
      result.items.forEach(checkSavedMetadata)
      if (get().databaseRequest === request) set({ databaseBoards: result.items, databaseTotal: result.total, databaseOffset: offset })
    } catch (error) {
      if (get().databaseRequest === request) set({ databaseError: error.isAxiosError ? errorMessage(error) : error.message })
    } finally {
      if (get().databaseRequest === request) set({ isLoadingDatabase: false })
    }
  },
  saveDatabaseBoard: async ({ asNew = false } = {}) => {
    const state = get()
    if (isBoardBusy(state) || state.activeBoardId === null) return
    const active = state.history.find((board) => board.id === state.activeBoardId)
    if (active?.autoSaving) return
    set({ isDatabaseBusy: true, notice: null })
    try {
      const saved = checkSavedMetadata(await requestSaveBoard(toBoardDocument(state), asNew ? undefined : active?.serverId, active?.serverRevision,
        asNew ? crypto.randomUUID() : active?.pendingServerId))
      set((current) => ({
        history: current.history.map((board) => board.id === state.activeBoardId ? { ...board, serverId: saved.id, serverRevision: saved.revision, savedLocalRevision: active?.localRevision ?? 1, syncError: '', syncConflict: false } : board),
        notice: { type: 'success', text: '브레인스토밍을 보관했습니다.' },
      }))
      await get().loadDatabaseBoards()
      return saved.id
    } catch (error) {
      set({ notice: { type: 'error', text: error.isAxiosError ? errorMessage(error) : error.message } })
    } finally {
      set({ isDatabaseBusy: false })
    }
  },
  openDatabaseBoard: async (id) => {
    if (isBoardBusy(get())) return
    const existing = get().history.find((board) => board.serverId === id)
    if (existing && ((existing.localRevision ?? 1) > (existing.savedLocalRevision ?? 0) || existing.autoSaving)) {
      get().openBoard(existing.id)
      return
    }
    set({ isDatabaseBusy: true, notice: null })
    try {
      const saved = checkSavedMetadata(await requestSavedBoard(id))
      const contents = fromBoardDocument(saved.document)
      set((state) => {
        const local = state.history.find((board) => board.serverId === id)
        if (!local) return activateNewBoard(state, { ...contents, serverId: saved.id, serverRevision: saved.revision })
        const board = { ...local, ...contents, serverRevision: saved.revision, localRevision: 1, savedLocalRevision: 1, autoSaving: false, syncError: '', syncConflict: false }
        return { ...contents, activeBoardId: board.id, selectedIds: [], history: state.history.map((entry) => entry.id === board.id ? board : entry) }
      })
    } catch (error) {
      set({ notice: { type: 'error', text: error.isAxiosError ? errorMessage(error) : error.message } })
    } finally {
      set({ isDatabaseBusy: false })
    }
  },
  deleteDatabaseBoard: async (id, revision) => {
    if (isBoardBusy(get())) return
    const state = get()
    set({ isDatabaseBusy: true, notice: null })
    try {
      await requestDeleteBoard(id, revision)
      set((current) => ({
        history: current.history.map((board) => {
          if (board.serverId !== id) return board
          const copy = { ...board }; delete copy.serverId; delete copy.serverRevision; return copy
        }),
        notice: { type: 'success', text: 'DB 보드를 삭제했습니다. 브라우저의 작업 사본은 유지됩니다.' },
      }))
      await get().loadDatabaseBoards(state.databaseBoards.length === 1 ? Math.max(0, state.databaseOffset - 50) : state.databaseOffset)
    } catch (error) {
      set({ notice: { type: 'error', text: error.isAxiosError ? errorMessage(error) : error.message } })
    } finally {
      set({ isDatabaseBusy: false })
    }
  },
  newBoard: () => set((state) => isBoardBusy(state) ? state : { activeBoardId: null, draftEpoch: state.draftEpoch + 1, topic: '', ideas: [], positions: {}, selectedIds: [], notice: null }),
  retryAutosave: (id) => set((state) => ({ history: state.history.map((board) => board.id === id && !board.syncConflict
    ? { ...board, autosaveRetry: (board.autosaveRetry ?? 0) + 1, syncError: '' } : board) })),
  notice: null,
  dismissNotice: () => set({ notice: null }),
  openBoard: (id) => set((state) => {
    if (isEditingLocked(state) || id === state.activeBoardId) return state
    const board = state.history.find((entry) => entry.id === id)
    if (!board) return state
    return {
      activeBoardId: board.id,
      topic: board.topic,
      ideas: board.ideas,
      positions: board.positions,
      selectedIds: [],
    }
  }),
  moveCard: (id, position) => set((state) => {
    if (isEditingLocked(state) || !Number.isFinite(position.x) || !Number.isFinite(position.y)) return state
    if (id !== 'topic' && !state.ideas.some((idea) => idea.id === id)) return {}
    const next = { x: Math.max(24, position.x), y: Math.max(24, position.y) }
    const current = state.positions[id]
    if (current?.x === next.x && current.y === next.y) return state
    return updateBoard(state, { positions: { ...state.positions, [id]: next } })
  }),
  resetPositions: () => set((state) => isEditingLocked(state) ? state : updateBoard(state, { positions: {} })),
  updateIdea: (id, changes, boardId) => {
    const state = get()
    if (isEditingLocked(state) || state.activeBoardId === null || state.activeBoardId !== boardId || !state.ideas.some((idea) => idea.id === id)) return false
    const cleaned = cleanCardEdit(changes)
    const original = state.ideas.find((idea) => idea.id === id)
    if (original.title === cleaned.title && original.description === cleaned.description && JSON.stringify(original.tags) === JSON.stringify(cleaned.tags)) return true
    const affected = affectedCardIds(state.ideas, id)
    const ideas = state.ideas.map((idea) => {
      if (!affected.has(idea.id)) return idea
      const updated = { ...idea, ...(idea.id === id ? cleaned : {}) }
      delete updated.combination_review
      return updated
    })
    set({ ...updateBoard(state, { ideas }), notice: { type: 'success', text: '카드를 수정했습니다.' } })
    return true
  },
  deleteIdea: (id, boardId, confirmedIds) => {
    const state = get()
    if (isEditingLocked(state) || state.activeBoardId === null || state.activeBoardId !== boardId) return false
    const affected = affectedCardIds(state.ideas, id)
    // Never delete cards that were not in the confirmation preview.
    if (!affected.size || !Array.isArray(confirmedIds) || confirmedIds.length !== affected.size || new Set(confirmedIds).size !== affected.size || confirmedIds.some((key) => !affected.has(key))) return false
    const ideas = state.ideas.filter((idea) => !affected.has(idea.id))
    const positions = Object.fromEntries(Object.entries(state.positions).filter(([key]) => !affected.has(key)))
    set({ ...updateBoard(state, { ideas, positions }), selectedIds: state.selectedIds.filter((key) => !affected.has(key)),
      notice: { type: 'success', text: `${affected.size}개의 카드를 삭제했습니다.` } })
    return true
  },
  toggleIdea: (id) => set((state) => {
    if (isEditingLocked(state)) return state
    if (state.selectedIds.includes(id)) {
      return { selectedIds: state.selectedIds.filter((value) => value !== id) }
    }
    return { selectedIds: [...state.selectedIds, id] }
  }),
  clearSelection: () => set((state) => state.isCombining || state.isRestoring ? state : { selectedIds: [] }),
  exportBoard: async () => {
    const state = get()
    if (isBoardBusy(state) || state.activeBoardId === null) return
    set({ isExporting: true, notice: null })
    try {
      const board = await requestBoardExport(toBoardDocument(state))
      downloadBoardFile(board)
    } catch (error) {
      set({ notice: { type: 'error', text: error.isAxiosError ? errorMessage(error) : error.message } })
    } finally {
      set({ isExporting: false })
    }
  },
  restoreBoard: async (file) => {
    if (isBoardBusy(get())) return
    set({ isRestoring: true, notice: null })
    try {
      const board = await requestBoardValidation(await readBoardFile(file))
      set((state) => ({
        ...activateNewBoard(state, fromBoardDocument(board)),
        notice: { type: 'success', text: '보드 파일을 불러왔습니다.' },
      }))
    } catch (error) {
      set({ notice: { type: 'error', text: error.isAxiosError ? errorMessage(error) : error.message } })
    } finally {
      set({ isRestoring: false })
    }
  },
  generateIdeas: async (params) => {
    if (isEditingLocked(get())) return
    if (!Number.isInteger(params.count) || params.count < 1 || params.count > 10 || !params.keyword?.trim()) {
      set({ notice: { type: 'error', text: '주제와 생성 개수(1~10)를 확인해 주세요.' } })
      return
    }
    set({ isGenerating: true, notice: null })
    try {
      const result = await requestIdeas(params)
      if (!Array.isArray(result?.ideas) || !result.ideas.length) throw new Error('INVALID_RESPONSE')
      set((state) => activateNewBoard(state, {
        topic: params.keyword.trim(),
        ideas: normalize(result.ideas),
        positions: {},
      }))
    } catch (error) {
      set({ notice: { type: 'error', text: error.message === 'INVALID_RESPONSE' ? '아이디어를 불러오지 못했습니다.' : errorMessage(error) } })
    } finally {
      set({ isGenerating: false })
    }
  },
  combineIdeas: async (direction, sourceIds, conditions) => {
    const state = get()
    const chosen = sourceIds ?? state.selectedIds
    if (chosen.length < 2 || isEditingLocked(state)) return
    const parents = chosen.map((id) => state.ideas.find((idea) => idea.id === id))
    if (parents.some((idea) => !idea)) return
    const ids = [...chosen]
    set({ isCombining: true, notice: null })
    try {
      const result = await requestCombination(parents, direction, conditions)
      if (!Array.isArray(result?.ideas) || !result.ideas.length) throw new Error('INVALID_RESPONSE')
      const added = normalize(result.ideas.map((idea) => ({
        ...idea,
        parentIds: idea.parent_ids?.length ? idea.parent_ids : ids,
      })))
      set((current) => ({
        ...updateBoard(current, { ideas: [...current.ideas, ...added] }),
        selectedIds: [],
        notice: { type: 'success', text: '결합한 아이디어를 추가했습니다.' },
      }))
      return added[0].id
    } catch (error) {
      set({ notice: { type: 'error', text: error.message === 'INVALID_RESPONSE' ? '조합 결과를 불러오지 못했습니다.' : errorMessage(error) } })
    } finally {
      set({ isCombining: false })
    }
  },
}))

if (typeof window !== 'undefined') {
  let saveTimer

  const saveHistory = () => {
    clearTimeout(saveTimer)
    saveTimer = undefined
    const { history, activeBoardId, historySaveFailed } = useIdeaStore.getState()
    let failed = false
    try {
      window.localStorage.setItem(historyKey, JSON.stringify({ history, activeBoardId }))
    } catch {
      failed = true
    }
    if (failed !== historySaveFailed) useIdeaStore.setState({ historySaveFailed: failed })
  }

  useIdeaStore.subscribe((state, previous) => {
    if (state.history === previous.history && state.activeBoardId === previous.activeBoardId) return
    if (state.activeBoardId === previous.activeBoardId && state.ideas === previous.ideas) {
      clearTimeout(saveTimer)
      saveTimer = setTimeout(saveHistory, 200)
    } else {
      saveHistory()
    }
  })
  window.addEventListener('pagehide', () => {
    if (saveTimer !== undefined) saveHistory()
  })
}
