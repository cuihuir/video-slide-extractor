from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .blur_refinement import refine_blurry_selections
from .clean_frame_selection import FrameScore
from .clean_frame_selection import SelectedFrame, select_cleanest_frame
from .config import ProcessingConfig
from .dedupe import dedupe_selected_by_visual
from .export_images import export_selected_images, write_debug_summary
from .frame_sampling import estimate_video_roi, sample_video
from .handwriting_cleanup import clean_selected_handwriting
from .ocr import create_ocr_engine, dedupe_selected_by_ocr_with_report, split_cluster_by_ocr
from .pdf_export import create_pdf
from .slide_grouping import SlideCluster, iter_clusters


@dataclass(frozen=True)
class PipelineResult:
    clusters: list[SlideCluster]
    selected: list[SelectedFrame]
    slide_count: int


def run_pipeline(config: ProcessingConfig) -> PipelineResult:
    ocr_engine = create_ocr_engine(config.ocr_mode)
    resolved_roi = config.roi or estimate_video_roi(config.input_path)
    sample_iter = sample_video(
        config.input_path,
        resolved_roi,
        config.frame_interval,
        max_frames=config.max_frames,
    )
    clusters: list[SlideCluster] = []
    selected: list[SelectedFrame] = []
    dedupe_decisions: list[dict] = []
    handwriting_decisions: list[dict] = []
    for cluster in iter_clusters(
        sample_iter,
        similarity_threshold=config.similarity_threshold,
        min_cluster_seconds=config.min_cluster_seconds,
        change_confirmations=config.change_confirmations,
    ):
        subclusters = [cluster]
        if ocr_engine is not None and config.ocr_split:
            subclusters = split_cluster_by_ocr(
                cluster,
                ocr_engine,
                min_chars=config.ocr_min_chars,
                change_threshold=config.ocr_split_threshold,
                sample_interval_seconds=config.ocr_sample_interval,
            )
        for subcluster in subclusters:
            raw_selection = select_cleanest_frame(subcluster, min_sharpness=config.min_sharpness)
            clusters.append(raw_selection.cluster)
            selected.append(raw_selection)

    if not clusters:
        raise ValueError("No slide clusters were found")

    if config.blur_refine:
        selected = refine_blurry_selections(
            config.input_path,
            resolved_roi,
            selected,
            min_sharpness=config.min_sharpness,
            max_image_difference=config.blur_refine_difference_threshold,
            search_seconds=config.blur_search_seconds,
            step_seconds=config.blur_search_step,
        )

    cleaned_selected: list[SelectedFrame] = []
    for selection in selected:
        cleanup_result = clean_selected_handwriting(
            selection,
            enabled=config.handwriting_cleanup,
        )
        cleaned_selection = _compact_selection(cleanup_result.selection)
        cleaned_selected.append(cleaned_selection)
        handwriting_decisions.append(
            {
                "cluster_index": selection.cluster.index,
                "timestamp": cleaned_selection.sample.timestamp,
                "strategy": cleanup_result.strategy,
                "cleaned_pixel_ratio": cleanup_result.cleaned_pixel_ratio,
            }
        )
    selected = cleaned_selected
    clusters = [item.cluster for item in selected]

    if ocr_engine is not None and config.ocr_dedupe:
        dedupe_result = dedupe_selected_by_ocr_with_report(
            selected,
            ocr_engine,
            min_chars=config.ocr_min_chars,
            duplicate_threshold=config.ocr_duplicate_threshold,
            max_image_difference=config.dedupe_image_threshold,
        )
        selected = dedupe_result.selected
        dedupe_decisions = dedupe_result.decisions
        clusters = [item.cluster for item in selected]

    visual_dedupe_result = dedupe_selected_by_visual(
        selected,
        max_image_difference=config.visual_duplicate_threshold,
        min_sharpness=config.min_sharpness,
        annotation_duplicate_threshold=config.annotation_duplicate_threshold,
        ocr_engine=ocr_engine,
        ocr_min_chars=config.ocr_min_chars,
        ocr_change_threshold=config.ocr_split_threshold,
    )
    selected = visual_dedupe_result.selected
    dedupe_decisions.extend(visual_dedupe_result.decisions)
    clusters = [item.cluster for item in selected]

    slide_paths = export_selected_images(selected, config.slides_dir)
    create_pdf(slide_paths, config.pdf_path)
    if config.debug:
        write_debug_summary(
            selected,
            config.debug_dir,
            dedupe_decisions=dedupe_decisions,
            handwriting_decisions=handwriting_decisions,
            roi=_roi_debug(resolved_roi),
        )

    return PipelineResult(clusters=clusters, selected=selected, slide_count=len(selected))


def _roi_debug(roi) -> dict | None:
    if roi is None:
        return None
    return {
        "x": roi.x,
        "y": roi.y,
        "width": roi.width,
        "height": roi.height,
    }


def _compact_selection(selection: SelectedFrame) -> SelectedFrame:
    cluster = selection.cluster
    empty_image = np.empty((0, 0, 3), dtype=np.uint8)
    compact_samples = [
        type(selection.sample)(
            index=sample.index,
            timestamp=sample.timestamp,
            image=empty_image,
        )
        for sample in cluster.samples
    ]
    compact_cluster = SlideCluster(index=cluster.index, samples=compact_samples)
    compact_score = FrameScore(
        sample=selection.sample,
        total=selection.score.total,
        foreground=selection.score.foreground,
        dark_marks=selection.score.dark_marks,
        skin_like=selection.score.skin_like,
        blur_penalty=selection.score.blur_penalty,
        sharpness=selection.score.sharpness,
    )
    return SelectedFrame(
        cluster=compact_cluster,
        sample=selection.sample,
        score=compact_score,
    )
