# Deployment Guide

This guide covers a simple single-server deployment for `video-slide-extractor`.
The app serves a built Vue frontend from FastAPI and writes generated files under
`outputs/runs/`.

## Requirements

- Python 3.10 or newer
- Node.js 18 or newer
- npm
- Git
- Enough disk space for uploaded videos, extracted images, debug data, and PDFs

For Linux servers, OpenCV may need system libraries:

```bash
sudo apt-get update
sudo apt-get install -y libgl1 libglib2.0-0
```

## Install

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
```

Use `python -m pip install -e .` instead of `".[ocr]"` if OCR is not needed.

## Run

For local or LAN testing:

```bash
PYTHONPATH=src .venv/bin/uvicorn video2pdf.web_app:app --host 0.0.0.0 --port 8020
```

Open:

```text
http://SERVER_IP:8020
```

Generated runs are stored in:

```text
outputs/runs/YYYYMMDD-HHMMSS-video-name/
```

Keep this directory persistent. Do not point it at temporary storage unless old
results can be discarded.

## Production Process

Use a process manager such as `systemd`, `supervisor`, or Docker. A minimal
`systemd` service looks like:

```ini
[Unit]
Description=Video Slide Extractor
After=network.target

[Service]
WorkingDirectory=/opt/video-slide-extractor
Environment=PYTHONPATH=src
ExecStart=/opt/video-slide-extractor/.venv/bin/uvicorn video2pdf.web_app:app --host 127.0.0.1 --port 8020
Restart=always
RestartSec=3
User=www-data

[Install]
WantedBy=multi-user.target
```

If exposing the app publicly, put Nginx or another reverse proxy in front of
Uvicorn and increase the upload size limit for large videos:

```nginx
server {
    listen 80;
    server_name example.com;

    client_max_body_size 2G;

    location / {
        proxy_pass http://127.0.0.1:8020;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

## Operational Notes

- The backend uses a limited worker pool for batch processing. The current
  default is two concurrent videos.
- Large uploads and OCR can be CPU and disk intensive. Start with a small
  worker count on low-resource machines.
- `videos/`, `outputs/`, and `frontend/dist/` are local/runtime artifacts and
  are intentionally ignored by Git.
- Rebuild the frontend after changing files in `frontend/`:

```bash
cd frontend && npm run build
```

## Health Check

```bash
curl -I http://127.0.0.1:8020/
```

Expected result: HTTP 200 with the built frontend HTML available at `/`.

## Troubleshooting

- Blank page: run `cd frontend && npm run build`, then restart Uvicorn.
- Upload fails behind Nginx: increase `client_max_body_size`.
- OCR unavailable: install with `python -m pip install -e ".[ocr]"`.
- OpenCV import error on Linux: install `libgl1` and `libglib2.0-0`.
- Old PDFs appear after review: hard refresh the browser; the API sends
  no-cache headers and versioned PDF links after regeneration.
