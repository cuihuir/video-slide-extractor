import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from video2pdf.clean_frame_selection import FrameScore, SelectedFrame
from video2pdf.export_images import export_selected_images, write_debug_summary
from video2pdf.frame_sampling import FrameSample
from video2pdf.pdf_export import create_pdf
from video2pdf.slide_grouping import SlideCluster


def selected_frame(index: int, color: int) -> SelectedFrame:
    image = np.full((90, 160, 3), color, dtype=np.uint8)
    sample = FrameSample(index=index, timestamp=float(index), image=image)
    cluster = SlideCluster(index=index, samples=[sample])
    score = FrameScore(
        sample=sample,
        total=1.0,
        foreground=0.0,
        dark_marks=0.0,
        skin_like=0.0,
        blur_penalty=0.0,
        sharpness=100.0,
    )
    return SelectedFrame(cluster=cluster, sample=sample, score=score)


class ExportersTest(unittest.TestCase):
    def test_export_selected_images_writes_numbered_pngs(self):
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp) / "slides"
            paths = export_selected_images(
                [selected_frame(0, 30), selected_frame(1, 220)],
                output_dir,
            )

            self.assertEqual([path.name for path in paths], ["slide_001.png", "slide_002.png"])
            with Image.open(paths[0]) as image:
                self.assertEqual(image.size, (160, 90))

    def test_export_selected_images_removes_stale_numbered_pngs(self):
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp) / "slides"
            output_dir.mkdir()
            stale = output_dir / "slide_999.png"
            stale.write_bytes(b"old")

            export_selected_images([selected_frame(0, 30)], output_dir)

            self.assertFalse(stale.exists())
            self.assertEqual(
                [path.name for path in sorted(output_dir.glob("slide_*.png"))],
                ["slide_001.png"],
            )

    def test_write_debug_summary_records_clusters_and_scores(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_debug_summary(
                [selected_frame(0, 30)],
                Path(tmp),
                dedupe_decisions=[{"action": "drop", "reason": "ocr_duplicate"}],
                handwriting_decisions=[{"strategy": "candidate_restore", "cleaned_pixel_ratio": 1.2}],
                roi={"x": 20, "y": 90, "width": 950, "height": 540},
            )
            data = json.loads(path.read_text(encoding="utf-8"))

            self.assertEqual(data["slide_count"], 1)
            self.assertEqual(data["slides"][0]["timestamp"], 0.0)
            self.assertEqual(data["dedupe_decisions"][0]["reason"], "ocr_duplicate")
            self.assertEqual(data["handwriting_decisions"][0]["strategy"], "candidate_restore")
            self.assertEqual(data["roi"]["width"], 950)

    def test_create_pdf_writes_multipage_pdf(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            image_path = tmp_path / "slide_001.png"
            Image.fromarray(np.full((90, 160, 3), 180, dtype=np.uint8)).save(image_path)
            pdf_path = tmp_path / "deck.pdf"

            create_pdf([image_path], pdf_path)

            self.assertTrue(pdf_path.exists())
            self.assertGreater(pdf_path.stat().st_size, 100)
            self.assertEqual(pdf_path.read_bytes()[:5], b"%PDF-")


if __name__ == "__main__":
    unittest.main()
