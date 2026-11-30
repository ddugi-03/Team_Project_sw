import { useLayoutEffect, useRef } from 'react'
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

export default function IdeaComparison({ idea, existing, style, onClose, onLocate }) {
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
      <ComparisonCard label="새 아이디어" idea={idea} sharedTags={sharedTags} />
      <ComparisonCard label="기존 아이디어" idea={existing} sharedTags={sharedTags} />
      <button type="button" className="comparison-locate" onClick={onLocate}>기존 카드 위치 보기</button>
    </aside>
  )
}
