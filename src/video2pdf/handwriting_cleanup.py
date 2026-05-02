from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from .clean_frame_selection import FrameScore, SelectedFrame
from .frame_sampling import FrameSample


@dataclass(frozen=True)
class HandwritingCleanupResult:
    selection: SelectedFrame
    cleaned_pixel_ratio: float
    strategy: str


def clean_selected_handwriting(
    selection: SelectedFrame,
    enabled: bool = True,
    max_candidate_mark_ratio: float = 12.0,
) -> HandwritingCleanupResult:
    if not enabled:
        return HandwritingCleanupResult(selection=selection, cleaned_pixel_ratio=0.0, strategy="disabled")

    selected_image = selection.sample.image
    selected_mask = handwriting_mask(selected_image)
    if not np.any(selected_mask):
        return HandwritingCleanupResult(selection=selection, cleaned_pixel_ratio=0.0, strategy="none")

    candidate = _cleanest_candidate(selection, max_candidate_mark_ratio=max_candidate_mark_ratio)
    if candidate is None:
        return HandwritingCleanupResult(selection=selection, cleaned_pixel_ratio=0.0, strategy="none")

    candidate_image = _same_size(candidate.image, selected_image)
    candidate_mask = handwriting_mask(candidate_image)
    replace_mask = selected_mask & ~candidate_mask
    if not np.any(replace_mask):
        return HandwritingCleanupResult(selection=selection, cleaned_pixel_ratio=0.0, strategy="none")

    replace_mask = _expand_mask(replace_mask)
    cleaned = selected_image.copy()
    cleaned[replace_mask] = candidate_image[replace_mask]
    cleaned_sample = FrameSample(
        index=selection.sample.index,
        timestamp=selection.sample.timestamp,
        image=cleaned,
    )
    cleaned_score = FrameScore(
        sample=cleaned_sample,
        total=selection.score.total,
        foreground=selection.score.foreground,
        dark_marks=selection.score.dark_marks,
        skin_like=selection.score.skin_like,
        blur_penalty=selection.score.blur_penalty,
        sharpness=selection.score.sharpness,
    )
    cleaned_selection = SelectedFrame(
        cluster=selection.cluster,
        sample=cleaned_sample,
        score=cleaned_score,
    )
    return HandwritingCleanupResult(
        selection=cleaned_selection,
        cleaned_pixel_ratio=float(np.mean(replace_mask) * 100.0),
        strategy="candidate_restore",
    )


def handwriting_mask(image: np.ndarray) -> np.ndarray:
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    hue, saturation, value = cv2.split(hsv)
    colored_ink = (saturation > 75) & (value > 45)
    red_blue_green_ink = colored_ink & (
        (hue < 15)
        | (hue > 165)
        | ((hue > 90) & (hue < 135))
        | ((hue > 35) & (hue < 90))
    )

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    dark_ink = gray < 80
    mask = (red_blue_green_ink | dark_ink).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((2, 2), dtype=np.uint8))
    return mask.astype(bool)


def _cleanest_candidate(
    selection: SelectedFrame,
    max_candidate_mark_ratio: float,
) -> FrameSample | None:
    candidates: list[tuple[float, FrameSample]] = []
    selected_index = selection.sample.index
    for sample in selection.cluster.samples:
        if sample.index == selected_index:
            continue
        mask = handwriting_mask(sample.image)
        mark_ratio = float(np.mean(mask) * 100.0)
        if mark_ratio <= max_candidate_mark_ratio:
            candidates.append((mark_ratio, sample))
    if not candidates:
        return None
    return min(candidates, key=lambda item: (item[0], abs(item[1].timestamp - selection.sample.timestamp)))[1]


def _same_size(image: np.ndarray, reference: np.ndarray) -> np.ndarray:
    if image.shape[:2] == reference.shape[:2]:
        return image
    return cv2.resize(image, (reference.shape[1], reference.shape[0]), interpolation=cv2.INTER_AREA)


def _expand_mask(mask: np.ndarray) -> np.ndarray:
    kernel = np.ones((5, 5), dtype=np.uint8)
    expanded = cv2.dilate(mask.astype(np.uint8) * 255, kernel, iterations=1)
    return expanded.astype(bool)
