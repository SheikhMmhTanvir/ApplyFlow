import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import CompaniesPage from '@/pages/Companies'
import { renderWithProviders } from '@/test/utils'

describe('Company Directory page', () => {
  it('lists companies by category with careers, website and job search links', async () => {
    renderWithProviders(<CompaniesPage />)
    expect(screen.getByRole('heading', { level: 1, name: 'Company Directory' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 2, name: /Banks & finance/ })).toBeInTheDocument()
    const links = screen.getByLabelText('Pathao links')
    expect(within(links).getByRole('link', { name: /Careers/ })).toHaveAttribute('href', 'https://career.pathao.com')
    expect(within(links).getByRole('link', { name: /Website/ })).toHaveAttribute('target', '_blank')
    expect(within(links).getByRole('link', { name: /LinkedIn jobs/ })).toHaveAttribute('href', expect.stringContaining('keywords=Pathao'))
  })

  it('searches and filters by category', async () => {
    renderWithProviders(<CompaniesPage />)
    await userEvent.click(screen.getByRole('button', { name: /Banks & finance/ }))
    expect(screen.queryByText('Brain Station 23')).not.toBeInTheDocument()
    expect(screen.getByText('Dutch-Bangla Bank')).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Search companies'), 'no such company')
    expect(screen.getByText('No companies match')).toBeInTheDocument()
  })
})
