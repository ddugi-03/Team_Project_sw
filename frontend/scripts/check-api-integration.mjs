import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { readFile } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import axios from 'axios'
import { createServer } from 'vite'

// Axios 직렬화 결과를 실제 FastAPI 요청 검증/라우터에 전달합니다. AI 추론만 대체합니다.
const originalAdapter = axios.defaults.adapter
const bridge = fileURLToPath(new URL('../../backend/tests/frontend_bridge.py', import.meta.url))
axios.defaults.adapter = async (config) => {
  const response = JSON.parse(execFileSync(process.env.PYTHON || 'python', ['-X', 'utf8', bridge], {
    input: JSON.stringify({ url: config.url, body: JSON.parse(config.data) }),
    encoding: 'utf8',
  }))
  const result = { ...response, statusText: '', headers: {}, config }
  if (!config.validateStatus(result.status)) {
    throw new axios.AxiosError('Request failed', 'ERR_BAD_REQUEST', config, undefined, result)
  }
  return result
}
const server = await createServer({ server: { middlewareMode: true, ws: false, watch: null }, appType: 'custom' })
try {
  const { useIdeaStore: store } = await server.ssrLoadModule('/src/store/useideastore.js')
  await store.getState().generateIdeas({ keyword: '학습', count: 2 })
  assert.equal(store.getState().ideas.length, 2)
  assert.ok(store.getState().ideas.every((idea) => idea.parentIds === undefined))
  const [first, second] = store.getState().ideas
  store.getState().toggleIdea(first.id)
  store.getState().toggleIdea(second.id)
  await store.getState().combineIdeas()
  assert.equal(store.getState().ideas.length, 4)
  const combined = store.getState().ideas.at(-1)
  assert.deepEqual(combined.parentIds, [first.id, second.id])
  store.getState().toggleIdea(first.id)
  store.getState().toggleIdea(combined.id)
  await store.getState().combineIdeas()
  assert.equal(store.getState().ideas.length, 6)
  assert.deepEqual(store.getState().ideas.at(-1).parentIds, [first.id, combined.id])
  assert.equal(store.getState().notice.type, 'success')
  console.log('PASS: 실제 FastAPI 계약으로 프론트 생성 → 결합 → 재결합 및 부모 관계 검증 (AI만 모킹)')

  const { checkIdeaSimilarity } = await server.ssrLoadModule('/src/utils/checkIdeaSimilarity.js')
  const compared = await new Promise((resolve) => checkIdeaSimilarity(store.getState().ideas, resolve))
  assert.ok(compared instanceof Map)
  assert.ok(compared.size > 0)
  const sourceIds = [first.id, second.id]
  await store.getState().combineIdeas(undefined, sourceIds, {
    overlap_point: combined.description, new_situation: '학교 시설 운영',
  })
  assert.deepEqual(store.getState().ideas.at(-1).parentIds, sourceIds)
  console.log('PASS: 실제 FastAPI 계약으로 임베딩 패널 검사·새 조건 재조합 (생성·임베딩 모델만 모킹)')
  const { requestSourceReview } = await server.ssrLoadModule('/src/services/api.js')
  const review = await requestSourceReview([first, second], combined)
  assert.equal(review.result_id, combined.id)
  assert.equal(review.needs_human_review, true)
  assert.deepEqual(review.sources.map((source) => source.source_id), [first.id, second.id])
  await store.getState().combineIdeas(undefined, sourceIds, {
    required_elements: { [first.id]: ['학습'], [second.id]: ['집중'] },
  })
  assert.deepEqual(store.getState().ideas.at(-1).parentIds, sourceIds)
  console.log('PASS: 실제 FastAPI 계약으로 원본 점검·필수 표현 조합 (모델만 모킹)')

  const fixtureUrl = new URL('../../docs/examples/board-v1.json', import.meta.url)
  const fixture = JSON.parse(await readFile(fixtureUrl, 'utf8'))
  const { restoreBoard, activeBoardId, topic, ideas, positions, history } = store.getState()
  store.getState().toggleIdea(first.id)
  const selectedIds = store.getState().selectedIds
  const invalidFile = new File([JSON.stringify({ ...fixture, schema_version: 2 })], 'invalid.json')
  const pending = restoreBoard(invalidFile)
  assert.equal(store.getState().isRestoring, true)
  store.getState().moveCard(first.id, { x: 100, y: 100 })
  await pending
  assert.equal(store.getState().notice.type, 'error')
  for (const [key, value] of Object.entries({ activeBoardId, topic, ideas, positions, history, selectedIds })) {
    assert.strictEqual(store.getState()[key], value)
  }

  await restoreBoard(new File([JSON.stringify(fixture)], 'example.json'))
  const restored = store.getState()
  assert.equal(restored.notice.type, 'success')
  assert.notEqual(restored.activeBoardId, activeBoardId)
  assert.equal(restored.topic, fixture.topic)
  assert.deepEqual(restored.positions, fixture.positions)
  assert.equal(restored.ideas[0].parentIds, undefined)
  assert.deepEqual(restored.ideas.at(-1).parentIds, fixture.ideas.at(-1).parent_ids)
  assert.deepEqual(restored.selectedIds, [])
  assert.strictEqual(restored.history[1], history[0])

  let downloaded
  const link = {
    click() { downloaded = fetch(this.href).then((response) => response.json()) },
    remove() {},
  }
  globalThis.document = {
    createElement: () => link,
    body: { append() {} },
  }
  try {
    await restored.exportBoard()
    assert.equal(link.download, 'idea-note-board.json')
    assert.deepEqual(await downloaded, fixture)
  } finally {
    delete globalThis.document
  }
  console.log('PASS: 보드 파일 검증 실패 시 작업 유지, 성공 시 복원 및 내보내기 왕복')
} finally {
  axios.defaults.adapter = originalAdapter
  await server.close()
}
