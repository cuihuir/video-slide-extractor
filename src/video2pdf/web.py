from __future__ import annotations

import re
import shutil
import traceback
import json
import threading
from contextlib import asynccontextmanager
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .config import ProcessingConfig, parse_roi
from .pdf_export import create_pdf
from .pipeline import run_pipeline


PipelineRunner = Callable[[ProcessingConfig], object]
Clock = Callable[[], str]
DEFAULT_FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


@dataclass
class RunRecord:
    run_id: str
    status: str
    input_path: Path
    output_dir: Path
    pdf_path: Path
    batch_id: str | None = None
    slide_count: int | None = None
    error: str | None = None

    def to_dict(self) -> dict:
        return {
            "run_id": self.run_id,
            "batch_id": self.batch_id,
            "status": self.status,
            "input": str(self.input_path),
            "filename": self.input_path.name,
            "output_dir": str(self.output_dir),
            "pdf_path": str(self.pdf_path),
            "slide_count": self.slide_count,
            "error": self.error,
            "pdf_url": _pdf_url(self) if self.status == "completed" else None,
            "review_url": f"/review/{self.run_id}" if self.status == "completed" else None,
        }


def _pdf_url(record: RunRecord) -> str:
    version = record.pdf_path.stat().st_mtime_ns if record.pdf_path.exists() else 0
    return f"/api/runs/{record.run_id}/pdf?v={version}"


@dataclass
class BatchRecord:
    batch_id: str
    run_ids: list[str]


class RebuildPdfRequest(BaseModel):
    slides: list[str]


