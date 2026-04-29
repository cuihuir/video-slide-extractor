from __future__ import annotations

import re
import shutil
import traceback
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse

from .config import ProcessingConfig, parse_roi
from .pipeline import run_pipeline


PipelineRunner = Callable[[ProcessingConfig], object]
Clock = Callable[[], str]


@dataclass
class RunRecord:
    run_id: str
    status: str
    input_path: Path
    output_dir: Path
    pdf_path: Path
    slide_count: int | None = None
    error: str | None = None

    def to_dict(self) -> dict:
        return {
            "run_id": self.run_id,
            "status": self.status,
            "input": str(self.input_path),
            "output_dir": str(self.output_dir),
            "pdf_path": str(self.pdf_path),
            "slide_count": self.slide_count,
            "error": self.error,
            "pdf_url": f"/api/runs/{self.run_id}/pdf" if self.status == "completed" else None,
        }


@dataclass
class RunManager:
    runs_dir: Path = Path("outputs/runs")
    runner: PipelineRunner = run_pipeline
    clock: Clock = field(default_factory=lambda: lambda: datetime.now().strftime("%Y%m%d-%H%M%S"))
    run_in_background: bool = True

    def __post_init__(self) -> None:
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        self._records: dict[str, RunRecord] = {}
        self._executor = ThreadPoolExecutor(max_workers=1)

    def create_run(
        self,
        video: UploadFile,
        roi: str | None,
        frame_interval: float,
        similarity_threshold: float,
        min_cluster_seconds: float,
        change_confirmations: int,
        ocr_mode: str,
        ocr_sample_interval: float,
        min_sharpness: float,
        debug: bool,
    ) -> RunRecord:
        filename = Path(video.filename or "video.mp4").name
        stem = _slugify(Path(filename).stem) or "video"
        run_id = self._unique_run_id(f"{self.clock()}-{stem}")
        run_dir = self.runs_dir / run_id
        input_dir = run_dir / "input"
        input_dir.mkdir(parents=True, exist_ok=False)
        input_path = input_dir / filename
        with input_path.open("wb") as target:
            shutil.copyfileobj(video.file, target)

        parsed_roi = parse_roi(roi) if roi else None
        config = ProcessingConfig.from_paths(
            input_path=input_path,
            output_dir=run_dir,
            roi=parsed_roi,
            frame_interval=frame_interval,
            similarity_threshold=similarity_threshold,
            min_cluster_seconds=min_cluster_seconds,
            change_confirmations=change_confirmations,
            debug=debug,
            min_sharpness=min_sharpness,
            ocr_mode=ocr_mode,
            ocr_sample_interval=ocr_sample_interval,
        )
        record = RunRecord(
            run_id=run_id,
            status="queued",
            input_path=input_path,
            output_dir=run_dir,
            pdf_path=config.pdf_path,
        )
        self._records[run_id] = record
        if self.run_in_background:
            self._executor.submit(self._run, run_id, config)
        else:
            self._run(run_id, config)
        return record

    def get(self, run_id: str) -> RunRecord:
        record = self._records.get(run_id)
        if record is None:
            raise KeyError(run_id)
        return record

    def _run(self, run_id: str, config: ProcessingConfig) -> None:
        record = self._records[run_id]
        record.status = "running"
        try:
            result = self.runner(config)
        except Exception as exc:
            record.status = "failed"
            record.error = f"{exc}\n{traceback.format_exc()}"
            return
        record.status = "completed"
        record.slide_count = int(getattr(result, "slide_count", 0))
        record.pdf_path = config.pdf_path

    def _unique_run_id(self, base: str) -> str:
        candidate = base
        suffix = 2
        while (self.runs_dir / candidate).exists() or candidate in self._records:
            candidate = f"{base}-{suffix}"
            suffix += 1
        return candidate


def create_app(manager: RunManager | None = None) -> FastAPI:
    manager = manager or RunManager()
    app = FastAPI(title="video2pdf")

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        return INDEX_HTML

    @app.post("/api/runs")
    def create_run(
        video: UploadFile = File(...),
        roi: str | None = Form(default=None),
        frame_interval: float = Form(default=1.0),
        similarity_threshold: float = Form(default=250.0),
        min_cluster_seconds: float = Form(default=0.0),
        change_confirmations: int = Form(default=1),
        ocr: str = Form(default="auto"),
        ocr_sample_interval: float = Form(default=10.0),
        min_sharpness: float = Form(default=500.0),
        debug: bool = Form(default=True),
    ) -> dict:
        try:
            record = manager.create_run(
                video=video,
                roi=roi,
                frame_interval=frame_interval,
                similarity_threshold=similarity_threshold,
                min_cluster_seconds=min_cluster_seconds,
                change_confirmations=change_confirmations,
                ocr_mode=ocr,
                ocr_sample_interval=ocr_sample_interval,
                min_sharpness=min_sharpness,
                debug=debug,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return record.to_dict()

    @app.get("/api/runs/{run_id}")
    def get_run(run_id: str) -> dict:
        try:
            return manager.get(run_id).to_dict()
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="run not found") from exc

    @app.get("/api/runs/{run_id}/pdf")
    def get_pdf(run_id: str):
        try:
            record = manager.get(run_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="run not found") from exc
        if record.status != "completed" or not record.pdf_path.exists():
            raise HTTPException(status_code=404, detail="pdf is not ready")
        return FileResponse(record.pdf_path, media_type="application/pdf", filename=record.pdf_path.name)

    return app


