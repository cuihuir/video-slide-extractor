from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ROI:
    x: int
    y: int
    width: int
    height: int

    def validate_within(self, frame_width: int, frame_height: int) -> None:
        if self.x < 0 or self.y < 0:
            raise ValueError("ROI x and y must be non-negative")
        if self.width <= 0 or self.height <= 0:
            raise ValueError("ROI width and height must be positive")
        if self.x + self.width > frame_width or self.y + self.height > frame_height:
            raise ValueError(
                f"ROI {self} is outside frame bounds {frame_width}x{frame_height}"
            )

    @property
    def as_tuple(self) -> tuple[int, int, int, int]:
        return (self.x, self.y, self.width, self.height)


def parse_roi(value: str) -> ROI:
    parts = value.split(",")
    if len(parts) != 4:
        raise ValueError("ROI must use x,y,w,h format")

    try:
        x, y, width, height = (int(part.strip()) for part in parts)
    except ValueError as exc:
        raise ValueError("ROI values must be integers") from exc

    roi = ROI(x, y, width, height)
    if width <= 0 or height <= 0:
        raise ValueError("ROI width and height must be positive")
    if x < 0 or y < 0:
        raise ValueError("ROI x and y must be non-negative")
    return roi


@dataclass(frozen=True)
class ProcessingConfig:
    input_path: Path
    output_dir: Path
    roi: ROI | None = None
    frame_interval: float = 1.0
    similarity_threshold: float = 250.0
    edge_threshold: float = 12.0
    min_cluster_seconds: float = 0.0
    change_confirmations: int = 1
    debug: bool = False
    max_frames: int | None = None
    min_sharpness: float = 800.0
    ocr_mode: str = "auto"
    ocr_min_chars: int = 6
    ocr_split_threshold: float = 0.72
    ocr_duplicate_threshold: float = 0.96
    dedupe_image_threshold: float = 350.0
    visual_duplicate_threshold: float = 260.0
    annotation_duplicate_threshold: float = 430.0
    ocr_sample_interval: float = 10.0
    ocr_split: bool = False
    ocr_dedupe: bool = True
    blur_refine: bool = True
    blur_refine_difference_threshold: float = 430.0
    blur_search_seconds: float = 1.0
    blur_search_step: float = 0.25
    handwriting_cleanup: bool = True

    def __post_init__(self) -> None:
        _require_positive("frame_interval", self.frame_interval)
        _require_non_negative("similarity_threshold", self.similarity_threshold)
        _require_non_negative("min_cluster_seconds", self.min_cluster_seconds)
        _require_non_negative("min_sharpness", self.min_sharpness)
        _require_non_negative("ocr_split_threshold", self.ocr_split_threshold)
        _require_non_negative("ocr_duplicate_threshold", self.ocr_duplicate_threshold)
        _require_non_negative("dedupe_image_threshold", self.dedupe_image_threshold)
        _require_non_negative("visual_duplicate_threshold", self.visual_duplicate_threshold)
        _require_non_negative("annotation_duplicate_threshold", self.annotation_duplicate_threshold)
        _require_non_negative("ocr_sample_interval", self.ocr_sample_interval)
        _require_non_negative("blur_refine_difference_threshold", self.blur_refine_difference_threshold)
        _require_non_negative("blur_search_seconds", self.blur_search_seconds)
        _require_positive("blur_search_step", self.blur_search_step)
        if self.change_confirmations < 1:
            raise ValueError("change_confirmations must be at least 1")

    @classmethod
    def from_paths(
        cls,
        input_path: Path,
        output_dir: Path | None = None,
        roi: ROI | None = None,
        frame_interval: float = 1.0,
        similarity_threshold: float = 250.0,
        min_cluster_seconds: float = 0.0,
        change_confirmations: int = 1,
        debug: bool = False,
        max_frames: int | None = None,
        min_sharpness: float = 800.0,
        ocr_mode: str = "auto",
        ocr_min_chars: int = 6,
        ocr_split_threshold: float = 0.72,
        ocr_duplicate_threshold: float = 0.96,
        dedupe_image_threshold: float = 350.0,
        visual_duplicate_threshold: float = 260.0,
        annotation_duplicate_threshold: float = 430.0,
        ocr_sample_interval: float = 10.0,
        ocr_split: bool = False,
        ocr_dedupe: bool = True,
        blur_refine: bool = True,
        blur_refine_difference_threshold: float = 430.0,
        blur_search_seconds: float = 1.0,
        blur_search_step: float = 0.25,
        handwriting_cleanup: bool = True,
    ) -> "ProcessingConfig":
        if output_dir is None:
            output_dir = Path("outputs") / input_path.stem
        return cls(
            input_path=input_path,
            output_dir=output_dir,
            roi=roi,
            frame_interval=frame_interval,
            similarity_threshold=similarity_threshold,
            min_cluster_seconds=min_cluster_seconds,
            change_confirmations=change_confirmations,
            debug=debug,
            max_frames=max_frames,
            min_sharpness=min_sharpness,
            ocr_mode=ocr_mode,
            ocr_min_chars=ocr_min_chars,
            ocr_split_threshold=ocr_split_threshold,
            ocr_duplicate_threshold=ocr_duplicate_threshold,
            dedupe_image_threshold=dedupe_image_threshold,
            visual_duplicate_threshold=visual_duplicate_threshold,
            annotation_duplicate_threshold=annotation_duplicate_threshold,
            ocr_sample_interval=ocr_sample_interval,
            ocr_split=ocr_split,
            ocr_dedupe=ocr_dedupe,
            blur_refine=blur_refine,
            blur_refine_difference_threshold=blur_refine_difference_threshold,
            blur_search_seconds=blur_search_seconds,
            blur_search_step=blur_search_step,
            handwriting_cleanup=handwriting_cleanup,
        )

    @property
    def slides_dir(self) -> Path:
        return self.output_dir / "slides"

    @property
    def debug_dir(self) -> Path:
        return self.output_dir / "debug"

    @property
    def pdf_path(self) -> Path:
        return self.output_dir / f"{self.input_path.stem}.pdf"


def _require_non_negative(name: str, value: float) -> None:
    if value < 0:
        raise ValueError(f"{name} must be non-negative")


def _require_positive(name: str, value: float) -> None:
    if value <= 0:
        raise ValueError(f"{name} must be positive")
