import { useEffect, useRef, useState } from 'react'
import { cleanCardEdit } from '../utils/cardEditing'

export default function CardDialog({ mode, idea, affected, busy, onClose, onSave, onDelete }) {
  const dialog = useRef(null)
  const [title, setTitle] = useState(idea.title)
  const [description, setDescription] = useState(idea.description)
  const [tags, setTags] = useState(idea.tags.join(', '))
  const [includeRelated, setIncludeRelated] = useState(false)
  const [error, setError] = useState('')
  const deleting = mode === 'delete'
  const relatedCount = affected.length - 1
  useEffect(() => {
    const element = dialog.current
    element.showModal()
    return () => element.close()
  }, [])

  return <dialog ref={dialog} className="card-dialog" aria-labelledby="card-dialog-title" onCancel={(event) => { event.preventDefault(); onClose() }}>
    <div className="comparison-heading">
      <h3 id="card-dialog-title">{deleting ? '카드 삭제' : '카드 편집'}</h3>
      <button type="button" aria-label="카드 창 닫기" onClick={onClose}>×</button>
    </div>
    <form onSubmit={(event) => {
      event.preventDefault()
      if (busy || (deleting && relatedCount > 0 && !includeRelated)) return
      try {
        const success = deleting ? onDelete(affected.map((card) => card.id)) : onSave(cleanCardEdit({ title, description, tags: tags.split(/[,，\n]/).map((tag) => tag.trim()).filter(Boolean) }))
        if (success) onClose()
        else setError('보드 상태가 변경되어 처리하지 못했습니다. 창을 닫고 다시 시도해 주세요.')
      } catch (failure) { setError(failure.message) }
    }}>
      {deleting ? <>
        <p>「{idea.title}」 카드를 삭제할까요?</p>
        {relatedCount > 0 && <>
          <p>이 카드를 원본으로 사용한 결합 카드 {relatedCount}개도 함께 삭제됩니다.</p>
          <ul className="card-delete-list">{affected.map((card) => <li key={card.id}>{card.title}</li>)}</ul>
          <label className="card-delete-agreement"><input type="checkbox" checked={includeRelated} onChange={(event) => setIncludeRelated(event.target.checked)} disabled={busy} />연결된 결합 카드도 함께 삭제</label>
        </>}
        <p className="card-dialog-note">삭제한 카드는 되돌릴 수 없습니다.</p>
      </> : <>
        <label>제목<input required value={title} maxLength={500} onChange={(event) => setTitle(event.target.value)} disabled={busy} /></label>
        <label>설명<textarea required rows={6} value={description} maxLength={4000} onChange={(event) => setDescription(event.target.value)} disabled={busy} /></label>
        <label>태그<input value={tags} onChange={(event) => setTags(event.target.value)} disabled={busy} placeholder="쉼표로 구분해 주세요." /></label>
        {relatedCount > 0 && <p className="card-dialog-note">연결된 결합 카드의 내용은 자동으로 바뀌지 않습니다.</p>}
      </>}
      {error && <p role="alert" className="card-dialog-error">{error}</p>}
      <div className="card-dialog-buttons">
        <button type="button" onClick={onClose}>취소</button>
        <button type="submit" className={deleting ? 'card-delete-confirm' : 'card-save-confirm'} disabled={busy || (deleting && relatedCount > 0 && !includeRelated)}>{deleting ? `${affected.length}개 카드 삭제` : '저장'}</button>
      </div>
    </form>
  </dialog>
}
