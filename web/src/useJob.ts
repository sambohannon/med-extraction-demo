import { useEffect, useState } from 'react'
import { getJob, type Job } from './api'

export function useJob(id: string | null, intervalMs = 500) {
  const [job, setJob] = useState<Job | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!id) return
    let stop = false
    let timer: ReturnType<typeof setTimeout>
    setJob(null)
    setError(null)
    const poll = async () => {
      try {
        const j = await getJob(id)
        if (stop) return
        setJob(j)
        if (j.status === 'done' || j.status === 'error') return
      } catch (e) {
        if (stop) return
        setError((e as Error).message)
        return
      }
      timer = setTimeout(poll, intervalMs)
    }
    poll()
    return () => {
      stop = true
      clearTimeout(timer)
    }
  }, [id, intervalMs])

  return { job, error }
}
