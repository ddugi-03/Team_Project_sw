import './App.css'
import { saveBoardImage } from './utils/boardImage'
import IdeaForm from './components/ideaform'
import TopicHistory from './components/topichistory'
import MindMap from './components/mindmap'
import { isBoardBusy, useIdeaStore } from './store/useideastore'
import { useEffect, useRef } from 'react'
import { boardIsDirty, createBoardAutosaver } from './services/boardAutosave'

function App() {
  const activeBoardId = useIdeaStore((state) => state.activeBoardId)
  const notice = useIdeaStore((state) => state.notice)
  const dismissNotice = useIdeaStore((state) => state.dismissNotice)
  const busy = useIdeaStore(isBoardBusy)
  const isExporting = useIdeaStore((state) => state.isExporting)
  const isRestoring = useIdeaStore((state) => state.isRestoring)
  const exportBoard = useIdeaStore((state) => state.exportBoard)
  const restoreBoard = useIdeaStore((state) => state.restoreBoard)
  const fileInput = useRef(null)
  const draftEpoch = useIdeaStore((state) => state.draftEpoch)
  const active = useIdeaStore((state) => state.history.find((board) => board.id === state.activeBoardId))
  const retryAutosave = useIdeaStore((state) => state.retryAutosave)
  const saveCopy = useIdeaStore((state) => state.saveDatabaseBoard)

  useEffect(() => {
    const autosaver = createBoardAutosaver(useIdeaStore)
    return autosaver.dispose
  }, [])

  const handleImageSave = async () => {
    if (busy || activeBoardId === null) return
    useIdeaStore.setState({ isExporting: true, notice: null })
    try {
      await saveBoardImage()
      useIdeaStore.setState({ notice: { type: 'success', text: '보드 전체를 PNG 이미지로 저장했습니다.' } })
    } catch (error) {
      useIdeaStore.setState({ notice: { type: 'error', text: error.message || '이미지 저장에 실패했습니다.' } })
    } finally {
      useIdeaStore.setState({ isExporting: false })
    }
  }

  const handleFileChange = (event) => {
    const file = event.currentTarget.files[0]
    event.currentTarget.value = ''
    if (file) restoreBoard(file)
  }

  useEffect(() => {
    if (!notice) return
    const timer = setTimeout(dismissNotice, 5000)
    return () => clearTimeout(timer)
  }, [notice, dismissNotice])

  return (
    <div className="app-shell">
      <header className="app-header">
        <h1>IDEA NOTE</h1>
        {active && <div className="autosave-status" role="status">
          {active.autoSaving ? '저장 중…' : active.syncError ? '이 기기에 변경 내용 보관 중' : boardIsDirty(active) ? '변경 사항 저장 대기' : '저장됨'}
          {active.syncError && !active.syncConflict && <button type="button" onClick={() => retryAutosave(active.id)}>다시 시도</button>}
          {active.syncConflict && <button type="button" disabled={busy} onClick={() => saveCopy({ asNew: true })}>변경 내용을 별도 브레인스토밍으로 보관</button>}
        </div>}
        <div className="board-file-actions" role="group" aria-label="보드 파일">
          <button type="button" disabled={busy || activeBoardId === null} onClick={handleImageSave}>
            {isExporting ? '저장 중…' : '이미지 저장'}
          </button>
          <details className="board-file-menu">
            <summary>작업 파일</summary>
            <div className="board-file-dropdown">
              <button type="button" disabled={busy || activeBoardId === null} onClick={exportBoard}>작업 파일 저장 (JSON)</button>
              <button type="button" disabled={busy} onClick={() => fileInput.current.click()}>{isRestoring ? '검증 중…' : '작업 파일 복원'}</button>
            </div>
          </details>
          <input ref={fileInput} type="file" accept=".json,application/json" hidden onChange={handleFileChange} />
        </div>
      </header>
      <main className="workspace">
        <aside className="input-panel conversation-sidebar">
          <TopicHistory />
        </aside>
        {activeBoardId === null ? <section className="new-brainstorm">
          <IdeaForm key={draftEpoch} />
          <p>주제를 입력하면 아이디어가 여기에 표시됩니다. 작업은 자동으로 저장되며 왼쪽 목록에서 이어갈 수 있습니다.</p>
        </section> : <MindMap key={activeBoardId} />}
      </main>
      {notice && <div className={`toast ${notice.type}`} role={notice.type === 'error' ? 'alert' : 'status'}><span>{notice.text}</span><button type="button" onClick={dismissNotice} aria-label="알림 닫기">×</button></div>}
    </div>
  )
}

export default App
