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
  const [include, setInclude] = useState('')
  const [exclude, setExclude] = useState('')
  const [error, setError] = useState('')
  const terms = (value) => value.split(/[,，\n]/).map((term) => term.trim()).filter(Boolean)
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
      {Number.isFinite(score) && <p>의미 유사도 {score.toFixed(3)} · 유사 후보 표시 기준 {similarityThreshold}</p>}
      <ComparisonCard label="기존 아이디어" idea={existing} sharedTags={sharedTags} />
      <button type="button" className="comparison-locate" onClick={onLocate}>기존 카드 위치 보기</button>
      {onRecombine && <section className="comparison-feedback" aria-labelledby="idea-feedback-heading">
        <form onSubmit={(event) => {
        event.preventDefault()
        if (!situation.trim() || busy) return
        if ([include, exclude].some((value) => terms(value).length > 10 || terms(value).some((term) => term.length > 80))) {
          setError('필수·제외 표현은 각각 최대 10개, 표현 하나당 80자까지 입력해 주세요.')
          return
        }
        setError('')
        onRecombine({ overlap_point: `${existing.title}: ${existing.description}`.slice(0, 2000), new_situation: situation.trim(), must_include: terms(include), must_avoid: terms(exclude), avoid_ideas: [idea, existing].map(({ id, title, description, tags }) => ({ id, title, description, tags })) })
      }}>
        <label><span id="idea-feedback-heading">아이디어 피드백하기</span><textarea value={situation} maxLength={2000} onChange={(event) => setSituation(event.target.value)} disabled={busy} placeholder="예: 앱 대신 학교 시설 운영 방식으로 제안" /></label>
        <div className="comparison-term-fields">
          <label>필수 표현 <span>(선택)</span><input aria-label="필수 표현" value={include} maxLength={800} onChange={(event) => setInclude(event.target.value)} disabled={busy} placeholder="예: 학교, 충전 시설" /></label>
          <label>제외 표현 <span>(선택)</span><input aria-label="제외 표현" value={exclude} maxLength={800} onChange={(event) => setExclude(event.target.value)} disabled={busy} placeholder="예: 앱, 포인트" /></label>
        </div>
        <small className="comparison-term-hint">여러 표현은 쉼표로 구분해 주세요.</small>
        {error && <p role="alert">{error}</p>}
        <button type="submit" className="comparison-recombine" disabled={busy || !situation.trim()}>{busy ? '다시 조합 중…' : '다른 조건으로 다시 조합'}</button>
        </form>
      </section>}
    </aside>
  )
}
