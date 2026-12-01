import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import IdeaCard from './ideacard'
import IdeaComparison from './ideacomparison'
import SourceReview from './sourcereview'
import CardDragHandle from './carddraghandle'
import CardDialog from './carddialog'
import { affectedCardIds } from '../utils/cardEditing'
import BoardDesign from './boarddesign'
import { useBoardDesign } from '../hooks/useBoardDesign'
import { isEditingLocked, useIdeaStore } from '../store/useideastore'
import { cardWidth, layoutIdeas, connection } from '../utils/canvasLayout'
import { clampZoom, fitZoom, zoomScroll, minZoom, maxZoom } from '../utils/canvasZoom'
import { useIdeaSimilarity } from '../hooks/useIdeaSimilarity'

const baseScale = 0.7

function MindMap() {
  const activeBoardId = useIdeaStore((state) => state.activeBoardId)
  const updateIdea = useIdeaStore((state) => state.updateIdea)
  const deleteIdea = useIdeaStore((state) => state.deleteIdea)
  const [cardAction, setCardAction] = useState(null)
  const [design, setDesign] = useBoardDesign()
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
  const pan = useRef(null)
  const [panning, setPanning] = useState(false)
  const endPan = (event) => {
    if (pan.current?.pointerId !== event.pointerId) return
    pan.current = null
    setPanning(false)
    if (event.currentTarget.hasPointerCapture(event.pointerId)) {
      event.currentTarget.releasePointerCapture(event.pointerId)
    }
  }
  const [zoom, setZoom] = useState(1)
  const scale = baseScale * zoom
  const [direction, setDirection] = useState('')
  const [comparisonId, setComparisonId] = useState(null)
  const [locatedId, setLocatedId] = useState(null)
  const [sourceReviewId, setSourceReviewId] = useState(null)
  const comparisonTrigger = useRef(null)
  const [viewportSize, setViewportSize] = useState({ width: 0, height: 0 })
  const pendingScroll = useRef(null)
  const previousIdeas = useRef(null)
  const previousBoard = useRef(null)
  const { nodes, center, contentBounds, boardWidth, boardHeight } = useMemo(
    () => layoutIdeas(ideas, positions),
    [ideas, positions],
  )
  const { centerX, centerY, width: contentWidth, height: contentHeight } = contentBounds
  const byId = useMemo(() => new Map(nodes.map((node) => [node.id, node])), [nodes])
  const actionIdea = cardAction?.boardId === activeBoardId ? byId.get(cardAction.id) : null
  const affectedIds = actionIdea ? affectedCardIds(ideas, actionIdea.id) : new Set()
  const affectedCards = actionIdea ? ideas.filter((idea) => affectedIds.has(idea.id)) : []
  const openCardAction = (mode, id) => {
    setComparisonId(null)
    setLocatedId(null)
    setSourceReviewId(null)
    setCardAction({ mode, id, boardId: activeBoardId })
  }
  const closeCardAction = () => {
    setCardAction(null)
    viewport.current?.focus({ preventScroll: true })
  }
  const {
    isChecking: isCheckingSimilarity,
    failed: similarityFailed,
    matches: comparisons,
    scores: similarityScores,
    retry: retrySimilarity,
  } = useIdeaSimilarity(ideas)

  const newIdea = byId.get(comparisonId)
  const sourceReviewIdea = byId.get(sourceReviewId)
  const selectedReviewIdea = selectedIds.length === 1 ? byId.get(selectedIds[0]) : null
  const reviewParents = sourceReviewIdea?.parentIds?.map((id) => byId.get(id)) || []
  const existingIdea = byId.get(comparisons.get(comparisonId))
  const comparisonOpen = Boolean(newIdea && existingIdea)
  const canvasLeft = viewportSize.width / 2
  const canvasTop = viewportSize.height / 2
  const comparisonStyle = comparisonOpen ? {
    left: canvasLeft + (newIdea.x + cardWidth) * scale + 12 * zoom,
    top: canvasTop + newIdea.y * scale,
    width: Math.min(290, Math.max(0, viewportSize.width - 24)),
    maxHeight: Math.min(480, Math.max(0, viewportSize.height - 24)),
    transform: `scale(${zoom})`,
    transformOrigin: 'top left',
  } : null
  const areaWidth = Math.max(
    boardWidth * scale + viewportSize.width,
    comparisonStyle ? comparisonStyle.left + comparisonStyle.width * zoom + 12 : 0,
  )
  const areaHeight = Math.max(
    boardHeight * scale + viewportSize.height,
    comparisonStyle ? comparisonStyle.top + comparisonStyle.maxHeight * zoom + 12 : 0,
  )
  const edges = useMemo(() => nodes.flatMap((node) => (node.parentIds || ['topic']).flatMap((id) => {
    const source = id === 'topic' ? center : byId.get(id)
    return source ? [{ source, target: node, path: connection(source, node, nodes) }] : []
  })), [byId, center, nodes])

  const changeZoom = useCallback((value, fit = false) => {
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
  }, [centerX, centerY, scale, zoom])

  useEffect(() => {
    const board = viewport.current
    const handleWheel = (event) => {
      if (!event.ctrlKey && !event.metaKey) return
      event.preventDefault()
      if (busy || !hasBoard || event.deltaY === 0) return
      const pixels = event.deltaY * (event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? board.clientHeight : 1)
      changeZoom(zoom * Math.exp(-Math.max(-200, Math.min(200, pixels)) * 0.002))
    }
    board.addEventListener('wheel', handleWheel, { passive: false })
    return () => board.removeEventListener('wheel', handleWheel)
  }, [busy, changeZoom, hasBoard, zoom])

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
    const sameBoard = previousBoard.current === activeBoardId
    previousBoard.current = activeBoardId
    if (sameBoard && previousIdeas.current && !ideas.some((idea) => !previousIdeas.current.some((old) => old.id === idea.id))) {
      previousIdeas.current = ideas
      return
    }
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
  }, [activeBoardId, centerX, centerY, hasBoard, ideas, isGenerating, scale, viewportSize.width])

  const canCombine = selectedIds.length >= 2 && !busy

  const closeComparison = () => {
    setComparisonId(null)
    setLocatedId(null)
    comparisonTrigger.current?.focus()
  }

  const locateExisting = () => {
    const board = viewport.current
    const card = Array.from(board.querySelectorAll('[data-idea-id]'))
      .find((node) => node.dataset.ideaId === existingIdea.id)
    if (!card) return
    const behavior = window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth'
    board.scrollTo({
      left: (card.offsetLeft + card.offsetWidth / 2) * scale,
      top: (card.offsetTop + card.offsetHeight / 2) * scale,
      behavior,
    })
    setLocatedId(existingIdea.id)
  }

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
      <div className="map-instructions"><span>빈 공간을 끌어 이동 · Ctrl + 휠로 확대·축소 · 카드의 ‘이동’을 끌어 배치</span><span>선택 {selectedIds.length}개</span></div>
      <BoardDesign design={design} setDesign={setDesign} />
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
      <div className="request-status" role="status" aria-live="polite">
        {!isGenerating && isCheckingSimilarity && <><span className="spinner" aria-hidden="true" /><span>유사 아이디어를 검사하고 있습니다.</span></>}
      </div>
      {!isGenerating && similarityFailed && (
        <div className="request-status similarity-error" role="alert">
          <span>유사도 검사에 실패했습니다. 생성된 카드는 계속 사용할 수 있습니다.</span>
          <button type="button" onClick={retrySimilarity}>다시 검사</button>
        </div>
      )}
      <div
        className={`map-viewport card-style-${design.card} board-color-${design.background} board-pattern-${design.pattern}${panning ? ' is-panning' : ''}`}
        ref={viewport}
        style={{ '--grid-spacing': `${24 * scale}px` }}
        tabIndex={0}
        aria-busy={busy}
        aria-label="마인드맵 보드. 빈 공간을 드래그하거나 방향키로 이동하세요."
        onPointerDown={(event) => {
          if (!event.isPrimary || event.button !== 0 || pan.current ||
              event.target.closest('.map-node, .topic-card, #idea-comparison, button, input, textarea, select, a, [role="dialog"]')) return
          event.preventDefault()
          const board = event.currentTarget
          board.focus({ preventScroll: true })
          board.setPointerCapture(event.pointerId)
          pan.current = { pointerId: event.pointerId, x: event.clientX, y: event.clientY, left: board.scrollLeft, top: board.scrollTop }
          setPanning(true)
        }}
        onPointerMove={(event) => {
          const start = pan.current
          if (!start || start.pointerId !== event.pointerId) return
          event.currentTarget.scrollLeft = start.left - (event.clientX - start.x)
          event.currentTarget.scrollTop = start.top - (event.clientY - start.y)
        }}
        onPointerUp={endPan}
        onPointerCancel={endPan}
        onLostPointerCapture={endPan}
      >
        {isGenerating ? <div className="loading-board" aria-hidden="true">{Array.from({ length: 3 }, (_, index) => <div className="skeleton-card" key={index}><span /><span /><span /><span /></div>)}</div> : !hasBoard ? <div className="empty-state">주제를 입력하면 아이디어가 여기에 표시됩니다.</div> : (
          <div className="map-scaled-area" style={{ width: areaWidth, height: areaHeight, backgroundPosition: `${canvasLeft}px ${canvasTop}px` }}>
          <div className="map-canvas" style={{ left: canvasLeft, top: canvasTop, width: boardWidth, height: boardHeight, transform: `scale(${scale})` }}>
            <svg className="map-connections" width={boardWidth} height={boardHeight} aria-hidden="true">
              <defs>{['base', 'combined'].map((kind) => <marker key={kind} id={`arrow-${kind}`} viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path className={`arrow-${kind}`} d={`M 1 1 L 9 5 L 1 9${design.arrow === 'solid' ? ' Z' : ''}`} fill={design.arrow === 'solid' ? (kind === 'base' ? '#bebeb8' : '#b3a184') : 'none'} strokeWidth="1.5" /></marker>)}</defs>
              {edges.map(({ source, target, path }) => <path key={JSON.stringify([source.id, target.id])} d={path} className={target.parentIds ? 'combined-line' : ''} markerEnd={design.arrow === 'none' ? undefined : `url(#arrow-${target.parentIds ? 'combined' : 'base'})`} />)}
            </svg>
            <div className="topic-card" style={{ left: center.x, top: center.y }}><CardDragHandle node={center} zoom={scale} viewport={viewport} moveCard={moveCard} disabled={busy} /><span>중심 주제</span><h3>{topic.trim() ? topic : '제목 없는 보드'}</h3><div className="topic-rule" /></div>
            {nodes.map((idea, index) => (
              <div
                className={`map-node ${locatedId === idea.id ? 'comparison-located' : ''}`}
                key={idea.id}
                data-idea-id={idea.id}
                style={{ left: idea.x, top: idea.y }}
              >
                <CardDragHandle node={idea} zoom={scale} viewport={viewport} moveCard={moveCard} disabled={busy} />
                <IdeaCard
                  idea={idea}
                  index={index}
                  comparisonOpen={comparisonOpen && comparisonId === idea.id}
                  onEdit={() => openCardAction('edit', idea.id)}
                  onDelete={() => openCardAction('delete', idea.id)}
                  onCompare={comparisons.has(idea.id) ? (event) => {
                    comparisonTrigger.current = event.currentTarget
                    setLocatedId(null)
                    setComparisonId(idea.id)
                  } : undefined}
                />
              </div>
            ))}
          </div>
          {comparisonOpen && (
            <IdeaComparison
              key={newIdea.id}
              idea={newIdea}
              existing={existingIdea}
              style={comparisonStyle}
              score={similarityScores?.get(newIdea.id)}
              busy={busy}
              onRecombine={async (conditions) => {
                const id = await combineIdeas(undefined, newIdea.parentIds, conditions)
                if (id) closeComparison()
              }}
              onClose={closeComparison}
              onLocate={locateExisting}
            />
          )}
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
          <button type="button" className="text-button" title="원본이 2~6개인 조합 카드 하나를 선택해 주세요." disabled={busy || !selectedReviewIdea?.parentIds?.length || selectedReviewIdea.parentIds.length > 6}
            onClick={() => setSourceReviewId(selectedReviewIdea.id)}>원본 반영 점검</button>
          <button className="text-button" type="button" disabled={!selectedIds.length || busy} onClick={clearSelection}>선택 해제</button>
          <button className="primary-button" type="submit" disabled={!canCombine}>
            {isCombining ? <><span className="spinner" aria-hidden="true" /> 결합 중...</> : '선택한 아이디어 결합'}
          </button>
        </div>
      </form>
      {actionIdea && <CardDialog key={`${cardAction.boardId}:${cardAction.mode}:${cardAction.id}`}
        mode={cardAction.mode} idea={actionIdea} affected={affectedCards} busy={busy} onClose={closeCardAction}
        onSave={(changes) => updateIdea(actionIdea.id, changes, cardAction.boardId)}
        onDelete={(ids) => deleteIdea(actionIdea.id, cardAction.boardId, ids)}
      />}
      {sourceReviewIdea && reviewParents.length >= 2 && reviewParents.every(Boolean) && <SourceReview
        key={sourceReviewIdea.id} idea={sourceReviewIdea} sources={reviewParents} busy={busy}
        onClose={() => setSourceReviewId(null)}
        onRepair={(required_elements) => combineIdeas('원본별 핵심 기능이 실제로 함께 작동하도록 보완하세요.', sourceReviewIdea.parentIds, { required_elements })}
      />}
    </section>
  )
}

export default MindMap

