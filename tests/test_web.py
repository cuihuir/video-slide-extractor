import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from video2pdf.web import RunManager, create_app


def fake_runner(config):
    fake_runner.last_config = config
    config.slides_dir.mkdir(parents=True, exist_ok=True)
    config.pdf_path.write_bytes(b"%PDF-1.4\n% fake\n")
    return type("Result", (), {"slide_count": 3})()


class WebTest(unittest.TestCase):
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
                data={"ocr": "off", "roi": "20,90,950,540", "min_sharpness": "750"},
            )

            self.assertEqual(response.status_code, 200)
            payload = response.json()
            self.assertEqual(payload["status"], "completed")
            self.assertEqual(payload["slide_count"], 3)
            self.assertIn("20260429-233000-lesson", payload["run_id"])
            self.assertTrue((Path(tmp) / "runs" / payload["run_id"] / "input" / "lesson.mp4").exists())
            self.assertEqual(fake_runner.last_config.min_sharpness, 750.0)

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
            self.assertEqual(pdf.status_code, 200)
            self.assertEqual(pdf.content[:5], b"%PDF-")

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


if __name__ == "__main__":
    unittest.main()
