import { useLayoutEffect, useRef, useState } from 'react'
import { similarityThreshold } from '../utils/similaritySettings'
import { sharedTagLabels } from '../utils/ideaSimilarity'

function ComparisonCard({ label, idea, sharedTags }) {
  return (
    <article className="comparison-card">
      <span>{label}</span>
      <h4>{idea.title}</h4>
      <p>{idea.description}</p>
      <div className="tags">
        {idea.tags.map((tag, index) => (
          <span key={index} className={sharedTags.has(tag) ? 'shared-comparison-tag' : undefined}>{tag}</span>
        ))}
      </div>
    </article>
  )
}

export default function IdeaComparison({ idea, existing, style, onClose, onLocate, score, onRecombine, busy }) {
  const [situation, setSituation] = useState('')
  const panel = useRef(null)
  const heading = useRef(null)
  useLayoutEffect(() => {
    heading.current.focus({ preventScroll: true })
    panel.current.scrollIntoView({ block: 'nearest', inline: 'nearest' })
  }, [])
  const sharedTags = sharedTagLabels(idea.tags, existing.tags)

  return (
    <aside
      id="idea-comparison"
      ref={panel}
      className="idea-comparison"
      style={style}
      aria-labelledby="idea-comparison-heading"
      onKeyDown={(event) => { if (event.key === 'Escape') onClose() }}
    >
      <div className="comparison-heading">
        <h3 id="idea-comparison-heading" ref={heading} tabIndex={-1}>유사 아이디어 비교</h3>
        <button type="button" className="comparison-close" aria-label="비교 패널 닫기" onClick={onClose}>×</button>
      </div>
      {Number.isFinite(score) && <p>의미 유사도 {score.toFixed(3)} · 기준 {similarityThreshold} (검증 대기)</p>}
      <ComparisonCard label="새 아이디어" idea={idea} sharedTags={sharedTags} />
      <ComparisonCard label="기존 아이디어" idea={existing} sharedTags={sharedTags} />
      {onRecombine && <form onSubmit={(event) => {
        event.preventDefault()
        if (!situation.trim() || busy) return
        onRecombine({ overlap_point: `${existing.title}: ${existing.description}`.slice(0, 2000), new_situation: situation.trim() })
      }}>
        <label>새로운 대상·사용 상황<textarea value={situation} maxLength={2000} onChange={(event) => setSituation(event.target.value)} disabled={busy} placeholder="예: 앱 대신 학교 시설 운영 방식으로 제안" /></label>
        <button type="submit" disabled={busy || !situation.trim()}>다른 조건으로 다시 조합</button>
      </form>}
      <button type="button" className="comparison-locate" onClick={onLocate}>기존 카드 위치 보기</button>
    </aside>
  )
}
