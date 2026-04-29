from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .clean_frame_selection import FrameScore
from .clean_frame_selection import SelectedFrame, select_cleanest_frame
from .config import ProcessingConfig
from .export_images import export_selected_images, write_debug_summary
from .frame_sampling import sample_video
from .ocr import create_ocr_engine, dedupe_selected_by_ocr, split_cluster_by_ocr
from .pdf_export import create_pdf
from .slide_grouping import SlideCluster, iter_clusters


@dataclass(frozen=True)
class PipelineResult:
    clusters: list[SlideCluster]
    selected: list[SelectedFrame]
    slide_count: int


def run_pipeline(config: ProcessingConfig) -> PipelineResult:
    ocr_engine = create_ocr_engine(config.ocr_mode)
    sample_iter = sample_video(
        config.input_path,
        config.roi,
        config.frame_interval,
        max_frames=config.max_frames,
    )
    clusters: list[SlideCluster] = []
    selected: list[SelectedFrame] = []
    for cluster in iter_clusters(
        sample_iter,
        similarity_threshold=config.similarity_threshold,
        min_cluster_seconds=config.min_cluster_seconds,
        change_confirmations=config.change_confirmations,
    ):
        subclusters = [cluster]
        if ocr_engine is not None:
            subclusters = split_cluster_by_ocr(
                cluster,
                ocr_engine,
                min_chars=config.ocr_min_chars,
                change_threshold=config.ocr_split_threshold,
                sample_interval_seconds=config.ocr_sample_interval,
            )
        for subcluster in subclusters:
            selection = _compact_selection(
                select_cleanest_frame(subcluster, min_sharpness=config.min_sharpness)
            )
            clusters.append(selection.cluster)
            selected.append(selection)

    if not clusters:
        raise ValueError("No slide clusters were found")

    if ocr_engine is not None and config.ocr_dedupe:
        selected = dedupe_selected_by_ocr(
            selected,
            ocr_engine,
            min_chars=config.ocr_min_chars,
            duplicate_threshold=config.ocr_duplicate_threshold,
        )
        clusters = [item.cluster for item in selected]

    slide_paths = export_selected_images(selected, config.slides_dir)
    create_pdf(slide_paths, config.pdf_path)
    if config.debug:
        write_debug_summary(selected, config.debug_dir)

    return PipelineResult(clusters=clusters, selected=selected, slide_count=len(selected))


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
