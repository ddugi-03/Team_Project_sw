import { requestSimilarity } from '../services/api'
import { toApiIdea } from './apiIdea'
import { similarityThreshold, similarityTopK } from './similaritySettings'

// Sequential requests avoid flooding the local model. Cancellation discards old boards.
export function checkIdeaSimilarity(ideas, onComplete, { cache = new Map() } = {}) {
  const controller = new AbortController()
  const run = async () => {
    const matches = new Map()
    const scores = new Map()
    for (let i = 0; i < ideas.length; i++) {
      const target = toApiIdea(ideas[i])
      if (target.parent_ids.length < 2) continue
      const candidates = ideas.slice(0, i).map(toApiIdea).filter((item) =>
        item.parent_ids.length >= 2 && !target.parent_ids.includes(item.id))
      if (!candidates.length) continue
      const payload = { target, candidates, threshold: similarityThreshold, top_k: similarityTopK }
      const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(JSON.stringify(payload)))
      const key = Array.from(new Uint8Array(digest), (value) => value.toString(16).padStart(2, '0')).join('')
      if (controller.signal.aborted) return
      const saved = cache.get(key)
      const fresh = saved && Date.now() - saved.at < 60000
      const result = fresh ? saved.result : await requestSimilarity(payload, controller.signal)
      if (controller.signal.aborted) return
      if (result.status === 'unavailable') throw new Error('EMBEDDING_UNAVAILABLE')
      if (!['checked', 'no_candidates'].includes(result.status)) throw new Error('INVALID_RESPONSE')
      if (result.status === 'checked' && !fresh) {
        cache.set(key, { at: Date.now(), result })
        if (cache.size > 500) cache.delete(cache.keys().next().value)
      }
      const best = result.matches?.[0]
      if (best?.is_similar) {
        if (!candidates.some((item) => item.id === best.idea_id) || !Number.isFinite(best.score)) throw new Error('INVALID_MATCH')
        matches.set(target.id, best.idea_id)
        scores.set(target.id, best.score)
      }
    }
    if (!controller.signal.aborted) onComplete(matches, scores)
  }
  run().catch(() => { if (!controller.signal.aborted) onComplete(null) })
  return () => controller.abort()
}
