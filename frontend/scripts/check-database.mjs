import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve, sep } from 'node:path'
import { fileURLToPath } from 'node:url'
import axios from 'axios'
import { createServer } from 'vite'

// Real on-disk SQLite and FastAPI across independent Python processes; model calls alone are replaced.
const temporary = mkdtempSync(join(tmpdir(), 'idea-note-db-'))
const bridge = fileURLToPath(new URL('../../backend/tests/frontend_bridge.py', import.meta.url))
const originalAdapter = axios.defaults.adapter
const oldDatabase = process.env.BOARD_DB_PATH
process.env.BOARD_DB_PATH = join(temporary, 'boards.sqlite3')
let failDatabase = false
let holdList = false
let releaseList
axios.defaults.adapter = async (config) => {
  if (failDatabase && config.url.startsWith('/api/v1/boards')) throw new axios.AxiosError('offline', 'ERR_NETWORK', config)
  if (holdList && config.method === 'get' && config.url === '/api/v1/boards') {
    holdList = false
    return new Promise((resolve) => { releaseList = (data) => resolve({ data, status: 200, statusText: '', headers: {}, config }) })
  }
  const query = new URLSearchParams(config.params).toString()
  const result = JSON.parse(execFileSync(process.env.PYTHON || 'python', ['-X', 'utf8', bridge], {
    input: JSON.stringify({ headers: config.headers.get('X-Client-Board-ID') ? { 'X-Client-Board-ID': config.headers.get('X-Client-Board-ID') } : {}, method: config.method, url: config.url + (query ? `?${query}` : ''), body: config.data ? JSON.parse(config.data) : undefined }),
    encoding: 'utf8',
  }))
  const response = { ...result, statusText: '', headers: {}, config }
  if (!config.validateStatus(response.status)) throw new axios.AxiosError('Request failed', 'ERR_BAD_REQUEST', config, undefined, response)
  return response
}
const saved = new Map()
globalThis.window = Object.assign(new EventTarget(), { localStorage: {
  getItem: (key) => saved.get(key) ?? null, setItem: (key, value) => saved.set(key, value),
} })
const server = await createServer({ server: { middlewareMode: true, ws: false, watch: null }, appType: 'custom' })
try {
  const { useIdeaStore: store } = await server.ssrLoadModule('/src/store/useideastore.js')
  await store.getState().generateIdeas({ keyword: 'DB 저장 검증', count: 2 })
  const [first, second] = store.getState().ideas
  store.getState().toggleIdea(first.id); store.getState().toggleIdea(second.id)
  await store.getState().combineIdeas()
  store.getState().moveCard(first.id, { x: 120, y: 240 })
  const original = structuredClone({ ideas: store.getState().ideas, positions: store.getState().positions })
  const id = await store.getState().saveDatabaseBoard()
  assert.equal(typeof id, 'string')
  assert.equal(store.getState().databaseTotal, 1)
  store.getState().moveCard(first.id, { x: 300, y: 400 })
  await store.getState().saveDatabaseBoard()
  assert.equal(store.getState().databaseTotal, 1)
  assert.equal(store.getState().history[0].serverRevision, 2)
  window.dispatchEvent(new Event('pagehide'))
  const { useIdeaStore: reloaded } = await server.ssrLoadModule('/src/store/useideastore.js?database-reload')
  assert.equal(reloaded.getState().history[0].serverId, id)
  await reloaded.getState().saveDatabaseBoard()
  assert.equal(reloaded.getState().history[0].serverRevision, 3)
  await reloaded.getState().openDatabaseBoard(id)
  assert.deepEqual(reloaded.getState().ideas.map((idea) => idea.id), original.ideas.map((idea) => idea.id))
  assert.deepEqual(reloaded.getState().ideas.at(-1).parentIds, [first.id, second.id])
  assert.deepEqual(reloaded.getState().positions[first.id], { x: 300, y: 400 })

  const { requestSavedBoard, requestSaveBoard } = await server.ssrLoadModule('/src/services/api.js')
  const remote = await requestSavedBoard(id)
  await requestSaveBoard(remote.document, id, remote.revision)
  const snapshot = reloaded.getState()
  await reloaded.getState().saveDatabaseBoard()
  assert.equal(reloaded.getState().notice.type, 'error')
  assert.match(reloaded.getState().notice.text, /다른 창/)
  for (const key of ['ideas','positions','activeBoardId','selectedIds']) assert.strictEqual(reloaded.getState()[key], snapshot[key])
  const copyId = await reloaded.getState().saveDatabaseBoard({ asNew: true })
  assert.notEqual(copyId, id)
  assert.equal(reloaded.getState().databaseTotal, 2)
  await reloaded.getState().deleteDatabaseBoard(id, 3)
  assert.equal(reloaded.getState().notice.type, 'error')
  assert.equal(reloaded.getState().databaseTotal, 2)
  await reloaded.getState().deleteDatabaseBoard(id, 4)
  assert.equal(reloaded.getState().databaseTotal, 1)
  const current = reloaded.getState()
  await reloaded.getState().deleteDatabaseBoard(copyId, 1)
  assert.strictEqual(reloaded.getState().ideas, current.ideas)
  assert.strictEqual(reloaded.getState().positions, current.positions)
  assert.equal(reloaded.getState().databaseTotal, 0)
  assert.equal(reloaded.getState().history.find((board) => board.id === current.activeBoardId).serverId, undefined)
  await reloaded.getState().openDatabaseBoard(id)
  assert.strictEqual(reloaded.getState().ideas, current.ideas)
  assert.equal(reloaded.getState().notice.type, 'error')

  failDatabase = true
  await reloaded.getState().saveDatabaseBoard()
  assert.strictEqual(reloaded.getState().ideas, current.ideas)
  assert.equal(reloaded.getState().notice.type, 'error')
  failDatabase = false
  holdList = true
  const oldList = reloaded.getState().loadDatabaseBoards()
  await reloaded.getState().loadDatabaseBoards()
  releaseList({ items: [{ id: 'stale', revision: 1 }], total: 99 })
  await oldList
  assert.equal(reloaded.getState().databaseTotal, 0)
  const { createBoardAutosaver } = await server.ssrLoadModule('/src/services/boardAutosave.js')
  const autosaver = createBoardAutosaver(reloaded, { delay: 10000 })
  try {
    reloaded.getState().newBoard()
    assert.equal(reloaded.getState().activeBoardId, null)
    await reloaded.getState().generateIdeas({ keyword: '새 브레인스토밍 자동 저장', count: 2 })
    const sessionId = reloaded.getState().activeBoardId
    await autosaver.flush(sessionId)
    const savedSession = reloaded.getState().history.find((entry) => entry.id === sessionId)
    assert.ok(savedSession.serverId)
    assert.equal(savedSession.savedLocalRevision, savedSession.localRevision)
    const cardId = reloaded.getState().ideas[0].id
    reloaded.getState().moveCard(cardId, { x: 360, y: 240 })
    reloaded.getState().newBoard()
    await autosaver.flush(sessionId)
    assert.equal(reloaded.getState().activeBoardId, null)
    await reloaded.getState().openDatabaseBoard(savedSession.serverId)
    assert.equal(reloaded.getState().activeBoardId, sessionId)
    assert.deepEqual(reloaded.getState().positions[cardId], { x: 360, y: 240 })
    const { requestSavedBoard } = await server.ssrLoadModule('/src/services/api.js')
    assert.equal(reloaded.getState().updateIdea(cardId, { title: '직접 편집한 제목', description: '직접 수정한 설명입니다.', tags: ['수정'] }, sessionId), true)
    await autosaver.flush(sessionId)
    let persisted = await requestSavedBoard(savedSession.serverId)
    assert.equal(persisted.document.ideas.find((idea) => idea.id === cardId).title, '직접 편집한 제목')
    assert.equal(reloaded.getState().deleteIdea(cardId, sessionId, [cardId]), true)
    await autosaver.flush(sessionId)
    persisted = await requestSavedBoard(savedSession.serverId)
    assert.equal(persisted.document.ideas.some((idea) => idea.id === cardId), false)
    const lastId = reloaded.getState().ideas[0].id
    assert.equal(reloaded.getState().deleteIdea(lastId, sessionId, [lastId]), true)
    await autosaver.flush(sessionId)
    persisted = await requestSavedBoard(savedSession.serverId)
    assert.deepEqual(persisted.document.ideas, [])
    reloaded.getState().newBoard()
    await reloaded.getState().openDatabaseBoard(savedSession.serverId)
    assert.deepEqual(reloaded.getState().ideas, [])
  } finally { autosaver.dispose() }
  console.log('PASS: 실제 SQLite 생성·수정·새로고침·복원·삭제, 부모·위치 보존, 오래된 수정/삭제 거절, 실패 시 작업 유지, 늦은 목록 무시')
} finally {
  delete globalThis.window
  axios.defaults.adapter = originalAdapter
  if (oldDatabase === undefined) delete process.env.BOARD_DB_PATH
  else process.env.BOARD_DB_PATH = oldDatabase
  await server.close()
  const absolute = resolve(temporary)
  assert.ok(absolute.startsWith(resolve(tmpdir()) + sep) && absolute.includes('idea-note-db-'))
  rmSync(absolute, { recursive: true, force: true })
}
