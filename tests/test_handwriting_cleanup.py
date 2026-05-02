import unittest

import cv2
import numpy as np

from video2pdf.clean_frame_selection import FrameScore, SelectedFrame
from video2pdf.frame_sampling import FrameSample
from video2pdf.handwriting_cleanup import clean_selected_handwriting
from video2pdf.slide_grouping import SlideCluster


def make_selection(samples: list[FrameSample], selected_index: int) -> SelectedFrame:
    sample = samples[selected_index]
    cluster = SlideCluster(index=1, samples=samples)
    score = FrameScore(
        sample=sample,
        total=1.0,
        foreground=0.0,
        dark_marks=0.0,
        skin_like=0.0,
        blur_penalty=0.0,
        sharpness=1000.0,
    )
    return SelectedFrame(cluster=cluster, sample=sample, score=score)


def red_mark_pixels(image: np.ndarray) -> int:
    blue, green, red = cv2.split(image)
    blue = blue.astype(np.int16)
    green = green.astype(np.int16)
    red = red.astype(np.int16)
    return int(np.sum((red > 180) & (red > green + 60) & (red > blue + 60)))


class HandwritingCleanupTest(unittest.TestCase):
    def test_replaces_colored_handwriting_with_clean_candidate_pixels(self):
        clean = np.full((90, 160, 3), 245, dtype=np.uint8)
        annotated = clean.copy()
        cv2.line(annotated, (30, 45), (120, 45), (0, 0, 220), 4)
        samples = [
            FrameSample(index=0, timestamp=0.0, image=clean),
            FrameSample(index=1, timestamp=1.0, image=annotated),
        ]

        cleaned = clean_selected_handwriting(make_selection(samples, 1), enabled=True)

        before_red = red_mark_pixels(annotated)
        after_red = red_mark_pixels(cleaned.selection.sample.image)
        self.assertLess(after_red, before_red * 0.25)
        self.assertGreater(cleaned.cleaned_pixel_ratio, 0.1)
        self.assertEqual(cleaned.strategy, "candidate_restore")

    def test_keeps_selected_frame_when_no_clean_candidate_exists(self):
        annotated = np.full((90, 160, 3), 245, dtype=np.uint8)
        cv2.line(annotated, (30, 45), (120, 45), (0, 0, 220), 4)
        samples = [FrameSample(index=0, timestamp=0.0, image=annotated)]

        cleaned = clean_selected_handwriting(make_selection(samples, 0), enabled=True)

        np.testing.assert_array_equal(cleaned.selection.sample.image, annotated)
        self.assertEqual(cleaned.cleaned_pixel_ratio, 0.0)
        self.assertEqual(cleaned.strategy, "none")

    def test_replaces_black_handwriting_when_candidate_area_is_clean(self):
        clean = np.full((90, 160, 3), 245, dtype=np.uint8)
        annotated = clean.copy()
        cv2.line(annotated, (30, 45), (120, 45), (20, 20, 20), 4)
        samples = [
            FrameSample(index=0, timestamp=0.0, image=clean),
            FrameSample(index=1, timestamp=1.0, image=annotated),
        ]

        cleaned = clean_selected_handwriting(make_selection(samples, 1), enabled=True)

        self.assertGreaterEqual(int(np.min(cleaned.selection.sample.image[40:50, 30:120])), 200)
        self.assertGreater(float(np.mean(cleaned.selection.sample.image[40:50, 30:120])), 200.0)
        self.assertEqual(cleaned.strategy, "candidate_restore")

    def test_can_be_disabled(self):
        clean = np.full((90, 160, 3), 245, dtype=np.uint8)
        annotated = clean.copy()
        cv2.line(annotated, (30, 45), (120, 45), (0, 0, 220), 4)
        samples = [
            FrameSample(index=0, timestamp=0.0, image=clean),
            FrameSample(index=1, timestamp=1.0, image=annotated),
        ]

        cleaned = clean_selected_handwriting(make_selection(samples, 1), enabled=False)

        np.testing.assert_array_equal(cleaned.selection.sample.image, annotated)
        self.assertEqual(cleaned.strategy, "disabled")


if __name__ == "__main__":
    unittest.main()
