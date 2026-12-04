import { isEditingLocked, useIdeaStore } from '../store/useideastore'

function IdeaCard({ idea, index, onCompare, comparisonOpen, onEdit, onDelete }) {
  const selectedIds = useIdeaStore((state) => state.selectedIds)
  const toggleIdea = useIdeaStore((state) => state.toggleIdea)
  const busy = useIdeaStore(isEditingLocked)
  const selected = selectedIds.includes(idea.id)
  const depth = Math.max(0, (idea.level || 1) - 1)
  const shade = Math.min(38, 46 * (1 - Math.exp(-depth / 3)))
  const background = `rgb(${240 - shade} ${240 - shade * 1.12} ${235 - shade * 1.45})`

  return (
    <>
      <button
        type="button"
        className={`idea-card ${selected ? 'selected' : ''} ${idea.parentIds ? 'combined-card' : ''} ${onCompare ? 'has-similar-idea' : ''}`}
        style={{ '--idea-background': background }}
        aria-pressed={onCompare ? undefined : selected}
        aria-expanded={onCompare ? comparisonOpen : undefined}
        aria-controls={comparisonOpen ? 'idea-comparison' : undefined}
        onClick={onCompare || (() => toggleIdea(idea.id))}
        disabled={busy}
      >
        <span className="idea-card-top">
          <span>{idea.parentIds ? '결합' : `아이디어 ${String(index + 1).padStart(2, '0')}`}</span>
          {onCompare
            ? <span className="similar-idea-badge">유사 아이디어</span>
            : <span className="card-check" aria-hidden="true">{selected ? '✓' : '+'}</span>}
        </span>
        <strong className="card-title">{idea.title}</strong>
        <span className="card-description">{idea.description}</span>
        <span className="tags">{idea.tags.map((tag, tagIndex) => <span key={`${tagIndex}:${tag}`} title={tag}>{tag}</span>)}</span>
      </button>
      <div className="card-actions" aria-label={`${idea.title} 관리`}>
        <button type="button" aria-label={`${idea.title} 편집`} disabled={busy} onClick={onEdit}>편집</button>
        <button type="button" aria-label={`${idea.title} 삭제`} disabled={busy} onClick={onDelete}>삭제</button>
      </div>
      {onCompare && (
        <button
          type="button"
          className="card-check comparison-card-select"
          aria-label={`${idea.title} 결합 대상 선택`}
          aria-pressed={selected}
          disabled={busy}
          onClick={() => toggleIdea(idea.id)}
        >{selected ? '✓' : '+'}</button>
      )}
    </>
  )
}

export default IdeaCard
