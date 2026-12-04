import { useEffect, useRef, useState } from 'react'
import { requestSourceReview } from '../services/api'

const statusLabel = { reflected: '반영된 것으로 판단', missing: '누락 가능성', unclear: '판단 어려움' }

export default function SourceReview({ idea, sources, busy, onClose, onRepair }) {
  const dialog = useRef(null)
  const controller = useRef(null)
  const [checking, setChecking] = useState(false)
  const [review, setReview] = useState(null)
  const [error, setError] = useState('')
  const [required, setRequired] = useState({})
  useEffect(() => {
    const element = dialog.current
    element.showModal()
    return () => { controller.current?.abort(); element.close() }
  }, [])

  const inspect = async () => {
    if (checking || busy) return
    const request = new AbortController()
    controller.current = request
    setChecking(true)
    setError('')
    try {
      const data = await requestSourceReview(sources, idea, request.signal)
      if (request.signal.aborted) return
      if (data.result_id !== idea.id || !Array.isArray(data.sources)) throw new Error('INVALID_RESPONSE')
      setReview(data)
    } catch (failure) {
      if (!request.signal.aborted) setError(failure.response?.data?.message || '점검하지 못했습니다. 카드는 그대로 유지됩니다.')
    } finally {
      if (!request.signal.aborted) setChecking(false)
    }
  }
  const canRepair = !busy && !checking && sources.every((source) => required[source.id]?.trim())

  return (
    <dialog ref={dialog} className="source-review" aria-labelledby="source-review-title" onCancel={(event) => { event.preventDefault(); onClose() }}>
      <div className="comparison-heading">
        <h3 id="source-review-title">원본 반영 점검</h3>
        <button type="button" onClick={onClose} aria-label="원본 점검 닫기">×</button>
      </div>
      <h4>{idea.title}</h4><p>{idea.description}</p>
      <p>AI의 참고 판단입니다. 인용문과 원본을 직접 비교해 주세요. 의미 반영·실현 가능성을 보증하지 않습니다.</p>
      <button type="button" disabled={checking || busy} onClick={inspect}>{checking ? '점검 중…' : 'AI로 원본 반영 점검'}</button>
      {error && <p role="alert">{error}</p>}
      <form onSubmit={async (event) => {
        event.preventDefault()
        if (!canRepair) return
        const id = await onRepair(Object.fromEntries(sources.map((source) => [source.id, [required[source.id].trim()]])))
        if (id) onClose()
      }}>
        {sources.map((source, index) => {
          const finding = review?.sources.find((item) => item.source_id === source.id)
          return <article className="comparison-card" key={source.id}>
            <h4>원본 {index + 1}: {source.title}</h4><p>{source.description}</p>
            {finding && <>
              <strong>{statusLabel[finding.status] || '판단 어려움'}</strong>
              {finding.evidence && <blockquote>{finding.evidence}</blockquote>}
              <p>{finding.reason}</p>
            </>}
            <label>재조합에 꼭 넣을 핵심 표현
              <input value={required[source.id] || ''} maxLength={80} required disabled={busy || checking}
                placeholder="예: 코디 추천 / 세탁 주기" onChange={(event) => setRequired((previous) => ({ ...previous, [source.id]: event.target.value }))} />
            </label>
          </article>
        })}
        <p>각 원본의 핵심 표현을 지정하면 결과마다 해당 표현의 포함 여부를 검사합니다. 표현 포함만으로 의미 반영이 입증되지는 않습니다.</p>
        <button type="submit" disabled={!canRepair}>{busy ? '재조합 중…' : '모든 원본의 핵심 표현을 넣어 재조합'}</button>
      </form>
    </dialog>
  )
}
