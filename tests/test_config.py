import unittest
from pathlib import Path

from video2pdf.config import ProcessingConfig, ROI, parse_roi


class ROITest(unittest.TestCase):
    def test_parse_roi_accepts_comma_separated_coordinates(self):
        self.assertEqual(parse_roi("10,20,300,400"), ROI(10, 20, 300, 400))

    def test_parse_roi_rejects_invalid_values(self):
        with self.assertRaises(ValueError):
            parse_roi("10,20,0,400")

        with self.assertRaises(ValueError):
            parse_roi("10,20,300")

    def test_roi_validates_bounds(self):
        roi = ROI(10, 20, 300, 400)
        roi.validate_within(640, 480)

        with self.assertRaises(ValueError):
            roi.validate_within(200, 480)

    def test_default_output_dir_uses_input_stem(self):
        config = ProcessingConfig.from_paths(input_path=Path("videos/1-1.mp4"))
        self.assertEqual(config.output_dir, Path("outputs/1-1"))
        self.assertEqual(config.slides_dir, Path("outputs/1-1/slides"))
        self.assertEqual(config.pdf_path, Path("outputs/1-1/1-1.pdf"))

    def test_defaults_prioritize_not_missing_pages_over_deduplication(self):
        config = ProcessingConfig.from_paths(input_path=Path("videos/1-1.mp4"))

        self.assertEqual(config.frame_interval, 1.0)
        self.assertEqual(config.similarity_threshold, 250.0)
        self.assertEqual(config.min_cluster_seconds, 0.0)
        self.assertEqual(config.change_confirmations, 1)

    def test_ocr_defaults_are_enabled_in_auto_mode(self):
        config = ProcessingConfig.from_paths(input_path=Path("videos/1-1.mp4"))

        self.assertEqual(config.ocr_mode, "auto")
        self.assertTrue(config.ocr_dedupe)
        self.assertFalse(config.ocr_split)
        self.assertEqual(config.ocr_min_chars, 6)
        self.assertEqual(config.min_sharpness, 800.0)
        self.assertEqual(config.visual_duplicate_threshold, 260.0)
        self.assertTrue(config.blur_refine)
        self.assertEqual(config.blur_refine_difference_threshold, 430.0)
        self.assertTrue(config.handwriting_cleanup)

    def test_rejects_negative_visual_duplicate_threshold(self):
        with self.assertRaisesRegex(ValueError, "visual_duplicate_threshold must be non-negative"):
            ProcessingConfig.from_paths(
                input_path=Path("videos/1-1.mp4"),
                visual_duplicate_threshold=-1.0,
            )


if __name__ == "__main__":
    unittest.main()
