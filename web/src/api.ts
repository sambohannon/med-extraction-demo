export type Evidence = { page: number; quote: string }
export type Medication = {
  medication: string
  dose: string
  frequency: string
  start_date: string | null
  prescriber: string | null
  status: 'active' | 'discontinued'
  pages: number[]
  evidence: Evidence[]
}
export type Job = {
  id: string
  status: 'queued' | 'running' | 'done' | 'error'
  pages_done: number
  pages_total: number
  mock: boolean
  replay?: boolean
  model: string
  ocr: string
  result: Medication[] | null
  usage: { calls: number; input_tokens: number; output_tokens: number } | null
  usd: number | null
  error: string | null
}

export async function createJob(form: FormData): Promise<string> {
  const r = await fetch('/jobs', { method: 'POST', body: form })
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? `upload failed (${r.status})`)
  return (await r.json()).id
}

export async function getJob(id: string): Promise<Job> {
  const r = await fetch(`/jobs/${id}`)
  if (!r.ok) throw new Error(`status check failed (${r.status})`)
  return r.json()
}
