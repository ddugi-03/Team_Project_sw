export function checkIdeaSimilarity(ideas, onComplete) {
  let worker
  let active = true

  const stop = () => {
    if (!active) return
    active = false
    worker?.terminate()
  }
  const complete = (matches) => {
    if (!active) return
    stop()
    onComplete(matches)
  }

  try {
    worker = new Worker(new URL('./ideaSimilarity.worker.js', import.meta.url), { type: 'module' })
    worker.onmessage = ({ data }) => complete(data instanceof Map ? data : null)
    worker.onmessageerror = () => complete(null)
    worker.onerror = (event) => {
      event.preventDefault()
      complete(null)
    }
    worker.postMessage(ideas)
  } catch {
    queueMicrotask(() => complete(null))
  }

  return stop
}
