from __future__ import annotations

import json
from pathlib import Path

import cv2

from .clean_frame_selection import SelectedFrame


def export_selected_images(selected: list[SelectedFrame], output_dir: Path) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    for stale in output_dir.glob("slide_*.png"):
        stale.unlink()
    paths: list[Path] = []
    for index, frame in enumerate(selected, start=1):
        path = output_dir / f"slide_{index:03d}.png"
        cv2.imwrite(str(path), frame.sample.image)
        paths.append(path)
    return paths


def write_debug_summary(
    selected: list[SelectedFrame],
    debug_dir: Path,
    dedupe_decisions: list[dict] | None = None,
    handwriting_decisions: list[dict] | None = None,
    roi: dict | None = None,
) -> Path:
    debug_dir.mkdir(parents=True, exist_ok=True)
    data = {
        "slide_count": len(selected),
        "roi": roi,
        "dedupe_decisions": dedupe_decisions or [],
        "handwriting_decisions": handwriting_decisions or [],
        "slides": [
            {
                "slide_index": index,
                "cluster_index": frame.cluster.index,
                "timestamp": frame.sample.timestamp,
                "source_frame_index": frame.sample.index,
                "score": {
                    "total": frame.score.total,
                    "foreground": frame.score.foreground,
                    "dark_marks": frame.score.dark_marks,
                    "skin_like": frame.score.skin_like,
                    "blur_penalty": frame.score.blur_penalty,
                    "sharpness": frame.score.sharpness,
                },
                "cluster": {
                    "start_time": frame.cluster.start_time,
                    "end_time": frame.cluster.end_time,
                    "sample_count": len(frame.cluster.samples),
                },
            }
            for index, frame in enumerate(selected, start=1)
        ],
    }
    path = debug_dir / "clusters.json"
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path
