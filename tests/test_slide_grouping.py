import unittest

import cv2
import numpy as np

from video2pdf.frame_sampling import FrameSample
from video2pdf.slide_grouping import cluster_samples, image_difference, iter_clusters


def make_page(text: str) -> np.ndarray:
    image = np.full((160, 240, 3), 245, dtype=np.uint8)
    cv2.putText(image, text, (24, 85), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (0, 0, 0), 3)
    return image


def add_hand(image: np.ndarray, x: int) -> np.ndarray:
    hand = image.copy()
    cv2.ellipse(hand, (x, 95), (42, 28), 0, 0, 360, (70, 130, 190), -1)
    return hand


class SlideGroupingTest(unittest.TestCase):
    def test_image_difference_is_low_for_small_marks_and_high_for_page_change(self):
        page = make_page("A")
        marked = page.copy()
        cv2.line(marked, (20, 130), (80, 130), (0, 0, 0), 2)
        other = make_page("B")

        self.assertLess(image_difference(page, marked).combined, 18.0)
        self.assertGreater(image_difference(page, other).combined, 18.0)

    def test_image_difference_ignores_moving_hand_on_same_page(self):
        page = make_page("A")
        hand_left = add_hand(page, 80)
        hand_right = add_hand(page, 160)

        self.assertLess(image_difference(hand_left, hand_right).combined, 18.0)

    def test_cluster_samples_splits_confirmed_page_changes(self):
        samples = [
            FrameSample(0, 0.0, make_page("A")),
            FrameSample(1, 1.0, make_page("A")),
            FrameSample(2, 2.0, make_page("B")),
            FrameSample(3, 3.0, make_page("B")),
            FrameSample(4, 4.0, make_page("B")),
        ]

        clusters = cluster_samples(
            samples,
            similarity_threshold=18.0,
            min_cluster_seconds=0.0,
            change_confirmations=1,
        )

        self.assertEqual(len(clusters), 2)
        self.assertEqual([sample.timestamp for sample in clusters[0].samples], [0.0, 1.0])
        self.assertEqual([sample.timestamp for sample in clusters[1].samples], [2.0, 3.0, 4.0])

    def test_cluster_samples_keeps_temporary_large_mark_with_same_page(self):
        page = make_page("A")
        heavily_marked = page.copy()
        cv2.rectangle(heavily_marked, (20, 20), (140, 120), (0, 0, 0), 4)
        lightly_marked = heavily_marked.copy()
        cv2.line(lightly_marked, (20, 130), (90, 130), (0, 0, 0), 2)
        samples = [
            FrameSample(0, 0.0, page),
            FrameSample(1, 1.0, heavily_marked),
            FrameSample(2, 2.0, lightly_marked),
            FrameSample(3, 3.0, page),
        ]

        clusters = cluster_samples(
            samples,
            similarity_threshold=18.0,
            min_cluster_seconds=0.0,
            change_confirmations=2,
        )

        self.assertEqual(len(clusters), 1)

    def test_cluster_samples_recall_mode_keeps_single_sample_pages(self):
        samples = [
            FrameSample(0, 0.0, make_page("A")),
            FrameSample(1, 1.0, make_page("B")),
            FrameSample(2, 2.0, make_page("W")),
        ]

        clusters = cluster_samples(
            samples,
            similarity_threshold=18.0,
            min_cluster_seconds=0.0,
            change_confirmations=1,
        )

        self.assertEqual(len(clusters), 3)
        self.assertEqual([cluster.samples[0].timestamp for cluster in clusters], [0.0, 1.0, 2.0])

    def test_iter_clusters_supports_streaming_sample_input(self):
        def sample_stream():
            yield FrameSample(0, 0.0, make_page("A"))
            yield FrameSample(1, 1.0, make_page("B"))
            yield FrameSample(2, 2.0, make_page("W"))

        clusters = list(
            iter_clusters(
                sample_stream(),
                similarity_threshold=18.0,
                min_cluster_seconds=0.0,
                change_confirmations=1,
            )
        )

        self.assertEqual(len(clusters), 3)


if __name__ == "__main__":
    unittest.main()
