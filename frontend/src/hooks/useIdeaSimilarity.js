import { useEffect, useRef, useState } from 'react'
import { checkIdeaSimilarity } from '../utils/checkIdeaSimilarity'

const emptyMatches = new Map()

// Keep request lifetime and stale-board handling separate from canvas layout.
export function useIdeaSimilarity(ideas) {
  const cache = useRef(new Map())
  const [attempt, setAttempt] = useState(0)
  const [result, setResult] = useState(null)
  const needsCheck = ideas.some((idea, index) => index > 0 && idea.parentIds?.length)
  const finished = result?.ideas === ideas && result.attempt === attempt

  useEffect(() => {
    if (!needsCheck) return
    return checkIdeaSimilarity(ideas, (matches, scores) => {
      setResult({ ideas, attempt, failed: matches === null, matches: matches ?? emptyMatches, scores })
    }, { cache: cache.current })
  }, [ideas, needsCheck, attempt])

  return {
    isChecking: needsCheck && !finished,
    failed: needsCheck && finished && result.failed,
    matches: finished ? result.matches : emptyMatches,
    scores: finished ? result.scores : undefined,
    retry: () => { cache.current.clear(); setAttempt((value) => value + 1) },
  }
}
