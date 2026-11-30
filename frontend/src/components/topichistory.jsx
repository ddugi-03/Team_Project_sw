import { useEffect, useState } from 'react'
import { isEditingLocked, useIdeaStore } from '../store/useideastore'

const clockFormat = new Intl.DateTimeFormat('ko-KR', {
  hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
})
const fullFormat = new Intl.DateTimeFormat('ko-KR', {
  dateStyle: 'long', timeStyle: 'short', hourCycle: 'h23',
})

function TopicTimestamp({ createdAt, today }) {
  if (!createdAt) return null
  const date = new Date(createdAt)
  if (Number.isNaN(date.getTime())) return null

  const label = date.toDateString() === today
    ? clockFormat.format(date)
    : [date.getMonth() + 1, date.getDate()].map((value) => String(value).padStart(2, '0')).join('.')

  return <time dateTime={createdAt} title={fullFormat.format(date)}>{label}</time>
}

export default function TopicHistory() {
  const history = useIdeaStore((state) => state.history)
  const activeBoardId = useIdeaStore((state) => state.activeBoardId)
  const openBoard = useIdeaStore((state) => state.openBoard)
  const busy = useIdeaStore(isEditingLocked)
  const saveFailed = useIdeaStore((state) => state.historySaveFailed)
  const loadFailed = useIdeaStore((state) => state.historyLoadFailed)
  const [today, setToday] = useState(() => new Date().toDateString())

  useEffect(() => {
    let timer
    const updateDate = () => {
      const now = new Date()
      setToday(now.toDateString())
      const midnight = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1)
      timer = setTimeout(updateDate, midnight - now)
    }
    updateDate()
    return () => clearTimeout(timer)
  }, [])

  return (
    <nav className="topic-history" aria-labelledby="topic-history-heading">
      <h2 id="topic-history-heading">
        <span className="topic-history-icon" aria-hidden="true" />
        Brainstorming 기록
      </h2>
      {history.length === 0 ? <p>생성한 주제가 여기에 표시됩니다.</p> : (
        <ul>
          {history.map((board) => (
            <li key={board.id}>
              <button
                type="button"
                aria-current={board.id === activeBoardId ? 'true' : undefined}
                disabled={busy}
                title={board.topic.trim() ? board.topic : '제목 없는 보드'}
                onClick={() => openBoard(board.id)}
              >
                <span className="topic-history-title">{board.topic.trim() ? board.topic : '제목 없는 보드'}</span>
                <TopicTimestamp createdAt={board.createdAt} today={today} />
              </button>
            </li>
          ))}
        </ul>
      )}
      {saveFailed && <p role="status">브라우저에 변경 사항을 저장하지 못했습니다.</p>}
      {loadFailed && <p role="status">일부 저장 기록을 불러오지 못했습니다. 정상 기록은 계속 사용할 수 있습니다.</p>}
    </nav>
  )
}
