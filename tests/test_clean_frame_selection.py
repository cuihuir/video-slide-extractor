import unittest

import cv2
import numpy as np

from video2pdf.clean_frame_selection import score_frame, select_cleanest_frame
from video2pdf.frame_sampling import FrameSample
from video2pdf.slide_grouping import SlideCluster


def clean_page() -> np.ndarray:
    image = np.full((160, 240, 3), 246, dtype=np.uint8)
    cv2.rectangle(image, (20, 20), (220, 140), (200, 200, 200), 2)
    cv2.putText(image, "Topic", (45, 85), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (20, 20, 20), 2)
    return image


class CleanFrameSelectionTest(unittest.TestCase):
    def test_score_penalizes_extra_dark_marks(self):
        baseline = clean_page()
        marked = baseline.copy()
        cv2.line(marked, (40, 120), (200, 110), (0, 0, 0), 5)

        clean_score = score_frame(baseline, baseline).total
        marked_score = score_frame(marked, baseline).total

        self.assertLess(clean_score, marked_score)

    def test_select_cleanest_frame_prefers_unmarked_candidate(self):
        clean = clean_page()
        marked = clean.copy()
        cv2.line(marked, (30, 125), (210, 105), (0, 0, 0), 5)
        occluded = clean.copy()
        cv2.rectangle(occluded, (60, 30), (170, 125), (70, 130, 190), -1)
        cluster = SlideCluster(
            index=0,
            samples=[
                FrameSample(0, 0.0, marked),
                FrameSample(1, 1.0, clean),
                FrameSample(2, 2.0, occluded),
            ],
        )

        selected = select_cleanest_frame(cluster)

        self.assertEqual(selected.sample.timestamp, 1.0)

    def test_select_cleanest_frame_uses_bright_baseline_when_marks_persist(self):
        clean = clean_page()
        marked = clean.copy()
        cv2.putText(marked, "note", (80, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 2)
        marked_more = marked.copy()
        cv2.line(marked_more, (30, 125), (210, 105), (0, 0, 0), 4)
        cluster = SlideCluster(
            index=0,
            samples=[
                FrameSample(0, 0.0, clean),
                FrameSample(1, 1.0, marked),
                FrameSample(2, 2.0, marked),
                FrameSample(3, 3.0, marked_more),
            ],
        )

        selected = select_cleanest_frame(cluster)

        self.assertEqual(selected.sample.timestamp, 0.0)

    def test_select_cleanest_frame_prefers_marked_page_over_hand_occlusion(self):
        clean = clean_page()
        marked = clean.copy()
        for y in [35, 55, 115, 130]:
            cv2.line(marked, (35, y), (210, y - 5), (0, 0, 0), 3)
        hand = clean.copy()
        cv2.ellipse(hand, (135, 90), (35, 28), 0, 0, 360, (70, 130, 190), -1)
        cluster = SlideCluster(
            index=0,
            samples=[
                FrameSample(0, 0.0, hand),
                FrameSample(1, 1.0, marked),
            ],
        )

        selected = select_cleanest_frame(cluster)

        self.assertEqual(selected.sample.timestamp, 1.0)

    def test_select_cleanest_frame_prefers_sharp_marked_page_over_blurry_clean_page(self):
        clean = clean_page()
        blurry_clean = cv2.GaussianBlur(clean, (19, 19), 0)
        sharp_marked = clean.copy()
        cv2.line(sharp_marked, (35, 125), (205, 120), (0, 0, 0), 3)
        cluster = SlideCluster(
            index=0,
            samples=[
                FrameSample(0, 0.0, blurry_clean),
                FrameSample(1, 1.0, sharp_marked),
            ],
        )

        selected = select_cleanest_frame(cluster, min_sharpness=500.0)

        self.assertEqual(selected.sample.timestamp, 1.0)


if __name__ == "__main__":
    unittest.main()
