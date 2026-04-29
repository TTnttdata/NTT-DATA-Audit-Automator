import os
import sys
import unittest

# Ensure "audit-automator/" is on sys.path so imports like "from src..." work
TESTS_DIR = os.path.dirname(__file__)
PROJECT_ROOT = os.path.abspath(os.path.join(TESTS_DIR, ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)


class TestIngestionExtractors(unittest.TestCase):
    def test_normalize_txt(self):
        from src.ingestion.extractors.txt_extractor import normalize_txt

        doc = normalize_txt(source_uri="file:///tmp/test.txt", content_bytes=b"hello\\nworld")
        self.assertEqual(doc.mime_type, "text/plain")
        self.assertIn("hello", doc.text)
        self.assertTrue(doc.doc_id)

    def test_normalize_docx(self):
        # build a minimal docx in-memory
        from io import BytesIO

        from docx import Document  # python-docx
        from src.ingestion.extractors.docx_extractor import normalize_docx

        buf = BytesIO()
        d = Document()
        d.add_paragraph("Paragraph 1")
        d.add_paragraph("Paragraph 2")
        d.save(buf)

        doc = normalize_docx(source_uri="file:///tmp/test.docx", content_bytes=buf.getvalue())
        self.assertIn("Paragraph 1", doc.text)
        self.assertIn("Paragraph 2", doc.text)
        self.assertTrue(doc.doc_id)

    def test_normalize_xlsx(self):
        # build a minimal xlsx in-memory
        from io import BytesIO

        import openpyxl
        from src.ingestion.extractors.xlsx_extractor import normalize_xlsx

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Sheet1"
        ws["A1"] = "Header"
        ws["A2"] = "Value"

        buf = BytesIO()
        wb.save(buf)

        doc = normalize_xlsx(source_uri="file:///tmp/test.xlsx", content_bytes=buf.getvalue())
        self.assertIn("Sheet1", doc.text)
        self.assertIn("Header", doc.text)
        self.assertIn("Value", doc.text)
        self.assertTrue(doc.doc_id)


if __name__ == "__main__":
    unittest.main()
