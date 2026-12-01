import assert from 'node:assert/strict'
import { createStore } from 'zustand/vanilla'
import { createServer } from 'vite'

const server = await createServer({ server: { middlewareMode: true, ws: false, watch: null }, appType: 'custom' })
const board = () => ({ id: 1, topic: '자동 보관', localRevision: 1, savedLocalRevision: 0,
  ideas: [{ id: 'a', title: '카드', description: '설명', tags: [] }], positions: {} })
const makeStore = () => createStore(() => ({ activeBoardId: null, history: [board()], isDatabaseBusy: false,
  loadDatabaseBoards: async () => {} }))
try {
  const { createBoardAutosaver } = await server.ssrLoadModule('/src/services/boardAutosave.js')
  const store = makeStore()
  const calls = []
  let release
  let simultaneous = 0
  let maximum = 0
  const autosave = createBoardAutosaver(store, { delay: 10000, save: async (...args) => {
    calls.push(args); simultaneous++; maximum = Math.max(maximum, simultaneous)
    if (calls.length === 1) await new Promise((resolve) => { release = resolve })
    simultaneous--
    return { id: 'record', revision: calls.length }
  } })
  const first = autosave.flush(1)
  assert.equal(typeof release, 'function')
  store.setState((state) => ({ activeBoardId: null, history: state.history.map((entry) => ({ ...entry, localRevision: 2, positions: { a: { x: 12, y: 34 } } })) }))
  const next = autosave.flush(1)
  release()
  await first; await next
  assert.equal(maximum, 1)
  assert.equal(calls.length, 2)
  assert.equal(calls[1][1], 'record')
  assert.equal(calls[1][2], 1)
  assert.deepEqual(calls[1][0].positions, { a: { x: 12, y: 34 } })
  assert.equal(store.getState().activeBoardId, null)
  assert.equal(store.getState().history[0].savedLocalRevision, 2)
  autosave.dispose()

  const failed = makeStore()
  const keys = []
  let attempt = 0
  const retry = createBoardAutosaver(failed, { delay: 10000, save: async (...args) => {
    keys.push(args[3]); if (++attempt === 1) throw new Error('offline')
    return { id: 'recovered', revision: 1 }
  } })
  await retry.flush(1)
  assert.equal(failed.getState().history[0].ideas.length, 1)
  assert.ok(failed.getState().history[0].syncError)
  await retry.flush(1)
  assert.equal(keys[0], keys[1])
  assert.ok(keys[0])
  assert.equal(failed.getState().history[0].syncError, '')
  retry.dispose()

  const conflicting = makeStore()
  let conflictCalls = 0
  const conflict = createBoardAutosaver(conflicting, { delay: 10000, save: async () => {
    conflictCalls++; throw { response: { status: 409 } }
  } })
  await conflict.flush(1)
  conflicting.setState((state) => ({ history: state.history.map((entry) => ({ ...entry, localRevision: 2 })) }))
  await conflict.flush(1)
  assert.equal(conflictCalls, 1)
  assert.equal(conflicting.getState().history[0].syncConflict, true)
  assert.equal(conflicting.getState().history[0].savedLocalRevision, 0)
  conflict.dispose()

  const disposed = makeStore()
  let finish, signal
  const pending = createBoardAutosaver(disposed, { delay: 10000, save: async (...args) => {
    signal = args[4]; await new Promise((resolve) => { finish = resolve }); return { id: 'late', revision: 1 }
  } })
  const operation = pending.flush(1)
  pending.dispose(); assert.equal(signal.aborted, true); finish(); await operation
  assert.equal(disposed.getState().history[0].serverId, undefined)
  console.log('PASS: 자동 저장 직렬화, 저장 중 수정 보존, 이전 보드 응답 격리, 동일 생성 키 재시도, 충돌 중단, 종료 후 늦은 응답 무시')
} finally {
  await server.close()
}
