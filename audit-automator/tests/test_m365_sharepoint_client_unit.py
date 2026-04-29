import os
import sys
import unittest

# Ensure "audit-automator/src" is importable as top-level package "src" when tests are run from repo root.
_THIS_DIR = os.path.dirname(__file__)
# Add "audit-automator" to sys.path so that "src" can be imported as a top-level package.
_AUDIT_AUTOMATOR_ROOT = os.path.abspath(os.path.join(_THIS_DIR, ".."))
if _AUDIT_AUTOMATOR_ROOT not in sys.path:
    sys.path.insert(0, _AUDIT_AUTOMATOR_ROOT)

from src.clients.m365_sharepoint_client import M365SharePointClient, SharePointLocation


class FakeResp:
    def __init__(self, status_code=200, json_data=None, text=""):
        self.status_code = status_code
        self._json_data = json_data or {}
        self.text = text
        self.content = text.encode("utf-8")

    def json(self):
        return self._json_data


class FakeSession:
    def __init__(self):
        self.calls = []
        self.next_json = {}

    def request(self, method, url, headers=None, json=None, data=None, timeout=None):
        self.calls.append(("request", method, url, json, data))
        # For upload_json we expect to parse an id from the JSON response.
        if method.upper() == "PUT":
            return FakeResp(200, json_data={"id": "uploaded-item-id"})
        return FakeResp(200, self.next_json)

    def get(self, url, headers=None, timeout=None):
        self.calls.append(("get", url))
        return FakeResp(200, text="file-bytes")

    def put(self, url, headers=None, data=None, timeout=None):
        self.calls.append(("put", url))
        return FakeResp(200, json_data={"id": "uploaded-item-id"})


class FakeMsalApp:
    def acquire_token_silent(self, scopes, account=None):
        return None
    def acquire_token_for_client(self, scopes):
        return {"access_token": "token"}


class TestM365SharePointClientUnit(unittest.TestCase):
    def test_resolve_site_id_and_drive_id(self):
        loc = SharePointLocation(
            site_url="https://tenant.sharepoint.com/sites/allcompany",
            library="Shared Documents",
            source_folder="/source_documents",
            output_folder="/output/intermediate/normalized_docs",
        )
        session = FakeSession()
        client = M365SharePointClient(
            tenant_id="t",
            client_id="c",
            cert_thumbprint="thumb",
            private_key_pem="-----BEGIN PRIVATE KEY-----\\n...",
            location=loc,
            session=session,
            msal_app=FakeMsalApp(),
        )

        # site resolve
        session.next_json = {"id": "site-id"}
        site_id = client.resolve_site_id()
        self.assertEqual("site-id", site_id)

        # drives resolve
        session.next_json = {"value": [{"name": "Shared Documents", "id": "drive-id"}]}
        drive_id = client.resolve_drive_id()
        self.assertEqual("drive-id", drive_id)

    def test_list_children_builds_children_endpoint(self):
        loc = SharePointLocation(
            site_url="https://tenant.sharepoint.com/sites/allcompany",
            library="Shared Documents",
            source_folder="/source_documents",
            output_folder="/output/intermediate/normalized_docs",
        )
        session = FakeSession()
        client = M365SharePointClient(
            tenant_id="t",
            client_id="c",
            cert_thumbprint="thumb",
            private_key_pem="-----BEGIN PRIVATE KEY-----\\n...",
            location=loc,
            session=session,
            msal_app=FakeMsalApp(),
        )
        client._cached_site_id = "site-id"
        client._cached_drive_id = "drive-id"
        session.next_json = {"value": [{"name": "a.txt", "id": "1"}]}

        items = client.list_children("/source_documents")
        self.assertEqual(1, len(items))

        last_call = session.calls[-1]
        self.assertEqual("request", last_call[0])
        self.assertIn("/children", last_call[2])

    def test_upload_json_uses_put(self):
        loc = SharePointLocation(
            site_url="https://tenant.sharepoint.com/sites/allcompany",
            library="Shared Documents",
            source_folder="/source_documents",
            output_folder="/output/intermediate/normalized_docs",
        )
        session = FakeSession()
        client = M365SharePointClient(
            tenant_id="t",
            client_id="c",
            cert_thumbprint="thumb",
            private_key_pem="-----BEGIN PRIVATE KEY-----\\n...",
            location=loc,
            session=session,
            msal_app=FakeMsalApp(),
        )
        client._cached_drive_id = "drive-id"

        item_id = client.upload_json("/", "output/file.json", {"hello": "world"})
        self.assertEqual("uploaded-item-id", item_id)


if __name__ == "__main__":
    unittest.main()
