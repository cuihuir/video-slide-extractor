import unittest

import cv2
import numpy as np

from video2pdf.blur_refinement import choose_clearer_candidate
from video2pdf.clean_frame_selection import FrameScore, SelectedFrame
from video2pdf.frame_sampling import FrameSample
from video2pdf.slide_grouping import SlideCluster


def make_page() -> np.ndarray:
    image = np.full((160, 240, 3), 245, dtype=np.uint8)
    cv2.putText(image, "PAGE", (42, 90), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 2)
    return image


def selected_frame(image: np.ndarray, sharpness: float, dark_marks: float = 0.0) -> SelectedFrame:
    sample = FrameSample(index=10, timestamp=10.0, image=image)
    cluster = SlideCluster(index=1, samples=[sample])
    score = FrameScore(
        sample=sample,
        total=80.0,
        foreground=0.0,
        dark_marks=dark_marks,
        skin_like=0.0,
        blur_penalty=60.0,
        sharpness=sharpness,
    )
    return SelectedFrame(cluster=cluster, sample=sample, score=score)


class BlurRefinementTest(unittest.TestCase):
    def test_choose_clearer_candidate_replaces_similar_blurry_frame(self):
        clear = make_page()
        blurry = cv2.GaussianBlur(clear, (15, 15), 0)
        selection = selected_frame(blurry, sharpness=120.0, dark_marks=3.5)
        candidate = FrameSample(index=11, timestamp=10.25, image=clear)

        refined = choose_clearer_candidate(
            selection,
            [candidate],
            min_sharpness=800.0,
            max_image_difference=430.0,
        )

        self.assertEqual(refined.sample.index, 11)
        self.assertGreater(refined.score.sharpness, selection.score.sharpness)
        self.assertEqual(refined.score.dark_marks, 3.5)

    def test_choose_clearer_candidate_keeps_frame_when_candidate_is_different_page(self):
        blurry = cv2.GaussianBlur(make_page(), (15, 15), 0)
        different = np.full((160, 240, 3), 20, dtype=np.uint8)
        selection = selected_frame(blurry, sharpness=120.0)
        candidate = FrameSample(index=11, timestamp=10.25, image=different)

        refined = choose_clearer_candidate(
            selection,
            [candidate],
            min_sharpness=800.0,
            max_image_difference=80.0,
        )

        self.assertEqual(refined.sample.index, 10)


if __name__ == "__main__":
    unittest.main()
