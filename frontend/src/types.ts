export type RunStatus = 'queued' | 'running' | 'completed' | 'failed'

export interface RunRecord {
  run_id: string
  batch_id: string | null
  status: RunStatus
  input: string
  filename: string
  output_dir: string
  pdf_path: string
  slide_count: number | null
  error: string | null
  pdf_url: string | null
  review_url: string | null
}

export interface BatchRecord {
  batch_id: string
  total: number
  queued: number
  running: number
  completed: number
  failed: number
  runs: RunRecord[]
}

export interface SlideItem {
  filename: string
  url: string
  active: boolean
  order: number | null
}

export interface SlideList {
  slides: SlideItem[]
}
