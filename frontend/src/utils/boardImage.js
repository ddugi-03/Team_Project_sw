export async function saveBoardImage() {
  const board = document.querySelector('.map-viewport')
  const source = board?.querySelector('.map-canvas')
  if (!source) throw new Error('먼저 저장할 보드를 열어 주세요.')
  await document.fonts.ready
  const copy = source.cloneNode(true)
  const originals = [source, ...source.querySelectorAll('*')]
  const copies = [copy, ...copy.querySelectorAll('*')]
  originals.forEach((element, index) => {
    const style = getComputedStyle(element)
    copies[index].setAttribute('style', Array.from(style).map((key) => `${key}:${style.getPropertyValue(key)}`).join(';'))
  })
  copy.querySelectorAll('button:not(.idea-card), .card-actions, .card-check').forEach((element) => element.remove())
  const cards = [...source.querySelectorAll('.map-node, .topic-card')]
  const left = Math.min(0, ...cards.map((element) => element.offsetLeft - 64))
  const top = Math.min(0, ...cards.map((element) => element.offsetTop - 64))
  const width = Math.ceil(Math.max(source.offsetWidth, ...cards.map((element) => element.offsetLeft + element.offsetWidth + 64)) - left)
  const height = Math.ceil(Math.max(source.offsetHeight, ...cards.map((element) => element.offsetTop + element.offsetHeight + 64)) - top)
  // Limit bitmap memory without cropping cards on large boards.
  const scale = Math.min(2, 8192 / width, 8192 / height, Math.sqrt(24000000 / (width * height)))
  Object.assign(copy.style, { transform: 'none', left: `${-left}px`, top: `${-top}px` })
  // Computed logical inset properties can override the physical export origin.
  for (const key of ['inset', 'inset-inline', 'inset-block', 'inset-inline-start', 'inset-inline-end', 'inset-block-start', 'inset-block-end']) copy.style.removeProperty(key)
  Object.assign(copy.style, { left: `${-left}px`, top: `${-top}px`, right: 'auto', bottom: 'auto' })
  const wrapper = document.createElement('div')
  wrapper.setAttribute('xmlns', 'http://www.w3.org/1999/xhtml')
  const background = getComputedStyle(board)
  Object.assign(wrapper.style, { position: 'relative', width: `${width}px`, height: `${height}px`, overflow: 'hidden', backgroundColor: background.backgroundColor, backgroundImage: background.backgroundImage, backgroundSize: '24px 24px' })
  wrapper.append(copy)
  const xml = new XMLSerializer().serializeToString(wrapper)
  const image = new Image()
  image.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}"><foreignObject width="100%" height="100%">${xml}</foreignObject></svg>`)}`
  await image.decode()
  const canvas = document.createElement('canvas')
  canvas.width = Math.max(1, Math.round(width * scale))
  canvas.height = Math.max(1, Math.round(height * scale))
  const context = canvas.getContext('2d')
  if (!context) throw new Error('이 브라우저에서는 이미지 저장을 지원하지 않습니다.')
  context.drawImage(image, 0, 0, canvas.width, canvas.height)
  const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/png'))
  if (!blob) throw new Error('이미지를 만들지 못했습니다. 다시 시도해 주세요.')
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  const title = source.querySelector('.topic-card h3')?.textContent || '아이디어 보드'
  link.download = `${title.replace(/[<>:"/\\|?*]/g, '_').slice(0, 80)}.png`
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 60000)
}
