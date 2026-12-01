import './App.css'
import IdeaForm from './components/ideaform'
import TopicHistory from './components/topichistory'
import DatabaseBoards from './components/databaseboards'
import MindMap from './components/mindmap'
import { isBoardBusy, useIdeaStore } from './store/useideastore'
import { useEffect, useRef } from 'react'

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
        <div className="board-file-actions" role="group" aria-label="보드 파일">
          <button type="button" disabled={busy || activeBoardId === null} onClick={exportBoard}>
            {isExporting ? '저장 중…' : '파일 저장'}
          </button>
          <button type="button" disabled={busy} onClick={() => fileInput.current.click()}>
            {isRestoring ? '검증 중…' : '파일 복원'}
          </button>
          <input ref={fileInput} type="file" accept=".json,application/json" hidden onChange={handleFileChange} />
        </div>
      </header>
      <main className="workspace">
        <aside className="input-panel">
          <IdeaForm />
          <TopicHistory />
          <DatabaseBoards />
        </aside>
        <MindMap key={activeBoardId ?? 'empty'} />
      </main>
      {notice && <div className={`toast ${notice.type}`} role={notice.type === 'error' ? 'alert' : 'status'}><span>{notice.text}</span><button type="button" onClick={dismissNotice} aria-label="알림 닫기">×</button></div>}
    </div>
  )
}

export default App