@dataclass
class RunManager:
    runs_dir: Path = Path("outputs/runs")
    runner: PipelineRunner = run_pipeline
    clock: Clock = field(default_factory=lambda: lambda: datetime.now().strftime("%Y%m%d-%H%M%S"))
    run_in_background: bool = True
    max_workers: int = 2

    def __post_init__(self) -> None:
        if self.max_workers < 1:
            raise ValueError("max_workers must be at least 1")
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        self._records: dict[str, RunRecord] = {}
        self._batches: dict[str, BatchRecord] = {}
        self._lock = threading.RLock()
        self._executor = ThreadPoolExecutor(max_workers=self.max_workers)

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
        dedupe_image_threshold: float,
        visual_duplicate_threshold: float,
        annotation_duplicate_threshold: float,
        min_sharpness: float,
        ocr_split: bool,
        handwriting_cleanup: bool,
        debug: bool,
    ) -> RunRecord:
        record, config = self._prepare_run(
            video=video,
            roi=roi,
            frame_interval=frame_interval,
            similarity_threshold=similarity_threshold,
            min_cluster_seconds=min_cluster_seconds,
            change_confirmations=change_confirmations,
            ocr_mode=ocr_mode,
            ocr_sample_interval=ocr_sample_interval,
            dedupe_image_threshold=dedupe_image_threshold,
            visual_duplicate_threshold=visual_duplicate_threshold,
            annotation_duplicate_threshold=annotation_duplicate_threshold,
            min_sharpness=min_sharpness,
            ocr_split=ocr_split,
            handwriting_cleanup=handwriting_cleanup,
            debug=debug,
            batch_id=None,
        )
        self._submit_run(record.run_id, config)
        return record

    def create_batch(
        self,
        videos: list[UploadFile],
        roi: str | None,
        frame_interval: float,
        similarity_threshold: float,
        min_cluster_seconds: float,
        change_confirmations: int,
        ocr_mode: str,
        ocr_sample_interval: float,
        dedupe_image_threshold: float,
        visual_duplicate_threshold: float,
        annotation_duplicate_threshold: float,
        min_sharpness: float,
        ocr_split: bool,
        handwriting_cleanup: bool,
        debug: bool,
    ) -> dict:
        if not videos:
            raise ValueError("At least one video must be uploaded")
        batch_id = self._unique_batch_id(f"{self.clock()}-batch")
        run_configs: list[tuple[RunRecord, ProcessingConfig]] = []
        for video in videos:
            run_configs.append(
                self._prepare_run(
                    video=video,
                    roi=roi,
                    frame_interval=frame_interval,
                    similarity_threshold=similarity_threshold,
                    min_cluster_seconds=min_cluster_seconds,
                    change_confirmations=change_confirmations,
                    ocr_mode=ocr_mode,
                    ocr_sample_interval=ocr_sample_interval,
                    dedupe_image_threshold=dedupe_image_threshold,
                    visual_duplicate_threshold=visual_duplicate_threshold,
                    annotation_duplicate_threshold=annotation_duplicate_threshold,
                    min_sharpness=min_sharpness,
                    ocr_split=ocr_split,
                    handwriting_cleanup=handwriting_cleanup,
                    debug=debug,
                    batch_id=batch_id,
                )
            )
        with self._lock:
            self._batches[batch_id] = BatchRecord(
                batch_id=batch_id,
                run_ids=[record.run_id for record, _ in run_configs],
            )
        for record, config in run_configs:
            self._submit_run(record.run_id, config)
        return self.get_batch(batch_id)

    def get_batch(self, batch_id: str) -> dict:
        with self._lock:
            batch = self._batches.get(batch_id)
            if batch is None:
                raise KeyError(batch_id)
            records = [self._records[run_id] for run_id in batch.run_ids]
        statuses = [record.status for record in records]
        return {
            "batch_id": batch.batch_id,
            "total": len(records),
            "queued": statuses.count("queued"),
            "running": statuses.count("running"),
            "completed": statuses.count("completed"),
            "failed": statuses.count("failed"),
            "runs": [record.to_dict() for record in records],
        }

    def shutdown(self, wait: bool = True) -> None:
        self._executor.shutdown(wait=wait)

    def _prepare_run(
        self,
        video: UploadFile,
        roi: str | None,
        frame_interval: float,
        similarity_threshold: float,
        min_cluster_seconds: float,
        change_confirmations: int,
        ocr_mode: str,
        ocr_sample_interval: float,
        dedupe_image_threshold: float,
        visual_duplicate_threshold: float,
        annotation_duplicate_threshold: float,
        min_sharpness: float,
        ocr_split: bool,
        handwriting_cleanup: bool,
        debug: bool,
        batch_id: str | None,
    ) -> tuple[RunRecord, ProcessingConfig]:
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
            dedupe_image_threshold=dedupe_image_threshold,
            visual_duplicate_threshold=visual_duplicate_threshold,
            annotation_duplicate_threshold=annotation_duplicate_threshold,
            ocr_split=ocr_split,
            handwriting_cleanup=handwriting_cleanup,
        )
        record = RunRecord(
            run_id=run_id,
            status="queued",
            input_path=input_path,
            output_dir=run_dir,
            pdf_path=config.pdf_path,
            batch_id=batch_id,
        )
        with self._lock:
            self._records[run_id] = record
        return record, config

    def _submit_run(self, run_id: str, config: ProcessingConfig) -> None:
        if self.run_in_background:
            self._executor.submit(self._run, run_id, config)
        else:
            self._run(run_id, config)

    def get(self, run_id: str) -> RunRecord:
        with self._lock:
            record = self._records.get(run_id)
        if record is None:
            record = self._load_record_from_disk(run_id)
            with self._lock:
                self._records[run_id] = record
        return record

    def list_slides(self, run_id: str) -> list[dict]:
        record = self.get(run_id)
        slide_paths = sorted((record.output_dir / "slides").glob("slide_*.png"))
        if not slide_paths:
            raise FileNotFoundError("no slide images found")
        active = self._review_slide_names(record) or [path.name for path in slide_paths]
        active_set = set(active)
        return [
            {
                "filename": path.name,
                "url": f"/api/runs/{run_id}/slides/{path.name}",
                "active": path.name in active_set,
                "order": active.index(path.name) + 1 if path.name in active_set else None,
            }
            for path in slide_paths
        ]

    def slide_path(self, run_id: str, filename: str) -> Path:
        record = self.get(run_id)
        if not _is_slide_filename(filename):
            raise FileNotFoundError(filename)
        path = record.output_dir / "slides" / filename
        if not path.exists():
            raise FileNotFoundError(filename)
        return path

    def rebuild_pdf(self, run_id: str, slide_names: list[str]) -> RunRecord:
        record = self.get(run_id)
        if not slide_names:
            raise ValueError("At least one slide must be selected")
        slide_paths = [self.slide_path(run_id, name) for name in slide_names]
        create_pdf(slide_paths, record.pdf_path)
        record.slide_count = len(slide_paths)
        record.status = "completed"
        self._write_review(record, slide_names)
        return record

    def _run(self, run_id: str, config: ProcessingConfig) -> None:
        with self._lock:
            record = self._records[run_id]
            record.status = "running"
        try:
            result = self.runner(config)
        except Exception as exc:
            with self._lock:
                record.status = "failed"
                record.error = f"{exc}\n{traceback.format_exc()}"
            return
        with self._lock:
            record.status = "completed"
            record.slide_count = int(getattr(result, "slide_count", 0))
            record.pdf_path = config.pdf_path

    def _unique_run_id(self, base: str) -> str:
        candidate = base
        suffix = 2
        with self._lock:
            while (self.runs_dir / candidate).exists() or candidate in self._records:
                candidate = f"{base}-{suffix}"
                suffix += 1
        return candidate

    def _unique_batch_id(self, base: str) -> str:
        candidate = base
        suffix = 2
        with self._lock:
            while candidate in self._batches:
                candidate = f"{base}-{suffix}"
                suffix += 1
        return candidate

    def _load_record_from_disk(self, run_id: str) -> RunRecord:
        if not _is_run_id(run_id):
            raise KeyError(run_id)
        run_dir = self.runs_dir / run_id
        if not run_dir.is_dir():
            raise KeyError(run_id)
        input_files = sorted((run_dir / "input").glob("*"))
        input_path = input_files[0] if input_files else run_dir / "input"
        pdf_files = sorted(run_dir.glob("*.pdf"))
        pdf_path = pdf_files[0] if pdf_files else run_dir / f"{run_id}.pdf"
        slide_count = len(self._review_slide_names_for_dir(run_dir) or list((run_dir / "slides").glob("slide_*.png")))
        return RunRecord(
            run_id=run_id,
            status="completed" if pdf_path.exists() else "failed",
            input_path=input_path,
            output_dir=run_dir,
            pdf_path=pdf_path,
            slide_count=slide_count,
        )

    def _review_slide_names(self, record: RunRecord) -> list[str]:
        return self._review_slide_names_for_dir(record.output_dir)

    def _review_slide_names_for_dir(self, run_dir: Path) -> list[str]:
        path = run_dir / "review.json"
        if not path.exists():
            return []
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return []
        slides = data.get("slides", [])
        return [name for name in slides if isinstance(name, str) and _is_slide_filename(name)]

    def _write_review(self, record: RunRecord, slide_names: list[str]) -> None:
        path = record.output_dir / "review.json"
        data = {"slides": slide_names, "pdf_path": str(record.pdf_path)}
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def create_app(manager: RunManager | None = None, frontend_dist: Path | None = None) -> FastAPI:
    manager = manager or RunManager()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        try:
            yield
        finally:
            manager.shutdown(wait=False)

    app = FastAPI(title="video2pdf", lifespan=lifespan)
    frontend_index = _frontend_index(frontend_dist)
    if frontend_index is not None and (frontend_index.parent / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=frontend_index.parent / "assets"), name="frontend-assets")

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(_, exc: RequestValidationError):
        return JSONResponse(status_code=400, content={"detail": _validation_error_message(exc)})

    @app.get("/", response_class=HTMLResponse)
    def index():
        if frontend_index is not None:
            return FileResponse(frontend_index)
        return INDEX_HTML

    @app.get("/review/{run_id}", response_class=HTMLResponse)
    def review(run_id: str):
        try:
            record = manager.get(run_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="run not found") from exc
        if record.status != "completed":
            raise HTTPException(status_code=404, detail="run is not ready")
        if frontend_index is not None:
            return FileResponse(frontend_index)
        return REVIEW_HTML.replace("__RUN_ID__", run_id)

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
        dedupe_image_threshold: float = Form(default=350.0),
        visual_duplicate_threshold: float = Form(default=260.0),
        annotation_duplicate_threshold: float = Form(default=430.0),
        min_sharpness: float = Form(default=800.0),
        ocr_split: bool = Form(default=False),
        handwriting_cleanup: bool = Form(default=True),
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
                dedupe_image_threshold=dedupe_image_threshold,
                visual_duplicate_threshold=visual_duplicate_threshold,
                annotation_duplicate_threshold=annotation_duplicate_threshold,
                min_sharpness=min_sharpness,
                ocr_split=ocr_split,
                handwriting_cleanup=handwriting_cleanup,
                debug=debug,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return record.to_dict()

    @app.post("/api/batches")
    def create_batch(
        videos: list[UploadFile] = File(...),
        roi: str | None = Form(default=None),
        frame_interval: float = Form(default=1.0),
        similarity_threshold: float = Form(default=250.0),
        min_cluster_seconds: float = Form(default=0.0),
        change_confirmations: int = Form(default=1),
        ocr: str = Form(default="auto"),
        ocr_sample_interval: float = Form(default=10.0),
        dedupe_image_threshold: float = Form(default=350.0),
        visual_duplicate_threshold: float = Form(default=260.0),
        annotation_duplicate_threshold: float = Form(default=430.0),
        min_sharpness: float = Form(default=800.0),
        ocr_split: bool = Form(default=False),
        handwriting_cleanup: bool = Form(default=True),
        debug: bool = Form(default=True),
    ) -> dict:
        try:
            return manager.create_batch(
                videos=videos,
                roi=roi,
                frame_interval=frame_interval,
                similarity_threshold=similarity_threshold,
                min_cluster_seconds=min_cluster_seconds,
                change_confirmations=change_confirmations,
                ocr_mode=ocr,
                ocr_sample_interval=ocr_sample_interval,
                dedupe_image_threshold=dedupe_image_threshold,
                visual_duplicate_threshold=visual_duplicate_threshold,
                annotation_duplicate_threshold=annotation_duplicate_threshold,
                min_sharpness=min_sharpness,
                ocr_split=ocr_split,
                handwriting_cleanup=handwriting_cleanup,
                debug=debug,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/batches/{batch_id}")
    def get_batch(batch_id: str) -> dict:
        try:
            return manager.get_batch(batch_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="batch not found") from exc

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
        return FileResponse(
            record.pdf_path,
            media_type="application/pdf",
            filename=record.pdf_path.name,
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/api/runs/{run_id}/slides")
    def get_slides(run_id: str) -> dict:
        try:
            return {"slides": manager.list_slides(run_id)}
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="run not found") from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/runs/{run_id}/slides/{filename}")
    def get_slide(run_id: str, filename: str):
        try:
            path = manager.slide_path(run_id, filename)
        except (KeyError, FileNotFoundError) as exc:
            raise HTTPException(status_code=404, detail="slide not found") from exc
        return FileResponse(path, media_type="image/png", filename=filename)

    @app.post("/api/runs/{run_id}/rebuild-pdf")
    def rebuild_pdf(run_id: str, payload: RebuildPdfRequest) -> dict:
        try:
            return manager.rebuild_pdf(run_id, payload.slides).to_dict()
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="run not found") from exc
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return app


