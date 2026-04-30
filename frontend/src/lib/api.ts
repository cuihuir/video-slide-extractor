import type { BatchRecord, RunRecord, SlideList } from '../types'

async function parseJson<T>(response: Response): Promise<T> {
  const data = await response.json()
  if (!response.ok) {
    const detail = typeof data.detail === 'string' ? data.detail : '请求失败'
    throw new Error(detail)
  }
  return data as T
}

export async function createRun(formData: FormData): Promise<RunRecord> {
  return parseJson<RunRecord>(await fetch('/api/runs', { method: 'POST', body: formData }))
}

export async function getRun(runId: string): Promise<RunRecord> {
  return parseJson<RunRecord>(await fetch(`/api/runs/${runId}`))
}

export async function createBatch(formData: FormData): Promise<BatchRecord> {
  return parseJson<BatchRecord>(await fetch('/api/batches', { method: 'POST', body: formData }))
}

export async function getBatch(batchId: string): Promise<BatchRecord> {
  return parseJson<BatchRecord>(await fetch(`/api/batches/${batchId}`))
}

export async function getSlides(runId: string): Promise<SlideList> {
  return parseJson<SlideList>(await fetch(`/api/runs/${runId}/slides`))
}

export async function rebuildPdf(runId: string, slides: string[]): Promise<RunRecord> {
  return parseJson<RunRecord>(
    await fetch(`/api/runs/${runId}/rebuild-pdf`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ slides }),
    }),
  )
}
