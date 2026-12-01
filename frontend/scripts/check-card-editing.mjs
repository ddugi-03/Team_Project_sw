import assert from 'node:assert/strict'
import { createServer } from 'vite'

const server = await createServer({ server: { middlewareMode: true, ws: false, watch: null }, appType: 'custom' })
try {
  const { useIdeaStore: store } = await server.ssrLoadModule('/src/store/useideastore.js')
  const { affectedCardIds } = await server.ssrLoadModule('/src/utils/cardEditing.js')
  const { toBoardDocument, fromBoardDocument } = await server.ssrLoadModule('/src/utils/boardDocument.js')
  const { restoreTopicHistory } = await server.ssrLoadModule('/src/utils/topicHistory.js')
  const { createBoardAutosaver } = await server.ssrLoadModule('/src/services/boardAutosave.js')
  const make = (id, parents = []) => ({ id, title: id, description: `${id}의 설명입니다.`, tags: ['태그'],
    parentIds: parents.length ? parents : undefined,
    ...(parents.length ? { combination_review: { evaluated_by: 'ai', source_usage: parents.map(source_id => ({ source_id, used_element: '요소', evidence: '설명' })) } } : {}) })
  const ideas = [make('a'), make('b'), make('c', ['a', 'b']), make('d', ['c', 'b']), make('x'), make('y', ['x', 'b'])]
  const positions = Object.fromEntries(['topic', ...ideas.map(idea => idea.id)].map((id, index) => [id, { x: index * 30, y: 40 }]))
  const history = [{ id: 1, topic: '편집 검사', ideas, positions, localRevision: 1, savedLocalRevision: 1, serverId: 'saved-board', serverRevision: 1 },
    { id: 2, topic: '다른 보드', ideas: [make('other')], positions: {}, localRevision: 1 }]
  store.setState({ activeBoardId: 1, topic: history[0].topic, ideas, positions, history, selectedIds: ['a', 'd', 'x'] })
  assert.deepEqual([...affectedCardIds(ideas, 'a')], ['a', 'c', 'd'])
  assert.equal(store.getState().updateIdea('a', { title: ' 새 제목 ', description: ' 수정한 설명입니다. ', tags: ['태그', '태그', '새 태그'] }, 1), true)
  let state = store.getState()
  assert.equal(state.ideas[0].title, '새 제목')
  assert.deepEqual(state.ideas[0].tags, ['태그', '새 태그'])
  assert.equal(state.ideas.find(idea => idea.id === 'c').description, 'c의 설명입니다.')
  assert.equal(state.ideas.find(idea => idea.id === 'c').combination_review, undefined)
  assert.equal(state.ideas.find(idea => idea.id === 'd').combination_review, undefined)
  assert.ok(state.ideas.find(idea => idea.id === 'y').combination_review)
  assert.deepEqual(state.positions, positions)
  assert.equal(state.history[0].localRevision, 2)
  assert.equal(state.history[1], history[1])
  assert.equal(store.getState().updateIdea('a', { title: '다른 보드', description: '설명', tags: [] }, 2), false)
  assert.throws(() => store.getState().updateIdea('a', { title: ' ', description: '설명', tags: [] }, 1))
  store.setState({ isCombining: true })
  assert.equal(store.getState().deleteIdea('a', 1, ['a', 'c', 'd']), false)
  store.setState({ isCombining: false })
  assert.equal(store.getState().deleteIdea('a', 1, ['a']), false)
  assert.equal(store.getState().deleteIdea('a', 1, ['a', 'c', 'd', 'd']), false)
  assert.equal(store.getState().deleteIdea('a', 1, ['a', 'c', 'd']), true)
  state = store.getState()
  assert.deepEqual(state.ideas.map(idea => idea.id), ['b', 'x', 'y'])
  assert.deepEqual(state.selectedIds, ['x'])
  assert.deepEqual(Object.keys(state.positions), ['topic', 'b', 'x', 'y'])
  assert.deepEqual(state.ideas.find(idea => idea.id === 'y').parentIds, ['x', 'b'])
  const restored = restoreTopicHistory(JSON.stringify({ history: state.history, activeBoardId: 1 }))
  assert.equal(restored.historyLoadFailed, false)
  assert.equal(restored.ideas.length, 3)
  assert.deepEqual(fromBoardDocument(toBoardDocument(state)).ideas.map(idea => idea.id), ['b', 'x', 'y'])
  for (const id of ['b', 'x']) {
    store.getState().deleteIdea(id, 1, [...affectedCardIds(store.getState().ideas, id)])
  }
  assert.deepEqual(store.getState().ideas, [])
  const saves = []
  const previousLoad = store.getState().loadDatabaseBoards
  store.setState({ loadDatabaseBoards: async () => {} })
  const autosaver = createBoardAutosaver(store, { delay: 10000, save: async (document, key) => {
    saves.push({ document, key }); return { id: key, revision: 2 }
  } })
  await autosaver.flush(1)
  autosaver.dispose()
  store.setState({ loadDatabaseBoards: previousLoad })
  assert.equal(saves.length, 1)
  assert.equal(saves[0].key, 'saved-board')
  assert.deepEqual(saves[0].document.ideas, [])
  assert.deepEqual(saves[0].document.positions, { topic: positions.topic })
  console.log('PASS: 카드 편집, 태그 검증, 원본·자손 평가 무효화, 삭제 대상 확인, 자손·선택·위치 정리, 기록 복원, 마지막 카드 삭제 저장')
} finally { await server.close() }
