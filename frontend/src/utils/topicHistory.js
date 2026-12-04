const object = value => value !== null && typeof value === 'object' && !Array.isArray(value)
const nonempty = value => typeof value === 'string' && value.trim().length > 0
const boardId = value => (Number.isSafeInteger(value) && value > 0) || nonempty(value)

function validBoard(board) {
  if (!object(board) || !boardId(board.id) || typeof board.topic !== 'string'
    || !Array.isArray(board.ideas) || !object(board.positions)) return false
  if (board.createdAt != null && (typeof board.createdAt !== 'string'
    || !Number.isFinite(Date.parse(board.createdAt)))) return false
  const ids = new Set()
  for (const idea of board.ideas) {
    if (!object(idea) || !nonempty(idea.id) || idea.id === 'topic' || ids.has(idea.id)
      || !nonempty(idea.title) || typeof idea.description !== 'string'
      || !Array.isArray(idea.tags) || !idea.tags.every(tag => typeof tag === 'string')) return false
    ids.add(idea.id)
  }
  const children = new Map([...ids].map(id => [id, []]))
  const degrees = new Map()
  for (const idea of board.ideas) {
    // Both spellings exist in current normalized API responses. Never ignore a conflicting alias.
    const parents = idea.parentIds ?? idea.parent_ids ?? []
    if (!Array.isArray(parents) || !parents.every(id => ids.has(id) && id !== idea.id)
      || new Set(parents).size !== parents.length) return false
    if (idea.parentIds != null && idea.parent_ids != null
      && (!Array.isArray(idea.parent_ids) || JSON.stringify(idea.parentIds) !== JSON.stringify(idea.parent_ids))) return false
    degrees.set(idea.id, parents.length)
    parents.forEach(id => children.get(id).push(idea.id))
  }
  const queue = [...ids].filter(id => degrees.get(id) === 0)
  for (let i = 0; i < queue.length; i++) {
    for (const child of children.get(queue[i])) {
      degrees.set(child, degrees.get(child) - 1)
      if (degrees.get(child) === 0) queue.push(child)
    }
  }
  if (queue.length !== ids.size) return false
  return Object.entries(board.positions).every(([id, position]) =>
    (id === 'topic' || ids.has(id)) && object(position)
    && Number.isFinite(position.x) && position.x >= 0
    && Number.isFinite(position.y) && position.y >= 0)
}

export function restoreTopicHistory(raw) {
  if (raw === null) return {}
  try {
    const saved = JSON.parse(raw)
    if (!object(saved) || !Array.isArray(saved.history)) return { historyLoadFailed: true }
    const seen = new Set()
    const history = saved.history.filter(board => {
      if (!validBoard(board) || seen.has(board.id)) return false
      seen.add(board.id)
      return true
    }).map(board => {
      const localRevision = Number.isSafeInteger(board.localRevision) && board.localRevision > 0 ? board.localRevision : 1
      const savedLocalRevision = Number.isSafeInteger(board.savedLocalRevision) && board.savedLocalRevision >= 0 && board.savedLocalRevision <= localRevision ? board.savedLocalRevision : 0
      return { ...board, localRevision, savedLocalRevision, autoSaving: false }
    })
    const active = history.find(board => board.id === saved.activeBoardId) ?? history[0]
    return {
      history,
      activeBoardId: active?.id ?? null,
      topic: active?.topic ?? '',
      ideas: active?.ideas ?? [],
      positions: active?.positions ?? {},
      historyLoadFailed: history.length !== saved.history.length,
    }
  } catch {
    return { historyLoadFailed: true }
  }
}
