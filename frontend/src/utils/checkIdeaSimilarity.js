import { requestSimilarity } from '../services/api'

// Sequential requests avoid flooding the local model. Cancellation discards old boards.
export function checkIdeaSimilarity(ideas, onComplete) {
  const controller = new AbortController()
  const card = (idea) => ({ id: idea.id, title: idea.title, description: idea.description,
    tags: idea.tags || [], parent_ids: idea.parentIds || idea.parent_ids || [] })
  const run = async () => {
    const matches = new Map()
    const scores = new Map()
    for (let i = 0; i < ideas.length; i++) {
      const target = card(ideas[i])
      if (target.parent_ids.length < 2) continue
      const candidates = ideas.slice(0, i).map(card).filter((item) =>
        item.parent_ids.length >= 2 && !target.parent_ids.includes(item.id))
      if (!candidates.length) continue
      const result = await requestSimilarity({ target, candidates, threshold: 0.65, top_k: 1 }, controller.signal)
      if (controller.signal.aborted) return
      if (result.status === 'unavailable') throw new Error('EMBEDDING_UNAVAILABLE')
      if (!['checked', 'no_candidates'].includes(result.status)) throw new Error('INVALID_RESPONSE')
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
