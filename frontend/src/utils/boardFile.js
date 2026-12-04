const maxFileBytes = 25 * 1024 * 1024
const fileSizeMessage = '보드 파일은 25MB 이하여야 합니다.'

export async function readBoardFile(file) {
  if (file.size > maxFileBytes) throw new Error(fileSizeMessage)

  let text
  try {
    text = await file.text()
  } catch {
    throw new Error('선택한 파일을 읽을 수 없습니다.')
  }

  try {
    const board = JSON.parse(text)
    if (board === null || typeof board !== 'object' || Array.isArray(board)) throw new SyntaxError()
    return board
  } catch {
    throw new Error('보드 JSON 파일을 선택해 주세요.')
  }
}

export function downloadBoardFile(board) {
  const file = new Blob([JSON.stringify(board, null, 2)], { type: 'application/json' })
  if (file.size > maxFileBytes) throw new Error(fileSizeMessage)

  const link = document.createElement('a')
  const url = URL.createObjectURL(file)
  try {
    link.href = url
    link.download = 'idea-note-board.json'
    document.body.append(link)
    link.click()
  } finally {
    link.remove()
    setTimeout(() => URL.revokeObjectURL(url), 0)
  }
}
