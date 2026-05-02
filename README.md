# video-slide-extractor

Extract clean slide pages from course videos and export them as a PDF.

This project is built for recorded lessons where the teacher writes over printed slides or paper handouts. It samples frames from a video, groups frames that belong to the same page, avoids frames with visible hands or blur, optionally uses OCR to split/merge pages by text content, and generates a PDF plus per-page PNG images.

## Quick Start

```bash
git clone https://github.com/cuihuir/video-slide-extractor.git
cd video-slide-extractor

python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[ocr]"

cd frontend
npm ci
npm run build
cd ..

PYTHONPATH=src uvicorn video2pdf.web_app:app --host 127.0.0.1 --port 8020
```

Open `http://127.0.0.1:8020`, upload one or more videos, wait for processing,
then review each completed run and regenerate the PDF after manual edits.

For server deployment, see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Features

- Web UI powered by FastAPI, with multi-video upload, queued processing, and limited parallel workers.
- CLI for local batch processing.
- Stable timestamped output directories for comparing runs.
- Configurable ROI cropping, frame sampling interval, and page-change threshold.
- Hand/skin-area detection to avoid hand-obscured frames.
- Blur penalty to prefer sharp frames.
- Nearby-frame refinement for replacing blurry selected pages with clearer same-page frames.
- Optional OCR with RapidOCR for text-aware deduplication, with OCR splitting available when needed.
- Annotation-aware adjacent dedupe for removing handwritten-answer progress frames.
- Conservative same-page handwriting cleanup that restores ink-like pixels from cleaner candidate frames.
- Debug JSON output for inspecting timestamps, scores, and selected frames.

## Project Structure

```text
src/video2pdf/        Core package, CLI, FastAPI app, extraction pipeline
frontend/             Vue 3 + Tailwind CSS web UI
tests/                Unit tests
outputs/              Generated local runs, ignored by git
videos/               Local sample videos, ignored by git
```

## Installation

Use Python 3.10 or newer.

```bash
python3 -m pip install -e .
```

For OCR support:

```bash
python3 -m pip install -e ".[ocr]"
```

## Run the Web App

Build the Vue/Tailwind frontend first:

```bash
cd frontend
npm install
npm run build
cd ..
```

Then start FastAPI:

```bash
PYTHONPATH=src uvicorn video2pdf.web_app:app --host 127.0.0.1 --port 8020
```

Open:

```text
http://127.0.0.1:8020
```

Each web run is saved under:

```text
outputs/runs/YYYYMMDD-HHMMSS-video-name/
```

The home page supports selecting multiple videos at once. The backend creates one run per video, processes them through a limited parallel worker pool, and shows queued/running/completed/failed counts in the page. Each completed run exposes its own review link and PDF link.

After a run completes, open the review page from the status panel. The review page shows all extracted slide images, lets you delete or restore pages, move pages up or down, and regenerate the PDF. Review choices are saved in `review.json` inside the run directory.

## Run the CLI

```bash
PYTHONPATH=src python3 -m video2pdf \
  --input videos/example.mp4 \
  --output-dir outputs/runs/manual-example \
  --roi 20,90,950,540 \
  --frame-interval 1 \
  --similarity-threshold 250 \
  --min-cluster-seconds 0 \
  --change-confirmations 1 \
  --ocr auto \
  --ocr-sample-interval 10 \
  --annotation-duplicate-threshold 430 \
  --blur-refine-difference-threshold 430 \
  --min-sharpness 800 \
  --debug
```

The output directory contains:

- `*.pdf`: final PDF.
- `slides/slide_###.png`: selected page images.
- `debug/clusters.json`: selection metadata.
- `review.json`: manual review order after using the Web review page.

Handwriting cleanup is enabled by default. Use `--no-handwriting-cleanup` when
you want to keep the exact selected frames without conservative ink removal.

## Testing

```bash
PYTHONPATH=src python3 -m unittest discover -s tests
cd frontend && npm run build
```

## Notes

The tool favors avoiding missing pages over aggressively removing duplicates. OCR dedupe is enabled by default when RapidOCR is installed; OCR-based cluster splitting is off by default because it is slower and should be enabled with `--ocr-split` only when visually similar pages are being missed.
