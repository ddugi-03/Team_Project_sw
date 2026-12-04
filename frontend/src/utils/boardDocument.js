export function toBoardDocument(state) {
  return {
    format: 'idea-note-board', schema_version: 1, topic: state.topic,
    ideas: state.ideas.map((idea) => ({
      id: idea.id, title: idea.title, description: idea.description, tags: idea.tags,
      parent_ids: idea.parentIds ?? idea.parent_ids ?? [],
      ...(idea.combination_review ? { combination_review: idea.combination_review } : {}),
    })),
    positions: state.positions,
  }
}

export function fromBoardDocument(board) {
  return {
    topic: board.topic,
    ideas: board.ideas.map(({ parent_ids, ...idea }) => ({
      ...idea, parentIds: parent_ids.length ? parent_ids : undefined,
    })),
    positions: board.positions,
  }
}

export function checkSavedMetadata(saved) {
  if (typeof saved?.id !== 'string' || !saved.id.trim() || !Number.isSafeInteger(saved.revision) || saved.revision < 1) {
    throw new Error('저장 결과를 확인하지 못했습니다. 현재 작업은 유지됩니다.')
  }
  return saved
}
