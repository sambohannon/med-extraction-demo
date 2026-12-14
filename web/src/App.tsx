import { useState, type FormEvent } from 'react'
import { createJob } from './api'
import { MedTable } from './MedTable'
import { useJob } from './useJob'

export default function App() {
  const [jobId, setJobId] = useState<string | null>(null)
  const [formError, setFormError] = useState<string | null>(null)
  const [selected, setSelected] = useState<number | null>(null)
  const { job, error } = useJob(jobId)

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form = new FormData(e.currentTarget)
    form.set('mock', String(form.get('mock') === 'on'))
    setFormError(null)
    setSelected(null)
    try {
      setJobId(await createJob(form))
    } catch (err) {
      setFormError((err as Error).message)
    }
  }

  const meds = job?.result ?? []
  const med = selected !== null ? meds[selected] : null
  const running = job && (job.status === 'queued' || job.status === 'running')

  return (
    <main>
      <h1>Medication extraction demo</h1>
      <p className="muted">Synthetic case files only. Do not upload real patient data.</p>
      <form onSubmit={submit}>
        <input type="file" name="file" accept="application/pdf" required />
        <label>
          Model
          <select name="model" defaultValue="sonnet">
            <option value="sonnet">Sonnet 5.5</option>
            <option value="haiku">Haiku 5.5</option>
          </select>
        </label>
        <label>
          Scanned pages
          <select name="ocr" defaultValue="vision">
            <option value="vision">Claude vision</option>
            <option value="rapidocr">RapidOCR text</option>
          </select>
        </label>
        <label>
          <input type="checkbox" name="mock" /> No API call (replay a recorded run)
        </label>
        <button type="submit" disabled={!!running}>Extract</button>
      </form>
      {(formError || error || job?.error) && <p className="error">{formError ?? error ?? `Job failed: ${job?.error}`}</p>}
      {job && (
        <section>
          {job.mock && (
            <p className="banner">
              {job.replay
                ? `REPLAY: a recorded real ${job.model} run on this sample file, not a live call. Cost shown is what that run cost.`
                : 'MOCK: replayed fixtures built from the labels, not model output.'}
            </p>
          )}
          {running && (
            <progress aria-label="progress" value={job.pages_done} max={Math.max(job.pages_total, 1)} />
          )}
          <p className="muted">
            {job.status} {job.pages_done}/{job.pages_total} pages
            {job.status === 'done' && job.usage &&
              ` | ${job.model} | ${job.usage.input_tokens + job.usage.output_tokens} tokens | $${(job.usd ?? 0).toFixed(4)}`}
          </p>
          {job.status === 'done' && <MedTable meds={meds} selected={selected} onSelect={setSelected} />}
        </section>
      )}
      {med && job && (
        <section className="detail">
          <h2>{med.medication} {med.dose}</h2>
          <ul>
            {med.evidence.map((ev, i) => (
              <li key={i}>
                p.{ev.page}: <q>{ev.quote}</q>
              </li>
            ))}
          </ul>
          <div className="pages">
            {med.pages.map((n) => (
              <img key={n} src={`/jobs/${job.id}/pages/${n}.png`} alt={`page ${n}`} />
            ))}
          </div>
        </section>
      )}
    </main>
  )
}
