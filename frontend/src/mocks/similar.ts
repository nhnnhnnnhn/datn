import { normalize } from '@/lib/text'
import type { SearchEntry } from './idiomStore'

// Common words that say nothing about meaning (already without diacritics)
const STOP = new Set(['la', 'cua', 'va', 'co', 'duoc', 'cho', 'nhung', 'cac', 'mot', 'nguoi', 'thi', 'ma', 'de', 'voi', 'khi', 'nhu', 'khong', 'cung', 'rat', 'noi', 've'])

const words = (text: string) => normalize(text).split(/[^\p{L}\p{N}]+/u).filter((w) => w.length >= 2 && !STOP.has(w))

/**
 * Offline stand-in for the backend's embedding search: idioms whose explanation
 * shares at least two meaningful words with the query, most shared first.
 * Returns indices into `entries`.
 */
export function similarIndices(query: string, entries: SearchEntry[], exclude: Set<number>, limit = 5): number[] {
  const q = new Set(words(query))
  if (q.size < 2) return []
  return entries
    .map((entry, i) => {
      const own = new Set(words(entry.explanation))
      let shared = 0
      for (const w of q) if (own.has(w)) shared++
      return { i, shared }
    })
    .filter(({ i, shared }) => shared >= 2 && !exclude.has(i))
    .sort((a, b) => b.shared - a.shared || a.i - b.i)
    .slice(0, limit)
    .map(({ i }) => i)
}
