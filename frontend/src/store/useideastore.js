import { create } from 'zustand'
import { requestIdeas, requestCombination } from '../services/api'

const historyKey = 'idea-note:topic-history:v1'

function loadHistory() {
  if (typeof window === 'undefined') return {}
  try {
    const saved = JSON.parse(window.localStorage.getItem(historyKey))
    if (!Array.isArray(saved?.history)) return {}
    const active = saved.history.find((board) => board.id === saved.activeBoardId)
    return {
      history: saved.history,
      activeBoardId: active?.id ?? null,
      topic: active?.topic ?? '',
      ideas: active?.ideas ?? [],
      positions: active?.positions ?? {},
    }
  } catch {
    return {}
  }
}

function updateBoard(state, changes) {
  return {
    ...changes,
    history: state.history.map((board) => (
      board.id === state.activeBoardId ? { ...board, ...changes } : board
    )),
  }
}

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
  historySaveFailed: false,
  ...loadHistory(),
  isGenerating: false,
  isCombining: false,
  notice: null,
  dismissNotice: () => set({ notice: null }),
  openBoard: (id) => set((state) => {
    if (state.isGenerating || state.isCombining || id === state.activeBoardId) return state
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
    if (state.isGenerating || state.isCombining || !Number.isFinite(position.x) || !Number.isFinite(position.y)) return {}
    if (id !== 'topic' && !state.ideas.some((idea) => idea.id === id)) return {}
    const next = { x: Math.max(24, position.x), y: Math.max(24, position.y) }
    const current = state.positions[id]
    if (current?.x === next.x && current.y === next.y) return state
    return updateBoard(state, { positions: { ...state.positions, [id]: next } })
  }),
  resetPositions: () => set((state) => state.isGenerating || state.isCombining ? state : updateBoard(state, { positions: {} })),
  toggleIdea: (id) => set((state) => {
    if (state.isGenerating || state.isCombining) return {}
    if (state.selectedIds.includes(id)) {
      return { selectedIds: state.selectedIds.filter((value) => value !== id) }
    }
    return { selectedIds: [...state.selectedIds, id] }
  }),
  clearSelection: () => set((state) => state.isCombining ? {} : { selectedIds: [] }),
  generateIdeas: async (params) => {
    if (get().isGenerating || get().isCombining) return
    if (!Number.isInteger(params.count) || params.count < 1 || params.count > 10 || !params.keyword?.trim()) {
      set({ notice: { type: 'error', text: '주제와 생성 개수(1~10)를 확인해 주세요.' } })
      return
    }
    set({ isGenerating: true, notice: null })
    try {
      const result = await requestIdeas(params)
      if (!Array.isArray(result?.ideas) || !result.ideas.length) throw new Error('INVALID_RESPONSE')
      set((state) => {
        const board = {
          id: state.history.length + 1,
          topic: params.keyword.trim(),
          createdAt: new Date().toISOString(),
          ideas: normalize(result.ideas),
          positions: {},
        }
        return {
          activeBoardId: board.id,
          history: [board, ...state.history],
          topic: board.topic,
          ideas: board.ideas,
          positions: board.positions,
          selectedIds: [],
        }
      })
    } catch (error) {
      set({ notice: { type: 'error', text: error.message === 'INVALID_RESPONSE' ? '아이디어를 불러오지 못했습니다.' : errorMessage(error) } })
    } finally {
      set({ isGenerating: false })
    }
  },
  combineIdeas: async (direction) => {
    const state = get()
    if (state.selectedIds.length < 2 || state.isCombining || state.isGenerating) return
    const parents = state.selectedIds.map((id) => state.ideas.find((idea) => idea.id === id))
    if (parents.some((idea) => !idea)) return
    const ids = [...state.selectedIds]
    set({ isCombining: true, notice: null })
    try {
      const result = await requestCombination(parents, direction)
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
