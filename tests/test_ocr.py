import unittest

import cv2
import numpy as np

from video2pdf.clean_frame_selection import FrameScore, SelectedFrame
from video2pdf.frame_sampling import FrameSample
from video2pdf.ocr import (
    OcrPage,
    dedupe_selected_by_ocr_with_report,
    dedupe_selected_by_ocr,
    normalize_ocr_text,
    split_cluster_by_ocr,
    text_similarity,
)
from video2pdf.slide_grouping import SlideCluster


class FakeOcrEngine:
    def __init__(self, texts: dict[int, str]):
        self.texts = texts

    def recognize(self, image: np.ndarray, sample_index: int | None = None) -> OcrPage:
        return OcrPage(text=self.texts.get(sample_index or 0, ""), confidence=0.9)


def page_image(label: str = "same") -> np.ndarray:
    image = np.full((160, 240, 3), 245, dtype=np.uint8)
    cv2.putText(image, label, (24, 85), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 2)
    return image


def selected(index: int, text: str, skin_like: float) -> SelectedFrame:
    image = page_image("same")
    sample = FrameSample(index=index, timestamp=float(index), image=image)
    cluster = SlideCluster(index=index, samples=[sample])
    score = FrameScore(
        sample=sample,
        total=10.0 + skin_like,
        foreground=0.0,
        dark_marks=0.0,
        skin_like=skin_like,
        blur_penalty=0.0,
        sharpness=100.0,
    )
    return SelectedFrame(cluster=cluster, sample=sample, score=score)


class OcrTest(unittest.TestCase):
    def test_normalize_ocr_text_keeps_chinese_letters_and_digits(self):
        self.assertEqual(normalize_ocr_text(" 四. 比较多位数大小的方法 123 "), "四比较多位数大小的方法123")

    def test_text_similarity_detects_similar_and_different_text(self):
        self.assertGreater(text_similarity("练习巩固第1题", "练习巩固第1题"), 0.98)
        self.assertLess(text_similarity("比较多位数大小的方法", "练习巩固"), 0.6)

    def test_split_cluster_by_ocr_splits_same_layout_when_text_changes(self):
        image = page_image("same")
        samples = [
            FrameSample(0, 0.0, image),
            FrameSample(1, 1.0, image),
            FrameSample(2, 2.0, image),
            FrameSample(3, 3.0, image),
        ]
        cluster = SlideCluster(index=0, samples=samples)
        engine = FakeOcrEngine(
            {
                0: "四 比较多位数大小的方法",
                1: "四 比较多位数大小的方法",
                2: "练习巩固 第一题",
                3: "练习巩固 第一题",
            }
        )

        clusters = split_cluster_by_ocr(
            cluster,
            engine,
            min_chars=4,
            change_threshold=0.72,
            sample_interval_seconds=0.0,
        )

        self.assertEqual(len(clusters), 2)
        self.assertEqual([sample.index for sample in clusters[0].samples], [0, 1])
        self.assertEqual([sample.index for sample in clusters[1].samples], [2, 3])

    def test_dedupe_selected_by_ocr_keeps_less_hand_when_text_is_same(self):
        items = [selected(0, "练习巩固第一题", 12.0), selected(1, "练习巩固第一题", 0.0)]
        engine = FakeOcrEngine({0: "练习巩固第一题", 1: "练习巩固第一题"})

        deduped = dedupe_selected_by_ocr(
            items,
            engine,
            min_chars=4,
            duplicate_threshold=0.95,
        )

        self.assertEqual(len(deduped), 1)
        self.assertEqual(deduped[0].sample.index, 1)

    def test_dedupe_selected_by_ocr_reports_dropped_duplicate_reason(self):
        items = [selected(0, "练习巩固第一题", 12.0), selected(1, "练习巩固第一题", 0.0)]
        engine = FakeOcrEngine({0: "练习巩固第一题", 1: "练习巩固第一题"})

        result = dedupe_selected_by_ocr_with_report(
            items,
            engine,
            min_chars=4,
            duplicate_threshold=0.95,
        )

        self.assertEqual(len(result.selected), 1)
        self.assertEqual(result.decisions[0]["action"], "merge")
        self.assertEqual(result.decisions[0]["reason"], "ocr_duplicate")
        self.assertGreaterEqual(result.decisions[0]["text_similarity"], 0.95)

    def test_dedupe_selected_by_ocr_keeps_different_text(self):
        items = [selected(0, "比较多位数大小的方法", 0.0), selected(1, "练习巩固第一题", 0.0)]
        engine = FakeOcrEngine({0: "比较多位数大小的方法", 1: "练习巩固第一题"})

        deduped = dedupe_selected_by_ocr(
            items,
            engine,
            min_chars=4,
            duplicate_threshold=0.95,
        )

        self.assertEqual(len(deduped), 2)

    def test_dedupe_selected_by_ocr_keeps_same_text_when_images_are_very_different(self):
        left = selected(0, "练习巩固", 0.0)
        right = selected(1, "练习巩固", 0.0)
        right.sample.image[:] = 20
        engine = FakeOcrEngine({0: "练习巩固", 1: "练习巩固"})

        result = dedupe_selected_by_ocr_with_report(
            [left, right],
            engine,
            min_chars=4,
            duplicate_threshold=0.95,
            max_image_difference=80.0,
        )

        self.assertEqual(len(result.selected), 2)


if __name__ == "__main__":
    unittest.main()
