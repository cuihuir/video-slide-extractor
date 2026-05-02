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

    def test_upload_page_supports_batch_progress_and_review_links(self):
        upload = Path("frontend/src/components/UploadPage.vue").read_text(encoding="utf-8")
        api = Path("frontend/src/lib/api.ts").read_text(encoding="utf-8")
        types = Path("frontend/src/types.ts").read_text(encoding="utf-8")

        self.assertIn("BatchRecord", types)
        self.assertIn("createBatch", api)
        self.assertIn("getBatch", api)
        self.assertIn("multiple", upload)
        self.assertIn("selectedFiles", upload)
        self.assertIn("batchRun", upload)
        self.assertIn("batchProgress", upload)
        self.assertIn("处理进度", upload)
        self.assertIn("待审阅", upload)
        self.assertIn("run.review_url", upload)
        self.assertIn("handwritingCleanup", upload)
        self.assertIn("handwriting_cleanup", upload)
        self.assertIn("手写清理", upload)

    def test_upload_page_restores_last_batch_after_returning_from_review(self):
        upload = Path("frontend/src/components/UploadPage.vue").read_text(encoding="utf-8")

        self.assertIn("LAST_BATCH_KEY", upload)
        self.assertIn("rememberBatch(batch.batch_id)", upload)
        self.assertIn("window.localStorage.setItem(LAST_BATCH_KEY, batchId)", upload)
        self.assertIn("restoreBatch", upload)
        self.assertIn("new URLSearchParams(window.location.search).get('batch')", upload)
        self.assertIn("window.localStorage.getItem(LAST_BATCH_KEY)", upload)
        self.assertIn("onMounted(restoreBatch)", upload)

    def test_upload_page_supports_multiple_batch_sessions(self):
        upload = Path("frontend/src/components/UploadPage.vue").read_text(encoding="utf-8")

        self.assertIn("BATCH_HISTORY_KEY", upload)
        self.assertIn("TAB_BATCH_KEY", upload)
        self.assertIn("batchHistory", upload)
        self.assertIn("loadBatchHistory", upload)
        self.assertIn("saveBatchHistory", upload)
        self.assertIn("selectBatch", upload)
        self.assertIn("startNewBatch", upload)
        self.assertIn("批次工作台", upload)
        self.assertIn("新建批次", upload)
        self.assertIn(":disabled=\"!selectedFiles.length || isUploading\"", upload)
        self.assertNotIn(":disabled=\"!selectedFiles.length || isSubmitting\"", upload)

    def test_batch_selection_and_review_pdf_links_are_obvious_and_refreshable(self):
        upload = Path("frontend/src/components/UploadPage.vue").read_text(encoding="utf-8")
        review = Path("frontend/src/components/ReviewPage.vue").read_text(encoding="utf-8")

        self.assertIn("点哪框哪个", upload)
        self.assertIn("ring-2 ring-mint-600", upload)
        self.assertIn("pdfHref", review)
        self.assertIn("pdfHref.value = run.pdf_url", review)
        self.assertIn(":href=\"pdfHref\"", review)


if __name__ == "__main__":
    unittest.main()
