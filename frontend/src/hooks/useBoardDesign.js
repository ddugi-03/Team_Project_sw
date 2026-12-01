import { useEffect, useState } from 'react'

export const defaults = { card: 'square', arrow: 'open', background: 'white', pattern: 'grid' }
export const choices = {
  card: [['square', '기본 사각형'], ['rounded', '둥근 카드'], ['note', '메모지']],
  arrow: [['open', '기본 화살표'], ['solid', '채운 화살표'], ['none', '연결선만']],
  background: [['white', '화이트'], ['cream', '크림'], ['mint', '민트'], ['blue', '하늘색']],
  pattern: [['grid', '격자'], ['dots', '점'], ['plain', '없음']],
}
const storageKey = 'idea-note-board-design-v1'

export function useBoardDesign() {
  const [design, setDesign] = useState(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(storageKey))
      return Object.fromEntries(Object.entries(defaults).map(([key, value]) =>
        [key, choices[key].some(([option]) => option === saved?.[key]) ? saved[key] : value]))
    } catch { return { ...defaults } }
  })
  useEffect(() => {
    try { localStorage.setItem(storageKey, JSON.stringify(design)) } catch { /* Keep settings for this session when storage is unavailable. */ }
  }, [design])
  return [design, setDesign]
}


