export function affectedCardIds(ideas, id) {
  if (!ideas.some((idea) => idea.id === id)) return new Set()
  const children = new Map()
  for (const idea of ideas) {
    for (const parent of idea.parentIds ?? idea.parent_ids ?? []) {
      if (!children.has(parent)) children.set(parent, [])
      children.get(parent).push(idea.id)
    }
  }
  const ids = new Set([id])
  const queue = [id]
  for (let index = 0; index < queue.length; index++) {
    for (const child of children.get(queue[index]) ?? []) {
      if (!ids.has(child)) { ids.add(child); queue.push(child) }
    }
  }
  return ids
}

export function cleanCardEdit(changes) {
  if (typeof changes?.title !== 'string' || typeof changes?.description !== 'string' || !Array.isArray(changes.tags)) {
    throw new Error('카드 내용을 확인해 주세요.')
  }
  const title = changes.title.trim()
  const description = changes.description.trim()
  if (!title || !description) throw new Error('제목과 설명을 입력해 주세요.')
  if (title.length > 500 || description.length > 4000) throw new Error('제목은 500자, 설명은 4,000자까지 입력해 주세요.')
  if (changes.tags.some((tag) => typeof tag !== 'string' || !tag.trim() || tag.trim().length > 100)) throw new Error('태그는 각각 1~100자로 입력해 주세요.')
  const tags = [...new Set(changes.tags.map((tag) => tag.trim()))]
  if (tags.length > 50) throw new Error('태그는 최대 50개까지 입력해 주세요.')
  return { title, description, tags }
}
