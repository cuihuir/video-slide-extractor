export type RunStatus = 'queued' | 'running' | 'completed' | 'failed'

export interface RunRecord {
  run_id: string
  status: RunStatus
  input: string
  output_dir: string
  pdf_path: string
  slide_count: number | null
  error: string | null
  pdf_url: string | null
  review_url: string | null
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
