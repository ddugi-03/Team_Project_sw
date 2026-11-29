import assert from 'node:assert/strict'
import { createElement } from 'react'
import { renderToString } from 'react-dom/server'
import { createServer } from 'vite'
import axios from 'axios'
import { restoreTopicHistory } from '../src/utils/topicHistory.js'

const good = {
  id: 2, topic: '복원 주제', createdAt: '2026-11-29T01:00:00.000Z',
  ideas: [
    { id: 'a', title: 'A', description: '설명 A', tags: [], parentIds: undefined },
    { id: 'b', title: 'B', description: '설명 B', tags: [], parent_ids: [] },
    { id: 'c', title: 'C', description: '조합', tags: [], parentIds: ['a', 'b'], parent_ids: ['a', 'b'] },
  ],
  positions: { a: { x: 100, y: 200 } },
}
const restored = restoreTopicHistory(JSON.stringify({ history: [good], activeBoardId: 2 }))
assert.equal(restored.historyLoadFailed, false)
assert.equal(restored.activeBoardId, 2)
assert.deepEqual(restored.ideas.at(-1).parentIds, ['a', 'b'])
assert.deepEqual(restored.positions, good.positions)
assert.equal(restoreTopicHistory(null).historyLoadFailed, undefined)
for (const raw of ['{', 'null', '{}', '{"history":{}}']) {
  assert.equal(restoreTopicHistory(raw).historyLoadFailed, true)
}
for (const damage of [
  board => { board.ideas = {} },
  board => { board.ideas[0] = null },
  board => { board.ideas[0].tags = {} },
  board => { board.ideas[0].id = 'b' },
  board => { board.ideas[2].parentIds = 'a' },
  board => { board.ideas[2].parentIds = ['a', 'missing'] },
  board => { board.ideas[2].parentIds = ['a', 'b', 'b']; board.ideas[2].parent_ids = ['a', 'b', 'b'] },
  board => { board.ideas[0].parentIds = ['c'] },
  board => { board.positions.a.x = '100' },
  board => { board.positions.a.y = -1 },
  board => { board.positions.unknown = { x: 1, y: 2 } },
  board => { board.createdAt = {} },
]) {
  const bad = structuredClone(good)
  bad.id = 1
  damage(bad)
  const result = restoreTopicHistory(JSON.stringify({ history: [bad, good], activeBoardId: 1 }))
  assert.equal(result.historyLoadFailed, true)
  assert.equal(result.history.length, 1)
  assert.equal(result.activeBoardId, 2)
}
const duplicate = restoreTopicHistory(JSON.stringify({ history: [good, good], activeBoardId: 2 }))
assert.equal(duplicate.history.length, 1)
assert.equal(duplicate.historyLoadFailed, true)

const brokenHistory = {
  activeBoardId: 1,
  history: [{ id: 1, topic: '이전 주제', createdAt: new Date().toISOString(), ideas: {}, positions: {} }],
}
const stored = new Map([['idea-note:topic-history:v1', JSON.stringify(brokenHistory)]])
globalThis.window = Object.assign(new EventTarget(), {
  localStorage: { getItem: key => stored.get(key) ?? null, setItem: (key, value) => stored.set(key, value) },
})
const server = await createServer({ server: { middlewareMode: true, ws: false, watch: null }, appType: 'custom' })
const originalAdapter = axios.defaults.adapter
axios.defaults.adapter = async config => ({
  data: { ideas: [{ id: 'new', title: '새 카드', description: '설명', tags: [] }] },
  status: 200, statusText: 'OK', headers: {}, config,
})
try {
  const { default: App } = await server.ssrLoadModule('/src/App.jsx')
  assert.doesNotThrow(() => renderToString(createElement(App)), '손상된 저장 기록으로 화면 전체가 중단되면 안 됩니다.')
  assert.ok(renderToString(createElement(App)).includes('일부 저장 기록을 불러오지 못했습니다.'))
  assert.equal(stored.get('idea-note:topic-history:v1'), JSON.stringify(brokenHistory), '읽기만으로 원본 저장 기록을 덮어쓰지 않아야 합니다.')
  const { useIdeaStore: store } = await server.ssrLoadModule('/src/store/useideastore.js')
  store.setState({ history: restored.history, activeBoardId: restored.activeBoardId,
    topic: restored.topic, ideas: restored.ideas, positions: restored.positions })
  window.localStorage.setItem = () => { throw new Error('QuotaExceededError') }
  await store.getState().generateIdeas({ keyword: '새 주제', count: 1 })
  assert.equal(store.getState().historySaveFailed, true)
  assert.equal(store.getState().ideas.length, 1)
  assert.equal(store.getState().isGenerating, false)
  window.localStorage.setItem = (key, value) => stored.set(key, value)
  await store.getState().generateIdeas({ keyword: '다음 주제', count: 1 })
  assert.equal(store.getState().historySaveFailed, false)
  assert.equal(new Set(store.getState().history.map(board => board.id)).size, 3)
  assert.equal(store.getState().history.find(board => board.id === 2).topic, good.topic)
  console.log('PASS: 손상 기록 복구, 정상 보드·관계 유지, 중복 ID 방지, 저장 실패 안내 및 복구')
} finally {
  axios.defaults.adapter = originalAdapter
  await server.close()
  delete globalThis.window
}
