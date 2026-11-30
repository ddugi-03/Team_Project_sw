import { findSimilarIdeas } from './ideaSimilarity.js'

self.onmessage = ({ data }) => {
  self.postMessage(findSimilarIdeas(data))
}
