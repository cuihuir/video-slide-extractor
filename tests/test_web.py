import tempfile
import threading
import unittest
from pathlib import Path
import re

from fastapi.testclient import TestClient
from PIL import Image

from video2pdf.web import RunManager, create_app


def fake_runner(config):
    fake_runner.last_config = config
    config.slides_dir.mkdir(parents=True, exist_ok=True)
    for index in range(1, 4):
        Image.new("RGB", (80, 50), (index * 40, index * 30, index * 20)).save(
            config.slides_dir / f"slide_{index:03d}.png"
        )
    config.pdf_path.write_bytes(b"%PDF-1.4\n% fake\n")
    return type("Result", (), {"slide_count": 3})()


class WebTest(unittest.TestCase):
    def test_batch_upload_creates_runs_and_reports_completed_progress(self):
        with tempfile.TemporaryDirectory() as tmp:
            manager = RunManager(
                runs_dir=Path(tmp) / "runs",
                runner=fake_runner,
                clock=lambda: "20260430-101500",
                run_in_background=False,
            )
            client = TestClient(create_app(manager))

            response = client.post(
                "/api/batches",
                files=[
                    ("videos", ("lesson-a.mp4", b"video a", "video/mp4")),
                    ("videos", ("lesson-b.mp4", b"video b", "video/mp4")),
                ],
                data={"ocr": "off"},
            )

            self.assertEqual(response.status_code, 200)
            payload = response.json()
            self.assertEqual(payload["total"], 2)
            self.assertEqual(payload["completed"], 2)
            self.assertEqual(payload["failed"], 0)
            self.assertEqual(len(payload["runs"]), 2)
            self.assertTrue(payload["runs"][0]["review_url"].startswith("/review/"))
            self.assertIn("20260430-101500-lesson-a", payload["runs"][0]["run_id"])
            self.assertIn("20260430-101500-lesson-b", payload["runs"][1]["run_id"])

            status = client.get(f"/api/batches/{payload['batch_id']}")

            self.assertEqual(status.status_code, 200)
            self.assertEqual(status.json()["completed"], 2)
            self.assertEqual(status.json()["total"], 2)

    def test_batch_status_shows_limited_parallel_queue_counts(self):
        class BlockingRunner:
            def __init__(self) -> None:
                self.started = threading.Event()
                self.release = threading.Event()

            def __call__(self, config):
                self.started.set()
                self.release.wait(timeout=5)
                return fake_runner(config)

        with tempfile.TemporaryDirectory() as tmp:
            runner = BlockingRunner()
            manager = RunManager(
                runs_dir=Path(tmp) / "runs",
                runner=runner,
                clock=lambda: "20260430-101600",
                run_in_background=True,
                max_workers=1,
            )
            client = TestClient(create_app(manager))

            try:
                created = client.post(
                    "/api/batches",
                    files=[
                        ("videos", ("lesson-a.mp4", b"video a", "video/mp4")),
                        ("videos", ("lesson-b.mp4", b"video b", "video/mp4")),
                    ],
                    data={"ocr": "off"},
                ).json()
                self.assertTrue(runner.started.wait(timeout=2))

                status = client.get(f"/api/batches/{created['batch_id']}").json()

                self.assertEqual(status["total"], 2)
                self.assertEqual(status["running"], 1)
                self.assertEqual(status["queued"], 1)
                self.assertEqual(status["completed"], 0)
            finally:
                runner.release.set()
                manager.shutdown(wait=True)

    def test_upload_creates_timestamped_run_and_returns_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            manager = RunManager(
                runs_dir=Path(tmp) / "runs",
                runner=fake_runner,
                clock=lambda: "20260429-233000",
                run_in_background=False,
            )
            client = TestClient(create_app(manager))

            response = client.post(
                "/api/runs",
                files={"video": ("lesson.mp4", b"video bytes", "video/mp4")},
                data={
                    "ocr": "off",
                    "roi": "20,90,950,540",
                    "min_sharpness": "750",
                    "visual_duplicate_threshold": "180",
                    "annotation_duplicate_threshold": "420",
                    "ocr_split": "true",
                    "handwriting_cleanup": "false",
                },
            )

            self.assertEqual(response.status_code, 200)
            payload = response.json()
            self.assertEqual(payload["status"], "completed")
            self.assertEqual(payload["slide_count"], 3)
            self.assertIn("20260429-233000-lesson", payload["run_id"])
            self.assertTrue((Path(tmp) / "runs" / payload["run_id"] / "input" / "lesson.mp4").exists())
            self.assertEqual(fake_runner.last_config.min_sharpness, 750.0)
            self.assertEqual(fake_runner.last_config.visual_duplicate_threshold, 180.0)
            self.assertEqual(fake_runner.last_config.annotation_duplicate_threshold, 420.0)
            self.assertTrue(fake_runner.last_config.ocr_split)
            self.assertFalse(fake_runner.last_config.handwriting_cleanup)

    def test_status_and_pdf_download_use_run_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            manager = RunManager(
                runs_dir=Path(tmp) / "runs",
                runner=fake_runner,
                clock=lambda: "20260429-233100",
                run_in_background=False,
            )
            client = TestClient(create_app(manager))
            created = client.post(
                "/api/runs",
                files={"video": ("lesson.mp4", b"video bytes", "video/mp4")},
                data={"ocr": "off"},
            ).json()

            status = client.get(f"/api/runs/{created['run_id']}")
            pdf = client.get(f"/api/runs/{created['run_id']}/pdf")

            self.assertEqual(status.status_code, 200)
            self.assertEqual(status.json()["status"], "completed")
            self.assertEqual(status.json()["review_url"], f"/review/{created['run_id']}")
            self.assertEqual(pdf.status_code, 200)
            self.assertEqual(pdf.content[:5], b"%PDF-")

    def test_review_api_lists_slides_and_rebuilds_pdf_in_selected_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            manager = RunManager(
                runs_dir=Path(tmp) / "runs",
                runner=fake_runner,
                clock=lambda: "20260429-233300",
                run_in_background=False,
            )
            client = TestClient(create_app(manager))
            created = client.post(
                "/api/runs",
                files={"video": ("lesson.mp4", b"video bytes", "video/mp4")},
                data={"ocr": "off"},
            ).json()

            slides = client.get(f"/api/runs/{created['run_id']}/slides")
            rebuild = client.post(
                f"/api/runs/{created['run_id']}/rebuild-pdf",
                json={"slides": ["slide_003.png", "slide_001.png"]},
            )

            self.assertEqual(slides.status_code, 200)
            self.assertEqual([item["filename"] for item in slides.json()["slides"]], [
                "slide_001.png",
                "slide_002.png",
                "slide_003.png",
            ])
            self.assertEqual(rebuild.status_code, 200)
            self.assertEqual(rebuild.json()["slide_count"], 2)
            self.assertRegex(rebuild.json()["pdf_url"], rf"/api/runs/{created['run_id']}/pdf\?v=\d+")
            self.assertTrue((Path(tmp) / "runs" / created["run_id"] / "review.json").exists())

    def test_pdf_download_disables_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            manager = RunManager(
                runs_dir=Path(tmp) / "runs",
                runner=fake_runner,
                clock=lambda: "20260429-233310",
                run_in_background=False,
            )
            client = TestClient(create_app(manager))
            created = client.post(
                "/api/runs",
                files={"video": ("lesson.mp4", b"video bytes", "video/mp4")},
                data={"ocr": "off"},
            ).json()

            response = client.get(f"/api/runs/{created['run_id']}/pdf")

            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers["cache-control"], "no-store")

    def test_upload_rejects_invalid_visual_duplicate_threshold_with_readable_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            manager = RunManager(
                runs_dir=Path(tmp) / "runs",
                runner=fake_runner,
                clock=lambda: "20260429-233400",
                run_in_background=False,
            )
            client = TestClient(create_app(manager))

            response = client.post(
                "/api/runs",
                files={"video": ("lesson.mp4", b"video bytes", "video/mp4")},
                data={"ocr": "off", "visual_duplicate_threshold": "-1"},
            )

            self.assertEqual(response.status_code, 400)
            self.assertIn("visual_duplicate_threshold", response.json()["detail"])

    def test_upload_rejects_non_numeric_visual_duplicate_threshold_with_readable_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            manager = RunManager(
                runs_dir=Path(tmp) / "runs",
                runner=fake_runner,
                clock=lambda: "20260429-233500",
                run_in_background=False,
            )
            client = TestClient(create_app(manager))

            response = client.post(
                "/api/runs",
                files={"video": ("lesson.mp4", b"video bytes", "video/mp4")},
                data={"ocr": "off", "visual_duplicate_threshold": "abc"},
            )

            self.assertEqual(response.status_code, 400)
            self.assertIsInstance(response.json()["detail"], str)
            self.assertIn("visual_duplicate_threshold", response.json()["detail"])

    def test_home_page_serves_upload_interface(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = TestClient(
                create_app(
                    RunManager(
                        runs_dir=Path(tmp) / "runs",
                        runner=fake_runner,
                        clock=lambda: "20260429-233200",
                        run_in_background=False,
                    )
                )
            )

            response = client.get("/")

            self.assertEqual(response.status_code, 200)
            self.assertIn("视频转 PDF", response.text)

    def test_default_threshold_inputs_are_browser_valid(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = TestClient(
                create_app(
                    RunManager(
                        runs_dir=Path(tmp) / "runs",
                        runner=fake_runner,
                        clock=lambda: "20260429-233600",
                        run_in_background=False,
                    )
                )
            )

            response = client.get("/")

            self.assertEqual(response.status_code, 200)
            self.assert_browser_valid_number(response.text, "visual_duplicate_threshold")
            self.assert_browser_valid_number(response.text, "annotation_duplicate_threshold")

    def test_review_page_uses_large_viewer_with_thumbnail_strip(self):
        with tempfile.TemporaryDirectory() as tmp:
            manager = RunManager(
                runs_dir=Path(tmp) / "runs",
                runner=fake_runner,
                clock=lambda: "20260429-233700",
                run_in_background=False,
            )
            client = TestClient(create_app(manager))
            created = client.post(
                "/api/runs",
                files={"video": ("lesson.mp4", b"video bytes", "video/mp4")},
                data={"ocr": "off"},
            ).json()

            response = client.get(f"/review/{created['run_id']}")

            self.assertEqual(response.status_code, 200)
            self.assertIn('id="mainImage"', response.text)
            self.assertIn('id="thumbStrip"', response.text)
            self.assertIn('id="deleteBtn"', response.text)
            self.assertIn('id="movePrevBtn"', response.text)
            self.assertNotIn('class="grid"', response.text)

    def test_serves_built_frontend_when_dist_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            dist = Path(tmp) / "dist"
            assets = dist / "assets"
            assets.mkdir(parents=True)
            (dist / "index.html").write_text('<div id="app">built frontend</div>', encoding="utf-8")
            (assets / "app.js").write_text("console.log('ok')", encoding="utf-8")
            manager = RunManager(
                runs_dir=Path(tmp) / "runs",
                runner=fake_runner,
                clock=lambda: "20260429-233800",
                run_in_background=False,
            )
            client = TestClient(create_app(manager, frontend_dist=dist))

            response = client.get("/")

            self.assertEqual(response.status_code, 200)
            self.assertIn("built frontend", response.text)

    def assert_browser_valid_number(self, html: str, name: str) -> None:
        match = re.search(rf'<input name="{name}"[^>]+>', html)
        self.assertIsNotNone(match, name)
        tag = match.group(0)
        attrs = dict(re.findall(r'([a-z_]+)="([^"]*)"', tag))
        value = float(attrs["value"])
        minimum = float(attrs.get("min", "0"))
        step = attrs.get("step", "1")
        if step == "any":
            return
        quotient = (value - minimum) / float(step)
        self.assertAlmostEqual(quotient, round(quotient), places=8)


if __name__ == "__main__":
    unittest.main()
