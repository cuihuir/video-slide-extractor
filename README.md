# video-slide-extractor

Extract clean slide pages from course videos and export them as a PDF.

This project is built for recorded lessons where the teacher writes over printed slides or paper handouts. It samples frames from a video, groups frames that belong to the same page, avoids frames with visible hands or blur, optionally uses OCR to split/merge pages by text content, and generates a PDF plus per-page PNG images.

## Features

- Web UI powered by FastAPI.
- CLI for local batch processing.
- Stable timestamped output directories for comparing runs.
- Configurable ROI cropping, frame sampling interval, and page-change threshold.
- Hand/skin-area detection to avoid hand-obscured frames.
- Blur penalty to prefer sharp frames.
- Optional OCR with RapidOCR for text-aware splitting and deduplication.
- Debug JSON output for inspecting timestamps, scores, and selected frames.

## Project Structure

```text
src/video2pdf/        Core package, CLI, FastAPI app, extraction pipeline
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
  --min-sharpness 500 \
  --debug
```

The output directory contains:

- `*.pdf`: final PDF.
- `slides/slide_###.png`: selected page images.
- `debug/clusters.json`: selection metadata.

## Testing

```bash
PYTHONPATH=src python3 -m unittest discover -s tests
```

## Notes

The tool favors avoiding missing pages over aggressively removing duplicates. OCR and image similarity are used conservatively, so imperfect OCR should not delete pages by itself.
