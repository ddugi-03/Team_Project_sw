import { defaults, choices } from '../hooks/useBoardDesign'

export default function BoardDesign({ design, setDesign }) {
  return <details className="board-design">
    <summary>디자인 설정</summary>
    <div className="board-design-options">
      {Object.entries({ card: '카드 모양', arrow: '화살표 모양', background: '보드 색상', pattern: '배경 무늬' }).map(([key, label]) =>
        <label key={key}>{label}
          <select value={design[key]} onChange={(event) => setDesign((current) => ({ ...current, [key]: event.target.value }))}>
            {choices[key].map(([value, text]) => <option key={value} value={value}>{text}</option>)}
          </select>
        </label>)}
      <button type="button" onClick={() => setDesign({ ...defaults })}>기본 디자인으로</button>
    </div>
    <p>선택한 디자인은 이 브라우저의 모든 보드에 적용됩니다.</p>
  </details>
}

