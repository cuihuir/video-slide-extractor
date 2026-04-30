from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import cv2
import numpy as np

from .config import ROI


@dataclass(frozen=True)
class FrameSample:
    index: int
    timestamp: float
    image: np.ndarray


def crop_frame(frame: np.ndarray, roi: ROI) -> np.ndarray:
    roi.validate_within(frame.shape[1], frame.shape[0])
    return frame[roi.y : roi.y + roi.height, roi.x : roi.x + roi.width].copy()


def estimate_slide_roi(frame: np.ndarray) -> ROI:
    """Find the largest bright, low-saturation rectangle-like region."""
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    saturation = hsv[:, :, 1]
    value = hsv[:, :, 2]
    mask = ((value > 150) & (saturation < 85)).astype(np.uint8) * 255

    kernel = np.ones((9, 9), dtype=np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return _fallback_left_roi(frame)

    frame_area = frame.shape[0] * frame.shape[1]
    best: tuple[int, int, int, int] | None = None
    best_area = 0
    for contour in contours:
        x, y, width, height = cv2.boundingRect(contour)
        area = width * height
        if area < frame_area * 0.08:
            continue
        if area > best_area:
            best = (x, y, width, height)
            best_area = area

    if best is None:
        return _fallback_left_roi(frame)

    x, y, width, height = best
    return ROI(int(x), int(y), int(width), int(height))


def estimate_consensus_roi(frames: list[np.ndarray]) -> ROI:
    candidates: list[ROI] = []
    for frame in frames:
        roi = estimate_slide_roi(frame)
        if _is_plausible_document_roi(roi, frame.shape[1], frame.shape[0]):
            candidates.append(roi)
    if not candidates:
        if not frames:
            raise ValueError("Cannot estimate ROI without frames")
        return _fallback_left_roi(frames[0])

    x = int(np.median([roi.x for roi in candidates]))
    y = int(np.median([roi.y for roi in candidates]))
    right = int(np.median([roi.x + roi.width for roi in candidates]))
    bottom = int(np.median([roi.y + roi.height for roi in candidates]))
    return ROI(x, y, max(1, right - x), max(1, bottom - y))


def _fallback_left_roi(frame: np.ndarray) -> ROI:
    height, width = frame.shape[:2]
    return ROI(0, 0, int(width * 0.78), height)


def _is_plausible_document_roi(roi: ROI, frame_width: int, frame_height: int) -> bool:
    area_ratio = (roi.width * roi.height) / max(1, frame_width * frame_height)
    aspect = roi.width / max(1, roi.height)
    return area_ratio >= 0.18 and 1.0 <= aspect <= 2.4


def _probe_frames(capture: cv2.VideoCapture, total_frames: int, fps: float) -> list[np.ndarray]:
    if total_frames <= 0:
        return []
    max_second = min(90.0, total_frames / fps)
    seconds = [0, 5, 10, 20, 30, 45, 60, 75, 90]
    frames: list[np.ndarray] = []
    for second in seconds:
        if second > max_second:
            continue
        capture.set(cv2.CAP_PROP_POS_FRAMES, int(second * fps))
        ok, frame = capture.read()
        if ok:
            frames.append(frame)
    return frames


def estimate_video_roi(input_path: Path) -> ROI:
    if not input_path.exists():
        raise FileNotFoundError(input_path)
    capture = cv2.VideoCapture(str(input_path))
    if not capture.isOpened():
        raise ValueError(f"Cannot open video: {input_path}")
    try:
        fps = capture.get(cv2.CAP_PROP_FPS) or 25.0
        total_frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        frames = _probe_frames(capture, total_frames, fps)
        if not frames:
            capture.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, frame = capture.read()
            if not ok:
                raise ValueError("No frames available for ROI estimation")
            frames = [frame]
        return estimate_consensus_roi(frames)
    finally:
        capture.release()


def sample_video(
    input_path: Path,
    roi: ROI | None,
    frame_interval: float,
    max_frames: int | None = None,
) -> Iterator[FrameSample]:
    if frame_interval <= 0:
        raise ValueError("frame_interval must be positive")
    if not input_path.exists():
        raise FileNotFoundError(input_path)

    capture = cv2.VideoCapture(str(input_path))
    if not capture.isOpened():
        raise ValueError(f"Cannot open video: {input_path}")

    try:
        fps = capture.get(cv2.CAP_PROP_FPS) or 25.0
        total_frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        step = max(1, int(round(fps * frame_interval)))
        frame_index = 0
        yielded = 0
        resolved_roi = roi

        while total_frames <= 0 or frame_index < total_frames:
            capture.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
            ok, frame = capture.read()
            if not ok:
                break
            if resolved_roi is None:
                resolved_roi = estimate_slide_roi(frame)
            cropped = crop_frame(frame, resolved_roi)
            timestamp = frame_index / fps
            yield FrameSample(index=frame_index, timestamp=timestamp, image=cropped)
            yielded += 1
            if max_frames is not None and yielded >= max_frames:
                break
            frame_index += step
    finally:
        capture.release()
