import { describe, expect, it } from 'vitest'
import { similarIndices } from './similar'

const entries = [
  { phrase: 'a', explanation: 'Chê kẻ vô ơn, được giúp đỡ rồi quay lưng' },
  { phrase: 'b', explanation: 'Khuyên chăm chỉ học hành' },
  { phrase: 'c', explanation: 'Kẻ vô ơn bạc nghĩa' },
]

describe('similarIndices', () => {
  it('ranks explanations by shared meaningful words', () => {
    expect(similarIndices('người vô ơn quay lưng', entries, new Set())).toEqual([0, 2])
  })

  it('skips excluded entries and one-word queries', () => {
    expect(similarIndices('vô ơn', entries, new Set([0]))).toEqual([2])
    expect(similarIndices('học', entries, new Set())).toEqual([])
  })
})
