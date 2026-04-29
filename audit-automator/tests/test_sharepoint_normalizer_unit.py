import os
import sys
import unittest
from dataclasses import asdict

# Ensure "audit-automator/src" is importable as top-level package "src" when tests are run from repo root.
_THIS_DIR = os.path.dirname(__file__)
_AUDIT_AUTOMATOR_ROOT = os.path.abspath(os.path.join(_THIS_DIR, ".."))
if _AUDIT_AUTOMATOR_ROOT not in sys.path:
    sys.path.insert(0, _AUDIT_AUTOMATOR_ROOT)

from src.clients.m365_sharepoint_client import M365SharePointClient, SharePointLocation
from src.ingestion.sharepoint_normalizer import normalize_sharepoint_sources


class FakeMsalApp:
    def acquire_token_silent(self, scopes, account=None):
        return None

    def acquire_token_for_client(self, scopes):
        return {"access_token": "token"}


class FakeSharePointClient(M365SharePointClient):
    def __init__(self):
        super().__init__(
            tenant_id="t",
            client_id="c",
            cert_thumbprint="thumb",
            private_key_pem="-----BEGIN PRIVATE KEY-----\\n...",
            location=SharePointLocation(
                site_url="https://tenant.sharepoint.com/sites/allcompany",
                library="Shared Documents",
                source_folder="/source_documents",
                output_folder="/output/intermediate/normalized_docs",
            ),
            session=None,
            msal_app=FakeMsalApp(),
        )
        self.uploads = []
        self.downloads = []

    def list_children(self, folder_path: str):
        # One supported file + one folder + one unsupported file
        return [
            {"name": "a.txt", "id": "1"},
            {"name": "subfolder", "id": "2", "folder": {}},
            {"name": "ignore.pdf", "id": "3"},
        ]

    def download_file_bytes(self, item_id: str) -> bytes:
        self.downloads.append(item_id)
        return b"hello world"

    def upload_json(self, folder_path: str, filename: str, payload: dict) -> str:
        # Record minimal fields to assert
        self.uploads.append(
            {
                "folder_path": folder_path,
                "filename": filename,
                "payload_keys": sorted(list(payload.keys())),
                "doc_id": payload.get("doc_id"),
                "text": payload.get("text"),
                "metadata": payload.get("metadata"),
            }
        )
        return "uploaded-item-id"


class TestSharePointNormalizerUnit(unittest.TestCase):
    def test_normalize_sharepoint_sources_uploads_customer_and_redacted(self):
        sp = FakeSharePointClient()
        summary = normalize_sharepoint_sources(sp=sp, write_redacted=True)

        self.assertEqual(1, summary["processed_count"])
        self.assertEqual(2, summary["skipped_count"])  # folder + pdf
        self.assertEqual(0, summary["error_count"])

        # One customer upload + one redacted upload
        self.assertEqual(2, len(sp.uploads))

        customer = sp.uploads[0]
        redacted = sp.uploads[1]

        self.assertIn("output/intermediate/normalized_docs/customer/", customer["filename"])
        self.assertTrue(customer["filename"].endswith(".json"))
        self.assertIsNotNone(customer["doc_id"])
        self.assertEqual("hello world", customer["text"])

        self.assertIn("output/intermediate/normalized_docs/redacted/", redacted["filename"])
        self.assertTrue(redacted["filename"].endswith(".json"))
        self.assertEqual("hello world", redacted["text"])  # redaction may or may not change this string
        self.assertTrue(redacted["metadata"].get("redacted", False))


if __name__ == "__main__":
    unittest.main()
