from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Protocol

import numpy as np

from .clean_frame_selection import SelectedFrame
from .slide_grouping import SlideCluster, image_difference


@dataclass(frozen=True)
class OcrPage:
    text: str
    confidence: float

    @property
    def normalized_text(self) -> str:
        return normalize_ocr_text(self.text)


@dataclass(frozen=True)
class OcrDedupeResult:
    selected: list[SelectedFrame]
    decisions: list[dict]


class OcrEngine(Protocol):
    def recognize(self, image: np.ndarray, sample_index: int | None = None) -> OcrPage:
        ...


class RapidOcrEngine:
    def __init__(self) -> None:
        try:
            from rapidocr_onnxruntime import RapidOCR
        except ImportError as exc:
            raise RuntimeError(
                "RapidOCR is not installed. Install rapidocr-onnxruntime or run with --ocr off."
            ) from exc
        self._ocr = RapidOCR()

    def recognize(self, image: np.ndarray, sample_index: int | None = None) -> OcrPage:
        result, _ = self._ocr(image)
        if not result:
            return OcrPage(text="", confidence=0.0)
        texts: list[str] = []
        confidences: list[float] = []
        for item in result:
            if len(item) < 3:
                continue
            text = str(item[1]).strip()
            confidence = float(item[2])
            if text and confidence >= 0.45:
                texts.append(text)
                confidences.append(confidence)
        average = sum(confidences) / len(confidences) if confidences else 0.0
        return OcrPage(text="\n".join(texts), confidence=average)


class CachedOcrEngine:
    def __init__(self, engine: OcrEngine):
        self._engine = engine
        self._cache: dict[int, OcrPage] = {}

    def recognize(self, image: np.ndarray, sample_index: int | None = None) -> OcrPage:
        if sample_index is None:
            return self._engine.recognize(image, sample_index)
        if sample_index not in self._cache:
            self._cache[sample_index] = self._engine.recognize(image, sample_index)
        return self._cache[sample_index]


def create_ocr_engine(mode: str) -> OcrEngine | None:
    if mode == "off":
        return None
    if mode not in {"auto", "require"}:
        raise ValueError("ocr mode must be one of: auto, require, off")
    try:
        return CachedOcrEngine(RapidOcrEngine())
    except RuntimeError:
        if mode == "require":
            raise
        return None


def normalize_ocr_text(text: str) -> str:
    normalized = text.upper()
    normalized = normalized.replace("（", "(").replace("）", ")")
    normalized = re.sub(r"[\s,，.。:：;；、_\-—·|/\\()\[\]{}<>《》\"'“”‘’]", "", normalized)
    return "".join(ch for ch in normalized if _is_text_feature(ch))


def text_similarity(left: str, right: str) -> float:
    left_norm = normalize_ocr_text(left)
    right_norm = normalize_ocr_text(right)
    if not left_norm and not right_norm:
        return 1.0
    if not left_norm or not right_norm:
        return 0.0
    return SequenceMatcher(None, left_norm, right_norm).ratio()


def split_cluster_by_ocr(
    cluster: SlideCluster,
    engine: OcrEngine,
    min_chars: int,
    change_threshold: float,
    sample_interval_seconds: float,
) -> list[SlideCluster]:
    if len(cluster.samples) <= 1:
        return [cluster]

    split_clusters: list[list] = []
    current = [cluster.samples[0]]
    last_text = _recognize_text(engine, cluster.samples[0])
    last_ocr_time = cluster.samples[0].timestamp

    for sample in cluster.samples[1:]:
        should_ocr = (
            sample_interval_seconds <= 0
            or sample.timestamp - last_ocr_time >= sample_interval_seconds
            or sample is cluster.samples[-1]
        )
        if should_ocr:
            current_text = _recognize_text(engine, sample)
            if _is_reliable_text_change(last_text, current_text, min_chars, change_threshold):
                split_clusters.append(current)
                current = [sample]
            else:
                current.append(sample)
            if len(current_text) >= min_chars:
                last_text = current_text
            last_ocr_time = sample.timestamp
        else:
            current.append(sample)

    split_clusters.append(current)
    return [
        SlideCluster(index=cluster.index + offset, samples=samples)
        for offset, samples in enumerate(split_clusters)
        if samples
    ]


def dedupe_selected_by_ocr(
    selected: list[SelectedFrame],
    engine: OcrEngine,
    min_chars: int,
    duplicate_threshold: float,
    max_image_difference: float | None = None,
) -> list[SelectedFrame]:
    return dedupe_selected_by_ocr_with_report(
        selected,
        engine,
        min_chars=min_chars,
        duplicate_threshold=duplicate_threshold,
        max_image_difference=max_image_difference,
    ).selected


def dedupe_selected_by_ocr_with_report(
    selected: list[SelectedFrame],
    engine: OcrEngine,
    min_chars: int,
    duplicate_threshold: float,
    max_image_difference: float | None = None,
) -> OcrDedupeResult:
    if not selected:
        return OcrDedupeResult(selected=[], decisions=[])
    deduped: list[SelectedFrame] = []
    decisions: list[dict] = []
    previous_text = ""
    for item in selected:
        current_text = _recognize_text(engine, item.sample)
        similarity = text_similarity(previous_text, current_text)
        if (
            deduped
            and len(previous_text) >= min_chars
            and len(current_text) >= min_chars
            and similarity >= duplicate_threshold
            and _is_visually_similar(deduped[-1], item, max_image_difference)
        ):
            kept_before = deduped[-1]
            visual_difference = image_difference(
                kept_before.sample.image,
                item.sample.image,
            ).combined
            deduped[-1] = _better_frame(deduped[-1], item)
            kept = deduped[-1]
            dropped = item if kept is kept_before else kept_before
            decisions.append(
                {
                    "action": "merge",
                    "reason": "ocr_duplicate",
                    "kept_source_frame_index": kept.sample.index,
                    "dropped_source_frame_index": dropped.sample.index,
                    "text_similarity": similarity,
                    "image_difference": visual_difference,
                    "kept_skin_like": kept.score.skin_like,
                    "dropped_skin_like": dropped.score.skin_like,
                }
            )
            previous_text = _recognize_text(engine, deduped[-1].sample)
        else:
            deduped.append(item)
            previous_text = current_text
    return OcrDedupeResult(selected=deduped, decisions=decisions)


def _recognize_text(engine: OcrEngine, sample) -> str:
    return engine.recognize(sample.image, sample.index).normalized_text


def _is_reliable_text_change(
    previous_text: str,
    current_text: str,
    min_chars: int,
    change_threshold: float,
) -> bool:
    if len(previous_text) < min_chars or len(current_text) < min_chars:
        return False
    return text_similarity(previous_text, current_text) < change_threshold


def _better_frame(left: SelectedFrame, right: SelectedFrame) -> SelectedFrame:
    left_key = (left.score.skin_like, left.score.total)
    right_key = (right.score.skin_like, right.score.total)
    return right if right_key < left_key else left


def _is_visually_similar(
    left: SelectedFrame,
    right: SelectedFrame,
    max_image_difference: float | None,
) -> bool:
    if max_image_difference is None:
        return True
    return image_difference(left.sample.image, right.sample.image).combined <= max_image_difference


def _is_text_feature(char: str) -> bool:
    return (
        "\u4e00" <= char <= "\u9fff"
        or "A" <= char <= "Z"
        or "0" <= char <= "9"
        or char in "+=×÷%"
    )
