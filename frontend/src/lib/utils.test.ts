import { describe, expect, it } from 'vitest'

import { label } from '@/lib/utils'

describe('label', () => {
  it('title-cases snake_case values', () => {
    expect(label('ready_to_apply')).toBe('Ready To Apply')
    expect(label('greenhouse')).toBe('Greenhouse')
  })

  it('spells brand names and acronyms correctly', () => {
    expect(label('smartrecruiters')).toBe('SmartRecruiters')
    expect(label('rss')).toBe('RSS')
    expect(label('json_api')).toBe('JSON API')
  })
})
