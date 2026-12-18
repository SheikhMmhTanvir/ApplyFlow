import { fireEvent, render, screen, within } from '@testing-library/react'
import { useState } from 'react'
import { describe, expect, it } from 'vitest'

import { cleanSections, ResumeSectionsEditor, type Sections, sectionsFrom } from './ResumeSectionsEditor'

describe('ResumeSectionsEditor', () => {
  it('reads parsed data and cleans lists before saving', () => {
    const s = sectionsFrom({ education: [{ institution: ' BUET ', end_year: 2024 }], projects: 'bad', experience: [{ title: 'Dev', highlights: ['a', ' ', 'b '] }] })
    expect(s.projects).toEqual([])
    const clean = cleanSections(s)
    expect(clean.education[0].institution).toBe('BUET')
    expect(clean.experience[0].highlights).toEqual(['a', 'b'])
  })

  it('edits, adds and removes entries as a form instead of JSON', () => {
    let latest: Sections | undefined
    function Harness() {
      const [v, setV] = useState<Sections>(sectionsFrom({ experience: [{ title: 'Intern', company: 'Acme' }] }))
      latest = v
      return <ResumeSectionsEditor value={v} onChange={setV} />
    }
    render(<Harness />)
    fireEvent.click(screen.getByRole('button', { name: /Intern at Acme/ }))
    fireEvent.change(screen.getByLabelText('Job title'), { target: { value: 'Backend Intern' } })
    expect(latest?.experience[0].title).toBe('Backend Intern')
    fireEvent.click(screen.getByRole('button', { name: /Add education/ }))
    fireEvent.change(screen.getByLabelText('End year'), { target: { value: '2025' } })
    expect(latest?.education[0].end_year).toBe(2025)
    fireEvent.click(within(screen.getByRole('region', { name: 'Work experience' })).getByRole('button', { name: /Remove/ }))
    expect(latest?.experience).toHaveLength(0)
  })
})
