from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from .frame_sampling import FrameSample
from .slide_grouping import SlideCluster


@dataclass(frozen=True)
class FrameScore:
    sample: FrameSample
    total: float
    foreground: float
    dark_marks: float
    skin_like: float
    blur_penalty: float
    sharpness: float


@dataclass(frozen=True)
class SelectedFrame:
    cluster: SlideCluster
    sample: FrameSample
    score: FrameScore


def select_cleanest_frame(cluster: SlideCluster, min_sharpness: float = 800.0) -> SelectedFrame:
    if not cluster.samples:
        raise ValueError("Cannot select a frame from an empty cluster")
    baseline = estimate_cluster_baseline([sample.image for sample in cluster.samples])
    scores = [
        score_frame(sample.image, baseline, sample, min_sharpness=min_sharpness)
        for sample in cluster.samples
    ]
    best = min(scores, key=lambda score: score.total)
    return SelectedFrame(cluster=cluster, sample=best.sample, score=best)


def estimate_cluster_baseline(images: list[np.ndarray]) -> np.ndarray:
    if not images:
        raise ValueError("Cannot estimate baseline from no images")
    stack = np.stack(images, axis=0).astype(np.float32)
    return np.percentile(stack, 85, axis=0).astype(np.uint8)


def score_frame(
    image: np.ndarray,
    baseline: np.ndarray,
    sample: FrameSample | None = None,
    min_sharpness: float = 800.0,
) -> FrameScore:
    if image.shape != baseline.shape:
        baseline = cv2.resize(baseline, (image.shape[1], image.shape[0]))

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    baseline_gray = cv2.cvtColor(baseline, cv2.COLOR_BGR2GRAY)
    diff = cv2.absdiff(gray, baseline_gray)
    foreground = float(np.mean(diff > 22) * 100.0)

    dark_extra = ((gray < 95) & (baseline_gray > gray + 18)).astype(np.uint8)
    dark_marks = float(np.mean(dark_extra) * 100.0)

    skin_like = _skin_like_area(image)
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    blur_penalty = max(0.0, min_sharpness - sharpness) / max(1.0, min_sharpness) * 80.0

    hand_penalty = skin_like * 2.6
    if skin_like > 5.0:
        hand_penalty += (skin_like - 5.0) * 4.0

    total = foreground * 0.8 + dark_marks * 2.4 + hand_penalty + blur_penalty
    score_sample = sample or FrameSample(index=-1, timestamp=0.0, image=image)
    return FrameScore(
        sample=score_sample,
        total=total,
        foreground=foreground,
        dark_marks=dark_marks,
        skin_like=skin_like,
        blur_penalty=blur_penalty,
        sharpness=sharpness,
    )


def _skin_like_area(image: np.ndarray) -> float:
    ycrcb = cv2.cvtColor(image, cv2.COLOR_BGR2YCrCb)
    y, cr, cb = cv2.split(ycrcb)
    mask = (y > 45) & (cr > 130) & (cr < 180) & (cb > 75) & (cb < 145)
    mask = mask.astype(np.uint8) * 255
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    image_area = image.shape[0] * image.shape[1]
    large_area = 0.0
    for contour in contours:
        area = cv2.contourArea(contour)
        if area > image_area * 0.01:
            large_area += area
    return float(large_area / image_area * 100.0)
