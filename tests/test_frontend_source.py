import unittest
from pathlib import Path


class FrontendSourceTest(unittest.TestCase):
    def test_review_page_has_overlay_navigation_and_wheel_scrolling(self):
        source = Path("frontend/src/components/ReviewPage.vue").read_text(encoding="utf-8")

        self.assertIn("overlayPrevBtn", source)
        self.assertIn("overlayNextBtn", source)
        self.assertIn("nav-chevron", source)
        self.assertIn("@wheel=\"scrollThumbs\"", source)
        self.assertIn("thumbStripRef", source)
        self.assertIn("scrollCurrentThumbIntoView", source)
        self.assertIn("select(currentIndex.value + direction)", source)
        self.assertIn("removeCurrent", source)
        self.assertIn("trashSlides", source)
        self.assertIn("trashStripRef", source)
        self.assertIn("restoreSlide", source)
        self.assertIn("const current = computed(() => activeSlides.value[currentIndex.value] ?? null)", source)
        self.assertIn("回收站", source)

    def test_upload_page_uses_vertical_wide_layout(self):
        source = Path("frontend/src/components/UploadPage.vue").read_text(encoding="utf-8")

        self.assertNotIn("lg:grid-cols-[0.9fr_1.1fr]", source)
        self.assertIn("max-w-5xl", source)
        self.assertIn("mx-auto text-center", source)


if __name__ == "__main__":
    unittest.main()