def _slugify(value: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", value).strip("-._")
    return slug[:80]


INDEX_HTML = """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>视频转 PDF</title>
  <style>
    :root { color-scheme: light; --ink:#1d2433; --muted:#647084; --line:#d9dde7; --accent:#0f766e; --bg:#f6f7f9; }
    * { box-sizing: border-box; }
    body { margin:0; font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; color:var(--ink); background:var(--bg); }
    main { max-width: 980px; margin: 0 auto; padding: 32px 20px 48px; }
    header { display:flex; justify-content:space-between; align-items:end; gap:20px; margin-bottom: 24px; }
    h1 { margin:0; font-size: 28px; letter-spacing: 0; }
    .sub { color:var(--muted); margin-top:6px; }
    form { background:#fff; border:1px solid var(--line); border-radius:8px; padding:20px; display:grid; gap:16px; }
    .grid { display:grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap:14px; }
    label { display:grid; gap:6px; font-size:13px; color:var(--muted); }
    input, select { width:100%; border:1px solid var(--line); border-radius:6px; padding:10px 11px; font:inherit; color:var(--ink); background:#fff; }
    input[type=file] { padding:8px; }
    button { border:0; border-radius:6px; padding:11px 16px; font:inherit; background:var(--accent); color:#fff; cursor:pointer; }
    button:disabled { opacity:.55; cursor:not-allowed; }
    .row { display:flex; gap:12px; align-items:center; justify-content:space-between; }
    .status { margin-top:18px; background:#fff; border:1px solid var(--line); border-radius:8px; padding:16px; min-height:76px; }
    .status strong { text-transform: uppercase; font-size:12px; letter-spacing:.04em; color:var(--muted); }
    .links { display:flex; gap:12px; flex-wrap:wrap; margin-top:10px; }
    a { color:var(--accent); text-decoration:none; font-weight:600; }
    code { background:#eef1f5; padding:2px 5px; border-radius:4px; }
    @media (max-width: 760px) { .grid { grid-template-columns: 1fr; } header, .row { align-items:stretch; flex-direction:column; } }
  </style>
</head>
<body>
<main>
  <header>
    <div>
      <h1>视频转 PDF</h1>
      <div class="sub">抽取课件页，避开人手遮挡，使用 OCR 辅助去重和补拆页。</div>
    </div>
  </header>
  <form id="runForm">
    <label>课程视频 <input name="video" type="file" accept="video/*" required></label>
    <div class="grid">
      <label>课件区域 ROI <input name="roi" value="20,90,950,540" placeholder="x,y,w,h"></label>
      <label>抽帧间隔秒 <input name="frame_interval" type="number" step="0.5" min="0.5" value="1"></label>
      <label>换页阈值 <input name="similarity_threshold" type="number" step="10" value="250"></label>
      <label>最短页秒数 <input name="min_cluster_seconds" type="number" step="0.5" min="0" value="0"></label>
      <label>换页确认数 <input name="change_confirmations" type="number" min="1" value="1"></label>
      <label>OCR <select name="ocr"><option value="auto">自动</option><option value="require">必须启用</option><option value="off">关闭</option></select></label>
      <label>OCR 间隔秒 <input name="ocr_sample_interval" type="number" step="1" min="1" value="10"></label>
      <label>清晰度阈值 <input name="min_sharpness" type="number" step="50" min="0" value="500"></label>
    </div>
    <div class="row">
      <span class="sub">每次运行都会保存到 <code>outputs/runs/时间-文件名</code>，便于追溯比较。</span>
      <button id="submitBtn" type="submit">开始处理</button>
    </div>
  </form>
  <section class="status" id="statusBox">
    <strong>状态</strong>
    <div class="sub">等待上传视频。</div>
  </section>
</main>
<script>
const form = document.getElementById('runForm');
const button = document.getElementById('submitBtn');
const statusBox = document.getElementById('statusBox');
let timer = null;

function render(data) {
  const status = data.status || 'unknown';
  const error = data.error ? `<pre>${data.error.replace(/[<>&]/g, s => ({'<':'&lt;','>':'&gt;','&':'&amp;'}[s]))}</pre>` : '';
  const links = status === 'completed'
    ? `<div class="links"><a href="${data.pdf_url}" target="_blank">打开 PDF</a><span>页数：${data.slide_count}</span><span>${data.output_dir}</span></div>`
    : '';
  statusBox.innerHTML = `<strong>${status}</strong><div>运行：<code>${data.run_id || '-'}</code></div>${links}${error}`;
}

async function poll(runId) {
  const res = await fetch(`/api/runs/${runId}`);
  const data = await res.json();
  render(data);
  if (data.status === 'completed' || data.status === 'failed') {
    clearInterval(timer);
    button.disabled = false;
  }
}

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  button.disabled = true;
  statusBox.innerHTML = '<strong>uploading</strong><div class="sub">正在上传并启动任务...</div>';
  const res = await fetch('/api/runs', { method: 'POST', body: new FormData(form) });
  const data = await res.json();
  if (!res.ok) {
    render({ status: 'failed', error: data.detail || '启动失败' });
    button.disabled = false;
    return;
  }
  render(data);
  clearInterval(timer);
  timer = setInterval(() => poll(data.run_id), 2000);
  poll(data.run_id);
});
</script>
</body>
</html>
"""
