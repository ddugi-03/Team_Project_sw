// UI-only fields stay in the board; API requests use the shared card contract.
export function toApiIdea(idea) {
  return {
    id: idea.id,
    title: idea.title,
    description: idea.description,
    tags: idea.tags || [],
    parent_ids: idea.parent_ids || idea.parentIds || [],
  }
}
