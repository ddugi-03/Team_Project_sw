import axios from 'axios'
import { toApiIdea } from '../utils/apiIdea'

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000',
  timeout: 240000,
})

export const requestIdeas = async (params) => {
  const { data } = await api.post('/api/v1/generate', params)
  return data
}

export const requestCombination = async (ideas, direction, conditions = {}) => {
  const condition = direction?.trim()
  const { data } = await api.post('/api/v1/combine', {
    ...conditions,
    selected_ideas: ideas.map(toApiIdea),
    ...(condition ? { direction: condition } : {}),
    ...(import.meta.env.VITE_DEMO_MODE === 'true' ? { count: 1 } : {}),
  })
  return data
}

export const requestBoardExport = async (board) => {
  const { data } = await api.post('/api/v1/board/export', board)
  return data
}

export const requestBoardValidation = async (board) => {
  const { data } = await api.post('/api/v1/board/validate', board)
  return data
}

export const requestSimilarity = async (payload, signal) => {
  const { data } = await api.post('/api/v1/similarity', payload, { signal, timeout: 30000 })
  return data
}

export const requestSourceReview = async (ideas, result, signal) => {
  const { data } = await api.post('/api/v1/review', {
    selected_ideas: ideas.map(toApiIdea), result: toApiIdea(result),
  }, { signal })
  return data
}

export const requestSavedBoards = async (offset = 0) => (await api.get('/api/v1/boards', { params: { limit: 50, offset }, timeout: 10000 })).data
export const requestSavedBoard = async (id) => (await api.get(`/api/v1/boards/${encodeURIComponent(id)}`, { timeout: 10000 })).data
export const requestSaveBoard = async (document, id, revision, clientId, signal) => id
  ? (await api.put(`/api/v1/boards/${encodeURIComponent(id)}`, { document, expected_revision: revision }, { signal, timeout: 15000 })).data
  : (await api.post('/api/v1/boards', document, { signal, timeout: 15000, ...(clientId ? { headers: { 'X-Client-Board-ID': clientId } } : {}) })).data
export const requestDeleteBoard = async (id, revision) => api.delete(`/api/v1/boards/${encodeURIComponent(id)}`, { params: { expected_revision: revision }, timeout: 15000 })
