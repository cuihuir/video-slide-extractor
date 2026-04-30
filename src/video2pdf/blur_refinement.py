from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import cv2

from .clean_frame_selection import SelectedFrame, score_frame
from .config import ROI
from .frame_sampling import FrameSample, crop_frame
from .slide_grouping import image_difference


def choose_clearer_candidate(
    selection: SelectedFrame,
    candidates: list[FrameSample],
    min_sharpness: float,
    max_image_difference: float,
) -> SelectedFrame:
    if selection.score.sharpness >= min_sharpness:
        return selection

    best = selection
    for candidate in candidates:
        difference = image_difference(selection.sample.image, candidate.image).combined
        if difference > max_image_difference:
            continue
        candidate_score = score_frame(candidate.image, candidate.image, candidate, min_sharpness)
        candidate_score = replace(
            candidate_score,
            total=max(0.0, selection.score.total - selection.score.blur_penalty + candidate_score.blur_penalty),
            foreground=selection.score.foreground,
            dark_marks=selection.score.dark_marks,
        )
        if candidate_score.skin_like > selection.score.skin_like + 3.0:
            continue
        if candidate_score.sharpness < best.score.sharpness + 120.0:
            continue
        best = replace(selection, sample=candidate, score=candidate_score)
    return best


def refine_blurry_selections(
    input_path: Path,
    roi: ROI | None,
    selected: list[SelectedFrame],
    min_sharpness: float,
    max_image_difference: float,
    search_seconds: float = 1.0,
    step_seconds: float = 0.25,
) -> list[SelectedFrame]:
    if search_seconds <= 0 or step_seconds <= 0:
        return selected

    blurry = [item for item in selected if item.score.sharpness < min_sharpness]
    if not blurry:
        return selected

    capture = cv2.VideoCapture(str(input_path))
    if not capture.isOpened():
        return selected
    try:
        fps = capture.get(cv2.CAP_PROP_FPS) or 25.0
        refined: list[SelectedFrame] = []
        for item in selected:
            if item.score.sharpness >= min_sharpness:
                refined.append(item)
                continue
            candidates = _nearby_candidates(capture, fps, roi, item, search_seconds, step_seconds)
            refined.append(
                choose_clearer_candidate(
                    item,
                    candidates,
                    min_sharpness=min_sharpness,
                    max_image_difference=max_image_difference,
                )
            )
        return refined
    finally:
        capture.release()


def _nearby_candidates(
    capture: cv2.VideoCapture,
    fps: float,
    roi: ROI | None,
    selection: SelectedFrame,
    search_seconds: float,
    step_seconds: float,
) -> list[FrameSample]:
    offsets = []
    steps = int(search_seconds / step_seconds)
    for step in range(1, steps + 1):
        offsets.extend((-step * step_seconds, step * step_seconds))

    candidates: list[FrameSample] = []
    for offset in offsets:
        timestamp = max(0.0, selection.sample.timestamp + offset)
        frame_index = int(round(timestamp * fps))
        capture.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
        ok, frame = capture.read()
        if not ok:
            continue
        image = crop_frame(frame, roi) if roi is not None else frame.copy()
        candidates.append(FrameSample(index=frame_index, timestamp=timestamp, image=image))
    return candidates
