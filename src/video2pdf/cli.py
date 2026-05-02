from __future__ import annotations

import argparse
from pathlib import Path

from .config import ProcessingConfig, parse_roi
from .pipeline import run_pipeline


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="video2pdf",
        description="Extract representative slide images from a course video and create a PDF.",
    )
    parser.add_argument("--input", "-i", required=True, type=Path, help="Input video path")
    parser.add_argument("--output-dir", "-o", type=Path, help="Output directory")
    parser.add_argument("--roi", help="Slide region as x,y,w,h. If omitted, auto ROI is estimated.")
    parser.add_argument("--frame-interval", type=float, default=1.0, help="Seconds between sampled frames")
    parser.add_argument("--similarity-threshold", type=float, default=250.0, help="Page-change threshold")
    parser.add_argument(
        "--min-cluster-seconds",
        type=float,
        default=0.0,
        help="Discard shorter clusters. Default keeps short pages to avoid missing content.",
    )
    parser.add_argument(
        "--change-confirmations",
        type=int,
        default=1,
        help="Consecutive changed samples required before splitting. Default favors recall.",
    )
    parser.add_argument("--max-frames", type=int, help="Limit sampled frames for debugging")
    parser.add_argument(
        "--min-sharpness",
        type=float,
        default=800.0,
        help="Prefer frames at or above this Laplacian sharpness score; lower values are treated as blurry.",
    )
    parser.add_argument(
        "--ocr",
        choices=("auto", "require", "off"),
        default="auto",
        help="Use OCR for text-aware dedupe. auto uses OCR when installed.",
    )
    parser.add_argument("--ocr-min-chars", type=int, default=6, help="Minimum OCR text length to trust")
    parser.add_argument(
        "--ocr-split-threshold",
        type=float,
        default=0.72,
        help="Split same-looking pages when OCR text similarity falls below this value",
    )
    parser.add_argument(
        "--ocr-duplicate-threshold",
        type=float,
        default=0.96,
        help="Merge adjacent pages when OCR text similarity is at least this value",
    )
    parser.add_argument(
        "--dedupe-image-threshold",
        type=float,
        default=350.0,
        help="Only OCR-merge adjacent pages when their visual difference is below this value",
    )
    parser.add_argument(
        "--visual-duplicate-threshold",
        type=float,
        default=260.0,
        help="Merge adjacent pages with visual difference below this value unless OCR text clearly differs",
    )
    parser.add_argument(
        "--annotation-duplicate-threshold",
        type=float,
        default=430.0,
        help="Merge adjacent pages below this looser threshold when the change looks like handwriting, hands, or blur",
    )
    parser.add_argument(
        "--blur-refine-difference-threshold",
        type=float,
        default=430.0,
        help="Replace blurry selected frames with nearby clearer frames only below this similarity threshold",
    )
    parser.add_argument(
        "--ocr-sample-interval",
        type=float,
        default=10.0,
        help="Seconds between OCR checks inside a visual cluster",
    )
    parser.add_argument("--ocr-split", action="store_true", help="Use OCR to split same-looking visual clusters")
    parser.add_argument("--no-ocr-dedupe", action="store_true", help="Skip OCR-based adjacent duplicate removal")
    parser.add_argument("--no-blur-refine", action="store_true", help="Skip nearby-frame search for blurry selected pages")
    parser.add_argument("--no-handwriting-cleanup", action="store_true", help="Skip conservative same-page handwriting cleanup")
    parser.add_argument("--debug", action="store_true", help="Write debug summary files")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    roi = parse_roi(args.roi) if args.roi else None
    config = ProcessingConfig.from_paths(
        input_path=args.input,
        output_dir=args.output_dir,
        roi=roi,
        frame_interval=args.frame_interval,
        similarity_threshold=args.similarity_threshold,
        min_cluster_seconds=args.min_cluster_seconds,
        change_confirmations=args.change_confirmations,
        debug=args.debug,
        max_frames=args.max_frames,
        min_sharpness=args.min_sharpness,
        ocr_mode=args.ocr,
        ocr_min_chars=args.ocr_min_chars,
        ocr_split_threshold=args.ocr_split_threshold,
        ocr_duplicate_threshold=args.ocr_duplicate_threshold,
        dedupe_image_threshold=args.dedupe_image_threshold,
        visual_duplicate_threshold=args.visual_duplicate_threshold,
        annotation_duplicate_threshold=args.annotation_duplicate_threshold,
        ocr_sample_interval=args.ocr_sample_interval,
        ocr_split=args.ocr_split,
        ocr_dedupe=not args.no_ocr_dedupe,
        blur_refine=not args.no_blur_refine,
        blur_refine_difference_threshold=args.blur_refine_difference_threshold,
        handwriting_cleanup=not args.no_handwriting_cleanup,
    )

    try:
        result = run_pipeline(config)
    except Exception as exc:
        parser.exit(2, f"video2pdf: error: {exc}\n")

    print(f"slides: {result.slide_count}")
    print(f"images: {config.slides_dir}")
    print(f"pdf: {config.pdf_path}")
    if config.debug:
        print(f"debug: {config.debug_dir}")
    return 0
