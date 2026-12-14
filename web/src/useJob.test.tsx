import { renderHook, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { useJob } from './useJob'

const base = { id: 'j1', pages_total: 3, mock: true, model: 'MOCK', ocr: 'vision', result: null, usage: null, usd: null, error: null }

afterEach(() => vi.restoreAllMocks())

it('polls until the job is done, then stops', async () => {
  const states = [
    { ...base, status: 'running', pages_done: 1 },
    { ...base, status: 'running', pages_done: 2 },
    { ...base, status: 'done', pages_done: 3, result: [] },
  ]
  const fetchMock = vi.fn(async () => ({ ok: true, json: async () => states.shift() ?? states[0] }))
  vi.stubGlobal('fetch', fetchMock)
  const { result } = renderHook(() => useJob('j1', 5))
  await waitFor(() => expect(result.current.job?.status).toBe('done'))
  expect(fetchMock).toHaveBeenCalledTimes(3)
  await new Promise((r) => setTimeout(r, 30))
  expect(fetchMock).toHaveBeenCalledTimes(3)
})

it('surfaces a fetch failure and stops polling', async () => {
  const fetchMock = vi.fn(async () => ({ ok: false, status: 500, json: async () => ({}) }))
  vi.stubGlobal('fetch', fetchMock)
  const { result } = renderHook(() => useJob('j1', 5))
  await waitFor(() => expect(result.current.error).toMatch(/500/))
  expect(fetchMock).toHaveBeenCalledTimes(1)
})
