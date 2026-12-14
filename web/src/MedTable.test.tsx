import { fireEvent, render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import type { Medication } from './api'
import { MedTable } from './MedTable'

const meds: Medication[] = [
  { medication: 'simvastatin', dose: '20 mg', frequency: 'at bedtime', start_date: '2023-05-09',
    prescriber: 'Brian Cummerata', status: 'active', pages: [2, 4], evidence: [] },
  { medication: 'amlodipine', dose: '2.5 mg', frequency: 'once daily', start_date: null,
    prescriber: null, status: 'discontinued', pages: [3], evidence: [] },
]

it('renders one row per regimen with pages and dashes for nulls', () => {
  render(<MedTable meds={meds} selected={null} onSelect={() => {}} />)
  expect(screen.getAllByRole('row')).toHaveLength(3)
  expect(screen.getByText('2, 4')).toBeInTheDocument()
  expect(screen.getAllByText('-')).toHaveLength(2)
})

it('reports the clicked row index', () => {
  const onSelect = vi.fn()
  render(<MedTable meds={meds} selected={null} onSelect={onSelect} />)
  fireEvent.click(screen.getByText('amlodipine'))
  expect(onSelect).toHaveBeenCalledWith(1)
})

it('shows an empty message', () => {
  render(<MedTable meds={[]} selected={null} onSelect={() => {}} />)
  expect(screen.getByText('No medications found.')).toBeInTheDocument()
})
