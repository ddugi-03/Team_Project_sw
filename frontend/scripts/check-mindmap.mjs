import assert from 'node:assert/strict'
import axios from 'axios'
import { createElement } from 'react'
import { renderToString } from 'react-dom/server'
import { createServer } from 'vite'
import { findSimilarIdeas } from '../src/utils/ideaSimilarity.js'

// 기본 API 모드의 계약을 검증하기 위해 테스트 안에서 HTTP 응답을 대체합니다.
const originalAdapter = axios.defaults.adapter
const requests = []
let respond
axios.defaults.adapter = async (config) => {
  requests.push({ url: config.url, body: JSON.parse(config.data) })
  return { data: await respond(), status: 200, statusText: 'OK', headers: {}, config }
}
const server = await createServer({ mode: 'development', server: { middlewareMode: true, ws: false, watch: null }, appType: 'custom' })
const savedHistory = new Map()
globalThis.window = Object.assign(new EventTarget(), {
  localStorage: {
    getItem: (key) => savedHistory.get(key) ?? null,
    setItem: (key, value) => savedHistory.set(key, value),
  },
})
try {
  const { useIdeaStore: store } = await server.ssrLoadModule('/src/store/useideastore.js')
  const { default: App } = await server.ssrLoadModule('/src/App.jsx')
  assert.deepEqual(store.getState().ideas, [])
  const initialMarkup = renderToString(createElement(App))
  assert.ok(initialMarkup.includes('주제를 입력하면'))
  assert.match(initialMarkup, /새 브레인스토밍/)
  assert.match(initialMarkup, /<nav[^>]*aria-labelledby="topic-history-heading"/)
  assert.doesNotMatch(initialMarkup, /DB 저장|DB 보드|새 사본 저장/)
  const { default: EmptyMap } = await server.ssrLoadModule('/src/components/mindmap.jsx')
  const emptyMapMarkup = renderToString(createElement(EmptyMap))
  assert.match(emptyMapMarkup, /aria-label="현재 배율">100(?:<!-- -->)?%<\/output>/)
  const gridSpacing = Number(emptyMapMarkup.match(/--grid-spacing:([\d.]+)px/)?.[1])
  assert.ok(Math.abs(gridSpacing - 24 * 0.7) < 0.001)
  const items = Array.from({ length: 7 }, (_, i) => ({ id: `server-${i}`, title: `테스트 ${i}`, description: `설명 ${i}`, tags: [] }))
  let release
  respond = () => new Promise((resolve) => { release = resolve })
  const pending = store.getState().generateIdeas({ keyword: '교육', category: '교육', count: 7 })
  assert.equal(store.getState().isGenerating, true)
  await store.getState().generateIdeas({ keyword: '중복', count: 7 })
  assert.equal(requests.length, 1)
  release({ ideas: items })
  await pending
  const firstBoardId = store.getState().activeBoardId
  assert.equal(store.getState().isGenerating, false)
  assert.deepEqual(requests[0], { url: '/api/v1/generate', body: { keyword: '교육', category: '교육', count: 7 } })
  store.getState().moveCard(items[0].id, { x: 900, y: 120 })
  assert.deepEqual(store.getState().positions[items[0].id], { x: 900, y: 120 })
  store.getState().moveCard('topic', { x: -100, y: -20 })
  assert.deepEqual(store.getState().positions.topic, { x: 24, y: 24 })
  store.getState().moveCard('invalid', { x: 500, y: 500 })
  assert.equal(store.getState().positions.invalid, undefined)
  store.getState().toggleIdea(items[0].id)
  await store.getState().combineIdeas()
  assert.equal(requests.length, 1)
  for (const item of items.slice(1)) store.getState().toggleIdea(item.id)
  assert.equal(store.getState().selectedIds.length, 7)
  store.getState().toggleIdea(items[6].id)
  assert.equal(store.getState().selectedIds.length, 6)
  store.getState().toggleIdea(items[6].id)
  respond = () => new Promise((resolve) => { release = resolve })
  const combining = store.getState().combineIdeas('  학교에서 사용하도록 결합  ')
  assert.equal(store.getState().isCombining, true)
  const previousPositions = store.getState().positions
  store.getState().moveCard(items[0].id, { x: 10, y: 10 })
  assert.equal(store.getState().positions, previousPositions)
  store.getState().clearSelection()
  assert.equal(store.getState().selectedIds.length, 7)
  await store.getState().combineIdeas()
  assert.equal(requests.length, 2)
  release({ ideas: [{ id: 'server-combined', title: '결합 결과', description: '결합 설명', tags: [], parent_ids: items.map((item) => item.id) }] })
  await combining
  assert.deepEqual(requests[1], { url: '/api/v1/combine', body: { selected_ideas: items.map((item) => ({ ...item, parent_ids: [] })), direction: '학교에서 사용하도록 결합' } })
  assert.equal(store.getState().ideas.length, 8)
  assert.deepEqual(store.getState().ideas.at(-1).parentIds, items.map((item) => item.id))
  assert.equal(store.getState().ideas.at(-1).id, 'server-combined')
  assert.equal(store.getState().positions, previousPositions)
  assert.deepEqual(store.getState().selectedIds, [])
  assert.equal(store.getState().isCombining, false)
  store.getState().toggleIdea('server-combined')
  store.getState().toggleIdea(items[0].id)
  respond = async () => ({ ideas: [{ id: 'server-recombined', title: '재결합 결과' }] })
  await store.getState().combineIdeas()
  assert.deepEqual(requests.at(-1).body.selected_ideas.map((idea) => idea.id), ['server-combined', items[0].id])
  assert.deepEqual(requests.at(-1).body.selected_ideas[0].parent_ids, items.map((item) => item.id))
  const requestCount = requests.length
  for (const count of [0, 11, 1.5]) await store.getState().generateIdeas({ keyword: '교육', count })
  assert.equal(requests.length, requestCount)
  const previousIdeas = store.getState().ideas
  respond = async () => { throw Object.assign(new Error('Network error'), { code: 'ERR_NETWORK' }) }
  await store.getState().generateIdeas({ keyword: '실패', count: 3 })
  assert.equal(store.getState().notice.type, 'error')
  assert.equal(store.getState().ideas, previousIdeas)
  assert.equal(store.getState().isGenerating, false)
  store.getState().toggleIdea('server-combined')
  store.getState().toggleIdea(items[0].id)
  const previousSelection = store.getState().selectedIds
  respond = async () => { throw Object.assign(new Error('Timeout'), { code: 'ECONNABORTED' }) }
  await store.getState().combineIdeas()
  assert.ok(store.getState().notice.text.includes('대기 시간이 초과'))
  assert.equal(store.getState().ideas, previousIdeas)
  assert.equal(store.getState().selectedIds, previousSelection)
  assert.equal(store.getState().isCombining, false)
  respond = async () => { throw Object.assign(new Error('Service error'), { response: { data: { error: { message: 'AI 응답을 처리하지 못했습니다.' } } } }) }
  await store.getState().combineIdeas()
  assert.equal(store.getState().notice.text, 'AI 응답을 처리하지 못했습니다.')
  store.getState().dismissNotice()
  assert.equal(store.getState().notice, null)
  respond = async () => ({ status: 'invalid' })
  await store.getState().generateIdeas({ keyword: '잘못된 응답', count: 3 })
  assert.equal(store.getState().notice.type, 'error')
  assert.equal(store.getState().ideas, previousIdeas)
  respond = async () => ({ ideas: items.slice(0, 2) })
  await store.getState().generateIdeas({ keyword: '새 주제', count: 2 })
  assert.equal(store.getState().topic, '새 주제')
  assert.deepEqual(store.getState().positions, {})
  assert.equal(store.getState().ideas.length, 2)
  assert.deepEqual(store.getState().selectedIds, [])
  const secondBoardId = store.getState().activeBoardId
  assert.deepEqual(store.getState().history.map((board) => board.topic), ['새 주제', '교육'])
  const createdAt = store.getState().history.map((board) => board.createdAt)
  for (const timestamp of createdAt) {
    assert.equal(new Date(timestamp).toISOString(), timestamp)
  }
  store.getState().toggleIdea(items[0].id)
  store.getState().openBoard(firstBoardId)
  assert.deepEqual(store.getState().selectedIds, [])
  assert.equal(store.getState().ideas.at(-1).id, 'server-recombined')
  assert.deepEqual(store.getState().positions[items[0].id], { x: 900, y: 120 })
  store.getState().resetPositions()
  window.dispatchEvent(new Event('pagehide'))

  const { useIdeaStore: reloaded } = await server.ssrLoadModule('/src/store/useideastore.js?reload')
  assert.notEqual(reloaded, store)
  assert.equal(reloaded.getState().activeBoardId, firstBoardId)
  assert.deepEqual(reloaded.getState().history.map((board) => board.createdAt), createdAt)
  assert.equal(reloaded.getState().ideas.at(-1).id, 'server-recombined')
  assert.deepEqual(reloaded.getState().positions, {})
  reloaded.getState().openBoard(secondBoardId)
  assert.equal(reloaded.getState().ideas.length, 2)
  console.log('PASS: API 계약, 다중 선택·재결합, 중복 요청 차단, 로딩 상태, 타임아웃·오류 알림, 실패 시 카드·선택 보존')
  console.log('PASS: 새 주제 기록, 보드 전환 및 선택 초기화, 카드 배치 복원, 새로고침 후 기록·보드 복원')

  const existing = { id: 'schedule', title: '수업 시간표', description: '수업 시간표와 팀 일정 공유', tags: ['시간표', '공유'] }
  const unrelated = { ...existing, id: 'garden', title: '반려식물', description: '화분 물주기 알림', tags: ['식물'] }
  const combined = {
    id: 'combined', title: '공유 시간표', description: '팀 일정 공유 및 참여 투표',
    tags: ['시간표', '공유', '투표'], parentIds: [existing.id, unrelated.id],
  }
  const different = {
    id: 'different', title: '책갈피 디자인', description: '종이 책갈피 만들기',
    tags: ['독서'], parentIds: [existing.id, unrelated.id],
  }
  const comparisonIdeas = [existing, unrelated, combined, different]
  const matches = findSimilarIdeas(comparisonIdeas)
  assert.deepEqual([...matches], [[combined.id, existing.id]])
  const { default: IdeaCard } = await server.ssrLoadModule('/src/components/ideacard.jsx')
  const comparisonMarkup = renderToString(comparisonIdeas.map((idea, index) => createElement(IdeaCard, {
    key: idea.id, idea, index, onCompare: matches.has(idea.id) ? () => {} : undefined,
  })))
  assert.equal((comparisonMarkup.match(/class="similar-idea-badge"/g) || []).length, 1)
  assert.match(comparisonMarkup, /aria-label="공유 시간표 결합 대상 선택"/)
  const { default: IdeaComparison } = await server.ssrLoadModule('/src/components/ideacomparison.jsx')
  const panelMarkup = renderToString(createElement(IdeaComparison, { idea: combined, existing }))
  for (const label of ['기존 아이디어', '기존 카드 위치 보기']) {
    assert.ok(panelMarkup.includes(label))
  }
  assert.doesNotMatch(panelMarkup, /공통점|차이점/)
  const highlightedTags = [...panelMarkup.matchAll(/class="shared-comparison-tag">([^<]+)</g)].map((match) => match[1])
  assert.deepEqual(highlightedTags, ['시간표', '공유'])
  assert.doesNotMatch(panelMarkup, /새 아이디어/)
  const feedbackMarkup = renderToString(createElement(IdeaComparison, { idea: combined, existing, onRecombine: () => {} }))
  assert.match(feedbackMarkup, /아이디어 피드백하기/)
  assert.ok(feedbackMarkup.indexOf('기존 카드 위치 보기') < feedbackMarkup.indexOf('아이디어 피드백하기'))
  console.log('PASS: 유사 카드 표시, 결합 선택 버튼 분리, 기존 카드 공통 태그 강조, 비교·피드백 영역 분리')

  const longIdea = {
    ...combined,
    title: '가'.repeat(500),
    description: '긴 설명 내용입니다. '.repeat(300),
    tags: Array.from({ length: 50 }, (_, index) => `태그 ${index} ${'가'.repeat(90)}`),
  }
  const longPanel = renderToString(createElement(IdeaComparison, { idea: combined, existing: longIdea }))
  assert.ok(longPanel.includes(longIdea.title) && longPanel.includes(longIdea.description))
  assert.ok(longPanel.includes(longIdea.tags.at(-1)))

  const largeBoard = Array.from({ length: 500 }, (_, index) => ({
    ...longIdea,
    id: String(index),
    title: `시간표 공유 ${index}`,
    parentIds: index < 2 ? undefined : ['0', '1'],
  }))
  assert.equal(findSimilarIdeas(largeBoard).size, 498)

  const { checkIdeaSimilarity } = await server.ssrLoadModule('/src/utils/checkIdeaSimilarity.js')
  const prior = { ...combined, id: 'prior', parentIds: ['schedule', 'garden'] }
  const target = { ...combined, id: 'new', parentIds: ['schedule', 'garden'] }
  const board = [existing, unrelated, prior, target]
  respond = async () => ({ status: 'checked', matches: [{ idea_id: 'prior', score: 0.82, is_similar: true }] })
  const embedding = await new Promise((resolve) => checkIdeaSimilarity(board, (matches, scores) => resolve({ matches, scores })))
  assert.deepEqual([...embedding.matches], [['new', 'prior']])
  assert.equal(embedding.scores.get('new'), 0.82)
  assert.equal(requests.at(-1).url, '/api/v1/similarity')
  assert.equal(requests.at(-1).body.threshold, 0.65)
  assert.deepEqual(requests.at(-1).body.candidates.map((item) => item.id), ['prior'])
  const cache = new Map()
  const checkWithCache = () => new Promise((resolve) => checkIdeaSimilarity(board, resolve, { cache }))
  await checkWithCache()
  const cachedRequests = requests.length
  await checkWithCache()
  assert.equal(requests.length, cachedRequests)
  for (const saved of cache.values()) saved.at = 0
  await checkWithCache()
  assert.equal(requests.length, cachedRequests + 1)
  const { default: SourceReview } = await server.ssrLoadModule('/src/components/sourcereview.jsx')
  const reviewMarkup = renderToString(createElement(SourceReview, { idea: target, sources: [existing, unrelated] }))
  assert.ok(reviewMarkup.includes('AI로 원본 반영 점검'))
  assert.ok(reviewMarkup.includes('표현 포함만으로 의미 반영이 입증되지는 않습니다.'))
  respond = async () => ({ status: 'unavailable', matches: [] })
  assert.equal(await new Promise((resolve) => checkIdeaSimilarity(board, resolve)), null)
  let late
  respond = () => new Promise((resolve) => { late = resolve })
  const stale = []
  const cancel = checkIdeaSimilarity(board, (result) => stale.push(result))
  for (let step = 0; !late && step < 100; step++) await new Promise((resolve) => setTimeout(resolve, 1))
  assert.equal(typeof late, 'function')
  cancel()
  late({ status: 'checked', matches: [] })
  await new Promise((resolve) => setTimeout(resolve, 0))
  assert.deepEqual(stale, [])

  respond = async () => ({ ideas: [{ ...target, id: 'alternative', parent_ids: target.parentIds }] })
  const before = store.getState().ideas.length
  await store.getState().combineIdeas(undefined, [items[0].id, items[1].id], { overlap_point: '겹친 내용', new_situation: '학교 시설 운영' })
  assert.equal(requests.at(-1).body.new_situation, '학교 시설 운영')
  assert.deepEqual(requests.at(-1).body.selected_ideas.map((item) => item.id), [items[0].id, items[1].id])
  assert.equal(store.getState().ideas.length, before + 1)
  const required = { [items[0].id]: ['학습'], [items[1].id]: ['일정'] }
  await store.getState().combineIdeas(undefined, [items[0].id, items[1].id], { required_elements: required })
  assert.deepEqual(requests.at(-1).body.required_elements, required)
  console.log('PASS: 긴 카드와 500개 보드 검사, 기록 전환 시 검사 취소, 실패 시 카드 유지 및 재검사')
} finally {
  delete globalThis.window
  axios.defaults.adapter = originalAdapter
  await server.close()
}
