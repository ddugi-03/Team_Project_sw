const normalize = (text) => text.normalize('NFKC').toLowerCase().trim()
const words = (text) => normalize(text).match(/[\p{L}\p{N}]{2,}/gu) ?? []
const ratio = (overlap, first, second) => (2 * overlap) / (first.size + second.size || 1)

function overlapCount(first, second) {
  const [smaller, larger] = first.size <= second.size ? [first, second] : [second, first]
  let count = 0
  for (const word of smaller) {
    if (larger.has(word)) count += 1
  }
  return count
}

function terms(idea) {
  return {
    title: normalize(idea.title),
    tags: new Set(idea.tags.map(normalize).filter(Boolean)),
    words: new Set(words(`${idea.title} ${idea.description}`)),
  }
}

function similarity(first, second) {
  if (first.title && first.title === second.title) return 3
  const tagCount = overlapCount(first.tags, second.tags)
  const wordCount = overlapCount(first.words, second.words)
  const textScore = ratio(wordCount, first.words, second.words)
  if (tagCount < 2 && !(wordCount >= 3 && textScore >= (tagCount ? 0.25 : 0.4))) return 0
  return textScore + ratio(tagCount, first.tags, second.tags)
}

export function findSimilarIdeas(ideas) {
  const comparisons = new Map()
  const previous = []
  for (const idea of ideas) {
    const current = terms(idea)
    if (idea.parentIds?.length) {
      let bestScore = 0
      for (const candidate of previous) {
        const score = similarity(current, candidate.terms)
        if (score > bestScore) {
          bestScore = score
          comparisons.set(idea.id, candidate.id)
        }
      }
    }
    previous.push({ id: idea.id, terms: current })
  }
  return comparisons
}

export function sharedTagLabels(first, second) {
  const firstKeys = new Set(first.map(normalize).filter(Boolean))
  const secondKeys = new Set(second.map(normalize).filter(Boolean))
  return new Set([...first, ...second].filter((tag) => {
    const key = normalize(tag)
    return firstKeys.has(key) && secondKeys.has(key)
  }))
}
