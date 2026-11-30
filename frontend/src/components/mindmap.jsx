import { useLayoutEffect, useRef, useState } from 'react'
import IdeaCard from './ideacard'
import CardDragHandle from './carddraghandle'
import { isEditingLocked, useIdeaStore } from '../store/useideastore'
import { layoutIdeas, connection } from '../utils/canvasLayout'
import { clampZoom, fitZoom, zoomScroll, minZoom, maxZoom } from '../utils/canvasZoom'

const baseScale = 0.7

function MindMap() {
  const hasBoard = useIdeaStore((state) => state.activeBoardId !== null)
  const ideas = useIdeaStore((state) => state.ideas)
  const topic = useIdeaStore((state) => state.topic)
  const selectedIds = useIdeaStore((state) => state.selectedIds)
  const combineIdeas = useIdeaStore((state) => state.combineIdeas)
  const clearSelection = useIdeaStore((state) => state.clearSelection)
  const isGenerating = useIdeaStore((state) => state.isGenerating)
  const isCombining = useIdeaStore((state) => state.isCombining)
  const busy = useIdeaStore(isEditingLocked)
  const positions = useIdeaStore((state) => state.positions)
  const moveCard = useIdeaStore((state) => state.moveCard)
  const resetPositions = useIdeaStore((state) => state.resetPositions)
  const viewport = useRef(null)
  const [zoom, setZoom] = useState(1)
  const scale = baseScale * zoom
  const [direction, setDirection] = useState('')
  const [viewportSize, setViewportSize] = useState({ width: 0, height: 0 })
  const pendingScroll = useRef(null)
  const previousIdeas = useRef(null)
  const { nodes, center, contentBounds, boardWidth, boardHeight } = layoutIdeas(ideas, positions)
  const { centerX, centerY, width: contentWidth, height: contentHeight } = contentBounds
  const byId = new Map(nodes.map((node) => [node.id, node]))
  const edges = nodes.flatMap((node) => (node.parentIds || ['topic']).map((id) => ({
    source: id === 'topic' ? center : byId.get(id), target: node,
  }))).filter((edge) => edge.source)

  const changeZoom = (value, fit = false) => {
    const board = viewport.current
    const nextZoom = fit ? value : clampZoom(value)
    if (!board) return
    const nextScale = baseScale * nextZoom
    const position = fit
      ? { left: centerX * nextScale, top: centerY * nextScale }
      : zoomScroll(board.scrollLeft, board.scrollTop, board.clientWidth, board.clientHeight, scale, nextScale, true)
    if (nextZoom === zoom) {
      board.scrollTo({ ...position, behavior: 'instant' })
      return
    }
    pendingScroll.current = position
    setZoom(nextZoom)
  }

  useLayoutEffect(() => {
    const board = viewport.current
    const observer = new ResizeObserver(() => {
      setViewportSize((previous) => previous.width === board.clientWidth && previous.height === board.clientHeight ? previous : { width: board.clientWidth, height: board.clientHeight })
    })
    observer.observe(board)
    return () => observer.disconnect()
  }, [])

  useLayoutEffect(() => {
    if (!pendingScroll.current || !viewport.current) return
    viewport.current.scrollTo({ ...pendingScroll.current, behavior: 'instant' })
    pendingScroll.current = null
  }, [zoom])

  useLayoutEffect(() => {
    if (isGenerating || !hasBoard || ideas === previousIdeas.current || !viewportSize.width) return
    const board = viewport.current
    const last = ideas.at(-1)
    const element = Array.from(board.querySelectorAll('[data-idea-id]')).find((node) => node.dataset.ideaId === last?.id)
    if (previousIdeas.current && last?.parentIds && element) {
      board.scrollTo({
        left: (element.offsetLeft + element.offsetWidth / 2) * scale,
        top: (element.offsetTop + element.offsetHeight / 2) * scale,
        behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth',
      })
    } else {
      board.scrollTo({
        left: centerX * scale,
        top: centerY * scale,
        behavior: 'instant',
      })
    }
    previousIdeas.current = ideas
  }, [centerX, centerY, hasBoard, ideas, isGenerating, scale, viewportSize.width])

  const canCombine = selectedIds.length >= 2 && !busy

  const handleCombine = async (event) => {
    event.preventDefault()
    if (!canCombine) return
    const combinedId = await combineIdeas(direction)
    if (combinedId) setDirection('')
  }

  return (
    <section className="map-panel" aria-label="AI Brainstorming Canvas">
      <div className="map-heading">
        <div><h2>AI Brainstorming Canvas <span>{ideas.length}</span></h2></div>
        <p>아이디어 보드</p>
      </div>
      <div className="map-instructions"><span>카드를 선택해 결합하거나, ‘이동’을 드래그해 배치하세요.</span><span>선택 {selectedIds.length}개</span></div>
      <div className="zoom-controls" role="group" aria-label="캔버스 배율 조절">
        <button type="button" aria-label="캔버스 축소" disabled={busy || !hasBoard || zoom <= minZoom} onClick={() => changeZoom(zoom - 0.1)}>−</button>
        <output aria-live="polite" aria-label="현재 배율">{Math.round(zoom * 100)}%</output>
        <button type="button" aria-label="캔버스 확대" disabled={busy || !hasBoard || zoom >= maxZoom} onClick={() => changeZoom(zoom + 0.1)}>+</button>
        <button type="button" disabled={busy || !hasBoard} onClick={() => changeZoom(1)}>100%</button>
        <button type="button" disabled={busy || !hasBoard} onClick={() => {
          const board = viewport.current
          if (board) changeZoom(fitZoom(board.clientWidth, board.clientHeight, contentWidth * baseScale, contentHeight * baseScale), true)
        }}>전체 보기</button>
        <button type="button" disabled={busy || !Object.keys(positions).length} onClick={resetPositions}>자동 배치</button>
      </div>
      <div className="request-status" role="status" aria-live="polite">
        {(isGenerating || isCombining) && <><span className="spinner" aria-hidden="true" /><span>{isGenerating ? '아이디어를 생성하고 있습니다.' : '선택한 아이디어를 결합하고 있습니다.'} AI 응답에 시간이 걸릴 수 있습니다.</span></>}
      </div>
      <div className="map-viewport" ref={viewport} style={{ '--grid-spacing': `${24 * scale}px` }} tabIndex={0} aria-busy={busy} aria-label="마인드맵 보드. 가로와 세로로 스크롤할 수 있습니다.">
        {isGenerating ? <div className="loading-board" aria-hidden="true">{Array.from({ length: 3 }, (_, index) => <div className="skeleton-card" key={index}><span /><span /><span /><span /></div>)}</div> : !hasBoard ? <div className="empty-state">주제를 입력하면 아이디어가 여기에 표시됩니다.</div> : (
          <div className="map-scaled-area" style={{ width: boardWidth * scale + viewportSize.width, height: boardHeight * scale + viewportSize.height, backgroundPosition: `${viewportSize.width / 2}px ${viewportSize.height / 2}px` }}>
          <div className="map-canvas" style={{ left: viewportSize.width / 2, top: viewportSize.height / 2, width: boardWidth, height: boardHeight, transform: `scale(${scale})` }}>
            <svg className="map-connections" width={boardWidth} height={boardHeight} aria-hidden="true">
              <defs>{['base', 'combined'].map((kind) => <marker key={kind} id={`arrow-${kind}`} viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path className={`arrow-${kind}`} d="M 1 1 L 9 5 L 1 9" fill="none" strokeWidth="1.5" /></marker>)}</defs>
              {edges.map(({ source, target }) => <path key={`${source.id}-${target.id}`} d={connection(source, target, nodes)} className={target.parentIds ? 'combined-line' : ''} markerEnd={`url(#arrow-${target.parentIds ? 'combined' : 'base'})`} />)}
            </svg>
            <div className="topic-card" style={{ left: center.x, top: center.y }}><CardDragHandle node={center} zoom={scale} viewport={viewport} moveCard={moveCard} disabled={busy} /><span>중심 주제</span><h3>{topic.trim() ? topic : '제목 없는 보드'}</h3><div className="topic-rule" /></div>
            {nodes.map((idea, index) => <div className="map-node" key={idea.id} data-idea-id={idea.id} style={{ left: idea.x, top: idea.y }}><CardDragHandle node={idea} zoom={scale} viewport={viewport} moveCard={moveCard} disabled={busy} /><IdeaCard idea={idea} index={index} /></div>)}
          </div>
          </div>
        )}
      </div>
      <form className="map-toolbar" onSubmit={handleCombine}>
        <div className="selected-titles">{selectedIds.length ? selectedIds.map((id) => byId.get(id)?.title).join(' + ') : '선택한 카드가 없습니다.'}</div>
        <label className="combination-direction">
          <span className="field-label">추가 조건</span>
          <textarea
            rows={2}
            placeholder={selectedIds.length < 2 ? '아이디어를 2개 이상 선택해 주세요.' : '추가로 결합할 조건을 입력하세요.'}
            value={direction}
            onChange={(event) => setDirection(event.target.value)}
            disabled={!canCombine}
          />
        </label>
        <div className="map-actions">
          <button className="text-button" type="button" disabled={!selectedIds.length || busy} onClick={clearSelection}>선택 해제</button>
          <button className="primary-button" type="submit" disabled={!canCombine}>
            {isCombining ? <><span className="spinner" aria-hidden="true" /> 결합 중...</> : '선택한 아이디어 결합'}
          </button>
        </div>
      </form>
    </section>
  )
}

export default MindMap
