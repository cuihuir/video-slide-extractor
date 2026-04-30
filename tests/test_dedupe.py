import unittest

import cv2
import numpy as np

from video2pdf.clean_frame_selection import FrameScore, SelectedFrame
from video2pdf.dedupe import dedupe_selected_by_visual
from video2pdf.frame_sampling import FrameSample
from video2pdf.ocr import OcrPage
from video2pdf.slide_grouping import SlideCluster


class FakeOcrEngine:
    def __init__(self, texts: dict[int, str], confidences: dict[int, float] | None = None):
        self.texts = texts
        self.confidences = confidences or {}

    def recognize(self, image: np.ndarray, sample_index: int | None = None) -> OcrPage:
        key = sample_index or 0
        return OcrPage(text=self.texts.get(key, ""), confidence=self.confidences.get(key, 0.9))


def make_image(label: str = "A") -> np.ndarray:
    image = np.full((160, 240, 3), 245, dtype=np.uint8)
    cv2.putText(image, label, (40, 90), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 2)
    return image


def selected(
    index: int,
    image: np.ndarray,
    sharpness: float,
    skin_like: float = 0.0,
    dark_marks: float = 0.0,
) -> SelectedFrame:
    sample = FrameSample(index=index, timestamp=float(index), image=image)
    cluster = SlideCluster(index=index, samples=[sample])
    score = FrameScore(
        sample=sample,
        total=20.0,
        foreground=0.0,
        dark_marks=dark_marks,
        skin_like=skin_like,
        blur_penalty=max(0.0, 500.0 - sharpness) / 500.0 * 80.0,
        sharpness=sharpness,
    )
    return SelectedFrame(cluster=cluster, sample=sample, score=score)


class VisualDedupeTest(unittest.TestCase):
    def test_dedupe_visual_duplicate_keeps_sharper_frame(self):
        sharp = make_image("A")
        blurry = cv2.GaussianBlur(sharp, (17, 17), 0)
        items = [selected(0, blurry, sharpness=100.0), selected(1, sharp, sharpness=1200.0)]

        result = dedupe_selected_by_visual(items, max_image_difference=220.0, min_sharpness=500.0)

        self.assertEqual(len(result.selected), 1)
        self.assertEqual(result.selected[0].sample.index, 1)
        self.assertEqual(result.decisions[0]["reason"], "visual_duplicate")

    def test_dedupe_visual_duplicate_prefers_noticeably_sharper_frame_when_hand_is_similar(self):
        image = make_image("A")
        items = [selected(0, image, sharpness=900.0), selected(1, image, sharpness=1300.0)]

        result = dedupe_selected_by_visual(items, max_image_difference=220.0, min_sharpness=800.0)

        self.assertEqual(len(result.selected), 1)
        self.assertEqual(result.selected[0].sample.index, 1)

    def test_dedupe_visual_duplicate_does_not_merge_when_ocr_text_differs(self):
        first = selected(0, make_image("A"), sharpness=1200.0)
        second = selected(1, make_image("A"), sharpness=1200.0)
        engine = FakeOcrEngine({0: "比较多位数大小的方法", 1: "练习巩固第一题"})

        result = dedupe_selected_by_visual(
            [first, second],
            max_image_difference=220.0,
            min_sharpness=500.0,
            ocr_engine=engine,
            ocr_min_chars=4,
            ocr_change_threshold=0.72,
        )

        self.assertEqual(len(result.selected), 2)
        self.assertEqual(result.decisions[0]["action"], "keep")
        self.assertEqual(result.decisions[0]["reason"], "ocr_text_changed")

    def test_dedupe_annotation_duplicate_keeps_cleaner_base_slide(self):
        clean = make_image("A")
        annotated = clean.copy()
        cv2.rectangle(annotated, (0, 80), (56, 159), (86, 128, 185), -1)
        for offset in range(10):
            cv2.line(
                annotated,
                (72 + offset * 10, 106),
                (102 + offset * 8, 132),
                (0, 0, 0),
                2,
            )
        items = [
            selected(0, clean, sharpness=1200.0, skin_like=0.0, dark_marks=0.2),
            selected(1, annotated, sharpness=850.0, skin_like=12.0, dark_marks=3.0),
        ]

        result = dedupe_selected_by_visual(
            items,
            max_image_difference=10.0,
            min_sharpness=800.0,
            annotation_duplicate_threshold=430.0,
        )

        self.assertEqual(len(result.selected), 1)
        self.assertEqual(result.selected[0].sample.index, 0)
        self.assertEqual(result.decisions[0]["reason"], "annotation_duplicate")

    def test_dedupe_annotation_duplicate_ignores_low_confidence_ocr_change(self):
        clean = make_image("A")
        annotated = clean.copy()
        cv2.rectangle(annotated, (0, 80), (56, 159), (86, 128, 185), -1)
        items = [
            selected(0, clean, sharpness=1200.0, skin_like=0.0, dark_marks=0.2),
            selected(1, annotated, sharpness=300.0, skin_like=12.0, dark_marks=2.0),
        ]
        engine = FakeOcrEngine(
            {0: "数的加深", 1: "扫清产将认羞"},
            confidences={0: 0.95, 1: 0.60},
        )

        result = dedupe_selected_by_visual(
            items,
            max_image_difference=10.0,
            min_sharpness=800.0,
            annotation_duplicate_threshold=430.0,
            ocr_engine=engine,
            ocr_min_chars=4,
            ocr_change_threshold=0.72,
        )

        self.assertEqual(len(result.selected), 1)
        self.assertEqual(result.selected[0].sample.index, 0)


if __name__ == "__main__":
    unittest.main()