def _slugify(value: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", value).strip("-._")
    return slug[:80]


def _is_run_id(value: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9._-]+", value))


def _is_slide_filename(value: str) -> bool:
    return bool(re.fullmatch(r"slide_\d{3,}\.png", value))


def _frontend_index(frontend_dist: Path | None) -> Path | None:
    if frontend_dist is None:
        return None
    index = frontend_dist / "index.html"
    return index if index.exists() else None


def _validation_error_message(exc: RequestValidationError) -> str:
    messages: list[str] = []
    for error in exc.errors():
        location = [str(part) for part in error.get("loc", []) if part not in {"body", "form"}]
        field = ".".join(location) or "request"
        message = str(error.get("msg", "invalid value"))
        messages.append(f"{field}: {message}")
    return "; ".join(messages) or "Invalid request"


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
      <label>去重图像阈值 <input name="dedupe_image_threshold" type="number" step="25" min="0" value="350"></label>
      <label>视觉重复阈值 <input name="visual_duplicate_threshold" type="number" step="1" min="0" value="260"></label>
      <label>标注重复阈值 <input name="annotation_duplicate_threshold" type="number" step="1" min="0" value="430"></label>
      <label>清晰度阈值 <input name="min_sharpness" type="number" step="50" min="0" value="800"></label>
      <label>OCR 补拆页 <select name="ocr_split"><option value="false">关闭</option><option value="true">开启</option></select></label>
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
  const errorText = typeof data.error === 'string' ? data.error : JSON.stringify(data.error || '');
  const error = errorText ? `<pre>${errorText.replace(/[<>&]/g, s => ({'<':'&lt;','>':'&gt;','&':'&amp;'}[s]))}</pre>` : '';
  const links = status === 'completed'
    ? `<div class="links"><a href="${data.review_url}">审阅页面</a><a href="${data.pdf_url}" target="_blank">打开 PDF</a><span>页数：${data.slide_count}</span><span>${data.output_dir}</span></div>`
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


REVIEW_HTML = """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>审阅 PDF 页面</title>
  <style>
    :root { color-scheme: light; --ink:#172033; --muted:#687386; --line:#d9dee8; --accent:#0f766e; --danger:#b42318; --bg:#f5f6f8; --panel:#fff; }
    * { box-sizing: border-box; }
    body { margin:0; font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; color:var(--ink); background:var(--bg); }
    main { max-width: 1320px; margin:0 auto; padding:22px 18px 28px; }
    header { display:flex; align-items:end; justify-content:space-between; gap:16px; margin-bottom:14px; }
    h1 { margin:0; font-size:26px; letter-spacing:0; }
    .sub, .meta { color:var(--muted); }
    .meta { margin-top:5px; font-size:13px; }
    button, a.button { border:0; border-radius:6px; padding:9px 12px; font:inherit; background:var(--accent); color:#fff; cursor:pointer; text-decoration:none; display:inline-flex; align-items:center; justify-content:center; min-height:38px; }
    button.secondary, a.secondary { background:#e8edf2; color:var(--ink); }
    button.danger { background:#f6d8d4; color:var(--danger); }
    button:disabled { opacity:.5; cursor:not-allowed; }
    .toolbar { display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap; padding:12px 0; border-top:1px solid var(--line); border-bottom:1px solid var(--line); }
    .toolbar-group { display:flex; gap:8px; flex-wrap:wrap; }
    .viewer { margin-top:16px; display:grid; grid-template-columns: minmax(0, 1fr) 260px; gap:16px; align-items:start; }
    .stage { min-height:62vh; display:flex; align-items:center; justify-content:center; background:#e9edf2; border:1px solid var(--line); border-radius:8px; overflow:hidden; }
    #mainImage { width:100%; max-height:78vh; object-fit:contain; display:block; background:#f1f3f6; }
    .side { background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:14px; display:grid; gap:12px; }
    .page-title { font-weight:700; font-size:18px; }
    .status-pill { display:inline-flex; width:max-content; border-radius:999px; padding:4px 9px; background:#e5f2ef; color:#0f5f59; font-size:12px; }
    .status-pill.removed { background:#f7ddd9; color:var(--danger); }
    .side-actions { display:grid; grid-template-columns:1fr 1fr; gap:8px; }
    .side-actions .wide { grid-column:1 / -1; }
    .film { margin-top:14px; padding:10px 0 2px; overflow-x:auto; display:flex; gap:10px; border-top:1px solid var(--line); }
    .thumb { flex:0 0 132px; border:2px solid transparent; border-radius:7px; padding:0; background:#fff; color:var(--ink); display:grid; gap:4px; overflow:hidden; }
    .thumb.current { border-color:var(--accent); }
    .thumb.removed { opacity:.42; }
    .thumb img { width:100%; height:78px; object-fit:contain; background:#eef1f5; display:block; }
    .thumb span { font-size:12px; padding:0 6px 6px; color:var(--muted); text-align:left; }
    @media (max-width: 900px) { .viewer { grid-template-columns:1fr; } .stage { min-height:48vh; } .side-actions { grid-template-columns:repeat(3, 1fr); } .side-actions .wide { grid-column:auto; } }
    @media (max-width: 640px) { header { align-items:stretch; flex-direction:column; } .toolbar, .toolbar-group { align-items:stretch; flex-direction:column; } .side-actions { grid-template-columns:1fr 1fr; } }
  </style>
</head>
<body>
<main>
  <header>
    <div>
      <h1>审阅页面</h1>
      <div class="meta">运行：<code id="runId">__RUN_ID__</code></div>
    </div>
    <a class="button secondary" href="/">返回上传</a>
  </header>
  <div class="toolbar">
    <div class="toolbar-group">
      <button id="saveBtn">重新生成 PDF</button>
      <a id="pdfLink" class="button secondary" target="_blank">打开 PDF</a>
    </div>
    <div class="sub" id="countText">加载中...</div>
  </div>
  <section class="viewer">
    <div class="stage"><img id="mainImage" alt="当前页"></div>
    <aside class="side">
      <div>
        <div class="page-title" id="pageTitle">第 - 页</div>
        <div class="meta" id="fileText">-</div>
      </div>
      <span class="status-pill" id="statusPill">保留</span>
      <div class="side-actions">
        <button id="prevBtn" class="secondary">上一页</button>
        <button id="nextBtn" class="secondary">下一页</button>
        <button id="movePrevBtn" class="secondary">前移</button>
        <button id="moveNextBtn" class="secondary">后移</button>
        <button id="moveTopBtn" class="secondary">置顶</button>
        <button id="moveBottomBtn" class="secondary">置底</button>
        <button id="deleteBtn" class="danger wide">删除当前页</button>
      </div>
    </aside>
  </section>
  <nav class="film" id="thumbStrip"></nav>
</main>
<script>
const runId = '__RUN_ID__';
const saveBtn = document.getElementById('saveBtn');
const pdfLink = document.getElementById('pdfLink');
const countText = document.getElementById('countText');
const mainImage = document.getElementById('mainImage');
const pageTitle = document.getElementById('pageTitle');
const fileText = document.getElementById('fileText');
const statusPill = document.getElementById('statusPill');
const thumbStrip = document.getElementById('thumbStrip');
const deleteBtn = document.getElementById('deleteBtn');
const prevBtn = document.getElementById('prevBtn');
const nextBtn = document.getElementById('nextBtn');
const movePrevBtn = document.getElementById('movePrevBtn');
const moveNextBtn = document.getElementById('moveNextBtn');
const moveTopBtn = document.getElementById('moveTopBtn');
const moveBottomBtn = document.getElementById('moveBottomBtn');
let slides = [];
let currentIndex = 0;

function activeSlides() {
  return slides.filter(item => item.active);
}

function activeOrder(item) {
  if (!item.active) return null;
  return activeSlides().indexOf(item) + 1;
}

function clampCurrent() {
  if (slides.length === 0) currentIndex = 0;
  currentIndex = Math.max(0, Math.min(currentIndex, slides.length - 1));
}

function render() {
  clampCurrent();
  const item = slides[currentIndex];
  if (!item) {
    countText.textContent = '没有可审阅的页面';
    return;
  }
  const order = activeOrder(item);
  mainImage.src = item.url;
  mainImage.alt = item.filename;
  pageTitle.textContent = item.active ? `第 ${order} 页` : '已删除';
  fileText.textContent = `${currentIndex + 1} / ${slides.length} · ${item.filename}`;
  statusPill.textContent = item.active ? '保留' : '已删除';
  statusPill.className = `status-pill ${item.active ? '' : 'removed'}`;
  deleteBtn.textContent = item.active ? '删除当前页' : '恢复当前页';
  deleteBtn.className = item.active ? 'danger wide' : 'wide';
  prevBtn.disabled = currentIndex === 0;
  nextBtn.disabled = currentIndex === slides.length - 1;
  movePrevBtn.disabled = currentIndex === 0;
  moveNextBtn.disabled = currentIndex === slides.length - 1;
  moveTopBtn.disabled = currentIndex === 0;
  moveBottomBtn.disabled = currentIndex === slides.length - 1;
  countText.textContent = `保留 ${activeSlides().length} / ${slides.length} 页`;
  renderThumbs();
}

function renderThumbs() {
  thumbStrip.innerHTML = '';
  slides.forEach((item, index) => {
    const button = document.createElement('button');
    button.className = `thumb ${index === currentIndex ? 'current' : ''} ${item.active ? '' : 'removed'}`;
    const label = item.active ? `第 ${activeOrder(item)} 页` : '已删除';
    button.innerHTML = `<img src="${item.url}" alt="${item.filename}"><span>${label}</span>`;
    button.onclick = () => { currentIndex = index; render(); };
    thumbStrip.appendChild(button);
  });
}

function moveCurrent(target) {
  if (target < 0 || target >= slides.length || target === currentIndex) return;
  const [item] = slides.splice(currentIndex, 1);
  slides.splice(target, 0, item);
  currentIndex = target;
  render();
}

async function loadSlides() {
  const res = await fetch(`/api/runs/${runId}/slides`);
  if (!res.ok) {
    countText.textContent = '加载失败';
    return;
  }
  const data = await res.json();
  const activeOrderItems = data.slides.filter(item => item.active).sort((a, b) => (a.order || 0) - (b.order || 0));
  const removed = data.slides.filter(item => !item.active);
  slides = activeOrderItems.concat(removed);
  render();
}

prevBtn.onclick = () => { currentIndex -= 1; render(); };
nextBtn.onclick = () => { currentIndex += 1; render(); };
movePrevBtn.onclick = () => moveCurrent(currentIndex - 1);
moveNextBtn.onclick = () => moveCurrent(currentIndex + 1);
moveTopBtn.onclick = () => moveCurrent(0);
moveBottomBtn.onclick = () => moveCurrent(slides.length - 1);
deleteBtn.onclick = () => { slides[currentIndex].active = !slides[currentIndex].active; render(); };

saveBtn.onclick = async () => {
  const selected = activeSlides().map(item => item.filename);
  saveBtn.disabled = true;
  countText.textContent = '正在重新生成 PDF...';
  const res = await fetch(`/api/runs/${runId}/rebuild-pdf`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ slides: selected })
  });
  const data = await res.json();
  saveBtn.disabled = false;
  if (!res.ok) {
    countText.textContent = data.detail || '重新生成失败';
    return;
  }
  pdfLink.href = data.pdf_url;
  countText.textContent = `已重新生成，保留 ${data.slide_count} 页`;
};

pdfLink.href = `/api/runs/${runId}/pdf`;
loadSlides();
</script>
</body>
</html>
"""
