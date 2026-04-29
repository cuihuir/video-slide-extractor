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
    min_sharpness: float = 500.0
    ocr_mode: str = "auto"
    ocr_min_chars: int = 6
    ocr_split_threshold: float = 0.72
    ocr_duplicate_threshold: float = 0.96
    ocr_sample_interval: float = 10.0
    ocr_dedupe: bool = True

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
        min_sharpness: float = 500.0,
        ocr_mode: str = "auto",
        ocr_min_chars: int = 6,
        ocr_split_threshold: float = 0.72,
        ocr_duplicate_threshold: float = 0.96,
        ocr_sample_interval: float = 10.0,
        ocr_dedupe: bool = True,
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
            ocr_sample_interval=ocr_sample_interval,
            ocr_dedupe=ocr_dedupe,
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
