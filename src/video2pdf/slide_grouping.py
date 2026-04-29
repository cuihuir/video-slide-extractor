from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence

import cv2
import numpy as np

from .frame_sampling import FrameSample


@dataclass(frozen=True)
class ImageDifference:
    intensity: float
    edge: float
    histogram: float

    @property
    def combined(self) -> float:
        return self.intensity * 0.55 + self.edge * 0.35 + self.histogram * 0.10


@dataclass(frozen=True)
class SlideCluster:
    index: int
    samples: list[FrameSample]

    @property
    def start_time(self) -> float:
        return self.samples[0].timestamp

    @property
    def end_time(self) -> float:
        return self.samples[-1].timestamp

    @property
    def duration(self) -> float:
        return max(0.0, self.end_time - self.start_time)


def image_difference(left: np.ndarray, right: np.ndarray) -> ImageDifference:
    left_normalized = _normalized_image(left)
    right_normalized = _normalized_image(right)
    hand_mask = _skin_like_mask(left_normalized) | _skin_like_mask(right_normalized)
    left_gray = _normalized_gray_from_image(left_normalized, hand_mask)
    right_gray = _normalized_gray_from_image(right_normalized, hand_mask)
    intensity = float(np.mean(cv2.absdiff(left_gray, right_gray)))
    changed_percent = float(np.mean(cv2.absdiff(left_gray, right_gray) > 12) * 100.0)
    intensity += changed_percent * 16.0

    left_edges = cv2.Canny(left_gray, 60, 160)
    right_edges = cv2.Canny(right_gray, 60, 160)
    edge = float(np.mean(cv2.absdiff(left_edges, right_edges)))

    left_hist = cv2.calcHist([left_gray], [0], None, [32], [0, 256])
    right_hist = cv2.calcHist([right_gray], [0], None, [32], [0, 256])
    cv2.normalize(left_hist, left_hist)
    cv2.normalize(right_hist, right_hist)
    hist = float(cv2.compareHist(left_hist, right_hist, cv2.HISTCMP_BHATTACHARYYA) * 100)

    return ImageDifference(intensity=intensity, edge=edge, histogram=hist)


def cluster_samples(
    samples: Sequence[FrameSample],
    similarity_threshold: float,
    min_cluster_seconds: float,
    change_confirmations: int = 2,
) -> list[SlideCluster]:
    return list(
        iter_clusters(
            samples,
            similarity_threshold=similarity_threshold,
            min_cluster_seconds=min_cluster_seconds,
            change_confirmations=change_confirmations,
        )
    )


def iter_clusters(
    samples: Iterable[FrameSample],
    similarity_threshold: float,
    min_cluster_seconds: float,
    change_confirmations: int = 2,
) -> Iterable[SlideCluster]:
    if change_confirmations < 1:
        raise ValueError("change_confirmations must be at least 1")

    iterator = iter(samples)
    try:
        first = next(iterator)
    except StopIteration:
        return

    cluster_index = 0
    current: list[FrameSample] = [first]
    pending: list[FrameSample] = []
    previous = first

    for sample in iterator:
        difference = image_difference(previous.image, sample.image).combined
        if difference > similarity_threshold:
            pending.append(sample)
            if len(pending) >= change_confirmations:
                if _cluster_passes_duration(current, min_cluster_seconds):
                    yield SlideCluster(index=cluster_index, samples=current)
                    cluster_index += 1
                current = pending
                pending = []
        else:
            if pending:
                current.extend(pending)
                pending = []
            current.append(sample)
        previous = sample

    if pending:
        current.extend(pending)
    if _cluster_passes_duration(current, min_cluster_seconds):
        yield SlideCluster(index=cluster_index, samples=current)


def _cluster_passes_duration(samples: list[FrameSample], min_cluster_seconds: float) -> bool:
    if len(samples) <= 1:
        return min_cluster_seconds <= 0
    duration = samples[-1].timestamp - samples[0].timestamp
    return duration >= min_cluster_seconds


def _normalized_image(image: np.ndarray) -> np.ndarray:
    return cv2.resize(image, (240, 160), interpolation=cv2.INTER_AREA)


def _normalized_gray_from_image(image: np.ndarray, ignored_mask: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    gray = gray.copy()
    gray[ignored_mask] = 245
    return cv2.GaussianBlur(gray, (3, 3), 0)


def _skin_like_mask(image: np.ndarray) -> np.ndarray:
    ycrcb = cv2.cvtColor(image, cv2.COLOR_BGR2YCrCb)
    y, cr, cb = cv2.split(ycrcb)
    mask = (y > 45) & (cr > 130) & (cr < 185) & (cb > 70) & (cb < 150)
    mask = mask.astype(np.uint8) * 255
    kernel = np.ones((9, 9), dtype=np.uint8)
    mask = cv2.dilate(mask, kernel, iterations=2)
    return mask.astype(bool)
