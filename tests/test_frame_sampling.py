import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from video2pdf.config import ROI
from video2pdf.frame_sampling import (
    FrameSample,
    crop_frame,
    estimate_consensus_roi,
    estimate_slide_roi,
    sample_video,
)


class FrameSamplingTest(unittest.TestCase):
    def test_estimate_slide_roi_finds_largest_bright_document_region(self):
        frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        frame[:] = (210, 170, 20)
        frame[24:650, 40:970] = (246, 246, 246)
        frame[120:340, 1030:1240] = (80, 80, 80)

        roi = estimate_slide_roi(frame)

        self.assertLessEqual(abs(roi.x - 40), 12)
        self.assertLessEqual(abs(roi.y - 24), 12)
        self.assertLessEqual(abs(roi.width - 930), 24)
        self.assertLessEqual(abs(roi.height - 626), 24)

    def test_estimate_consensus_roi_ignores_intro_frame_and_uses_stable_document(self):
        intro = np.zeros((720, 1280, 3), dtype=np.uint8)
        intro[:] = (20, 20, 20)
        page_a = np.zeros((720, 1280, 3), dtype=np.uint8)
        page_a[:] = (210, 170, 20)
        page_a[90:630, 20:970] = (246, 246, 246)
        page_b = np.zeros((720, 1280, 3), dtype=np.uint8)
        page_b[:] = (210, 170, 20)
        page_b[92:628, 24:966] = (246, 246, 246)

        roi = estimate_consensus_roi([intro, page_a, page_b])

        self.assertLessEqual(abs(roi.x - 22), 12)
        self.assertLessEqual(abs(roi.y - 91), 12)
        self.assertLessEqual(abs(roi.width - 946), 24)
        self.assertLessEqual(abs(roi.height - 538), 24)

    def test_crop_frame_returns_configured_roi(self):
        frame = np.zeros((100, 200, 3), dtype=np.uint8)
        frame[20:70, 30:110] = (255, 255, 255)

        cropped = crop_frame(frame, ROI(30, 20, 80, 50))

        self.assertEqual(cropped.shape, (50, 80, 3))
        self.assertEqual(int(cropped.mean()), 255)

    def test_sample_video_yields_timestamped_cropped_frames(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tiny.mp4"
            writer = cv2.VideoWriter(
                str(path),
                cv2.VideoWriter_fourcc(*"mp4v"),
                2.0,
                (64, 48),
            )
            for index in range(6):
                frame = np.full((48, 64, 3), index * 20, dtype=np.uint8)
                writer.write(frame)
            writer.release()

            samples = list(sample_video(path, ROI(0, 0, 64, 48), frame_interval=1.0))

        self.assertEqual(len(samples), 3)
        self.assertIsInstance(samples[0], FrameSample)
        self.assertAlmostEqual(samples[1].timestamp, 1.0, places=1)
        self.assertEqual(samples[0].image.shape, (48, 64, 3))


if __name__ == "__main__":
    unittest.main()
