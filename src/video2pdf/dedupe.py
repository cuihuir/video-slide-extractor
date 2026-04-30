from __future__ import annotations

from dataclasses import dataclass

from .clean_frame_selection import SelectedFrame
from .ocr import OcrEngine, text_similarity
from .slide_grouping import image_difference


@dataclass(frozen=True)
class DedupeResult:
    selected: list[SelectedFrame]
    decisions: list[dict]


def dedupe_selected_by_visual(
    selected: list[SelectedFrame],
    max_image_difference: float,
    min_sharpness: float,
    annotation_duplicate_threshold: float | None = None,
    ocr_engine: OcrEngine | None = None,
    ocr_min_chars: int = 6,
    ocr_change_threshold: float = 0.72,
) -> DedupeResult:
    if not selected:
        return DedupeResult(selected=[], decisions=[])

    kept: list[SelectedFrame] = [selected[0]]
    decisions: list[dict] = []
    for item in selected[1:]:
        previous = kept[-1]
        visual_difference = image_difference(previous.sample.image, item.sample.image).combined
        is_visual_duplicate = visual_difference <= max_image_difference
        is_annotation_duplicate = _is_annotation_duplicate(
            previous,
            item,
            visual_difference,
            annotation_duplicate_threshold,
            min_sharpness,
        )
        if is_visual_duplicate or is_annotation_duplicate:
            text_guard = _text_guard(previous, item, ocr_engine, ocr_min_chars, ocr_change_threshold)
            if text_guard is not None:
                decisions.append(
                    {
                        "action": "keep",
                        "reason": "ocr_text_changed",
                        "previous_source_frame_index": previous.sample.index,
                        "current_source_frame_index": item.sample.index,
                        "image_difference": visual_difference,
                        "text_similarity": text_guard,
                    }
                )
                kept.append(item)
                continue

            better = _better_visual_frame(previous, item, min_sharpness)
            dropped = item if better is previous else previous
            reason = "visual_duplicate" if is_visual_duplicate else "annotation_duplicate"
            kept[-1] = better
            decisions.append(
                {
                    "action": "merge",
                    "reason": reason,
                    "kept_source_frame_index": better.sample.index,
                    "dropped_source_frame_index": dropped.sample.index,
                    "image_difference": visual_difference,
                    "kept_sharpness": better.score.sharpness,
                    "dropped_sharpness": dropped.score.sharpness,
                    "kept_skin_like": better.score.skin_like,
                    "dropped_skin_like": dropped.score.skin_like,
                }
            )
        else:
            kept.append(item)
    return DedupeResult(selected=kept, decisions=decisions)


def _is_annotation_duplicate(
    previous: SelectedFrame,
    current: SelectedFrame,
    visual_difference: float,
    threshold: float | None,
    min_sharpness: float,
) -> bool:
    if threshold is None or visual_difference > threshold:
        return False
    if not _has_annotation_or_quality_delta(previous, current, min_sharpness):
        return False
    changed_percent, largest_region_percent = _change_shape(
        previous.sample.image,
        current.sample.image,
    )
    return changed_percent <= 45.0 and largest_region_percent <= 55.0


def _has_annotation_or_quality_delta(
    previous: SelectedFrame,
    current: SelectedFrame,
    min_sharpness: float,
) -> bool:
    if abs(previous.score.skin_like - current.score.skin_like) > 1.0:
        return True
    if abs(previous.score.dark_marks - current.score.dark_marks) > 0.8:
        return True
    previous_blurry = previous.score.sharpness < min_sharpness
    current_blurry = current.score.sharpness < min_sharpness
    if previous_blurry != current_blurry:
        return True
    low_sharpness = min(previous.score.sharpness, current.score.sharpness)
    high_sharpness = max(previous.score.sharpness, current.score.sharpness)
    return low_sharpness < min_sharpness * 1.2 and high_sharpness > low_sharpness * 1.45


def _change_shape(left, right) -> tuple[float, float]:
    import cv2
    import numpy as np

    left_small = cv2.resize(left, (240, 160), interpolation=cv2.INTER_AREA)
    right_small = cv2.resize(right, (240, 160), interpolation=cv2.INTER_AREA)
    left_gray = cv2.cvtColor(left_small, cv2.COLOR_BGR2GRAY)
    right_gray = cv2.cvtColor(right_small, cv2.COLOR_BGR2GRAY)
    mask = (cv2.absdiff(left_gray, right_gray) > 18).astype(np.uint8) * 255
    changed_percent = float(np.mean(mask > 0) * 100.0)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    largest = max((cv2.contourArea(contour) for contour in contours), default=0.0)
    largest_region_percent = float(largest / (240 * 160) * 100.0)
    return changed_percent, largest_region_percent


def _text_guard(
    previous: SelectedFrame,
    current: SelectedFrame,
    ocr_engine: OcrEngine | None,
    min_chars: int,
    change_threshold: float,
) -> float | None:
    if ocr_engine is None:
        return None
    previous_page = ocr_engine.recognize(previous.sample.image, previous.sample.index)
    current_page = ocr_engine.recognize(current.sample.image, current.sample.index)
    if min(previous_page.confidence, current_page.confidence) < 0.82:
        return None
    previous_text = previous_page.normalized_text
    current_text = current_page.normalized_text
    if len(previous_text) < min_chars or len(current_text) < min_chars:
        return None
    similarity = text_similarity(previous_text, current_text)
    return similarity if similarity < change_threshold else None


def _better_visual_frame(
    previous: SelectedFrame,
    current: SelectedFrame,
    min_sharpness: float,
) -> SelectedFrame:
    skin_delta = abs(previous.score.skin_like - current.score.skin_like)
    if skin_delta > 2.0:
        return current if current.score.skin_like < previous.score.skin_like else previous

    dark_delta = abs(previous.score.dark_marks - current.score.dark_marks)
    if dark_delta > 1.0:
        return current if current.score.dark_marks < previous.score.dark_marks else previous

    previous_blurry = previous.score.sharpness < min_sharpness
    current_blurry = current.score.sharpness < min_sharpness
    if previous_blurry != current_blurry:
        return current if previous_blurry else previous

    sharpness_delta = abs(previous.score.sharpness - current.score.sharpness)
    if sharpness_delta > max(120.0, min(previous.score.sharpness, current.score.sharpness) * 0.2):
        return current if current.score.sharpness > previous.score.sharpness else previous

    previous_key = (previous.score.blur_penalty, previous.score.total)
    current_key = (current.score.blur_penalty, current.score.total)
    return current if current_key < previous_key else previous
