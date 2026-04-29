from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote, urlparse

import msal
import requests


GRAPH_BASE_URL = "https://graph.microsoft.com/v1.0"
GRAPH_SCOPE = ["https://graph.microsoft.com/.default"]


@dataclass(frozen=True)
class SharePointLocation:
    site_url: str
    library: str
    source_folder: str
    output_folder: str


class GraphAuthError(RuntimeError):
    pass


class GraphRequestError(RuntimeError):
    pass


class M365SharePointClient:
    """Microsoft 365 / SharePoint client via Microsoft Graph (app-only)."""

    def __init__(
        self,
        *,
        tenant_id: str,
        client_id: str,
        cert_thumbprint: str,
        private_key_pem: str,
        location: SharePointLocation,
        session: Optional[requests.Session] = None,
        timeout_s: int = 60,
        msal_app: Optional[msal.ConfidentialClientApplication] = None,
    ):
        self.tenant_id = tenant_id
        self.client_id = client_id
        self.cert_thumbprint = cert_thumbprint
        self.private_key_pem = private_key_pem
        self.location = location
        self.timeout_s = timeout_s

        self.session = session or requests.Session()

        if msal_app is not None:
            # Allows unit tests to inject a fake MSAL app and avoid live OIDC discovery.
            self._app = msal_app
        else:
            authority = f"https://login.microsoftonline.com/{tenant_id}"
            self._app = msal.ConfidentialClientApplication(
                client_id=client_id,
                authority=authority,
                client_credential={
                    "thumbprint": cert_thumbprint,
                    "private_key": private_key_pem,
                },
            )

        self._cached_site_id: Optional[str] = None
        self._cached_drive_id: Optional[str] = None

    @staticmethod
    def _normalize_folder_path(path: str) -> str:
        if not path:
            return "/"
        p = path.strip()
        if not p.startswith("/"):
            p = "/" + p
        # Remove trailing slash except root
        if len(p) > 1 and p.endswith("/"):
            p = p[:-1]
        return p

    @classmethod
    def from_env(cls) -> "M365SharePointClient":
        """Create client from environment variables (no secrets committed).

        Supported key sources:
        - PEM: set M365_CERT_PRIVATE_KEY_PEM or M365_CERT_PRIVATE_KEY_PATH
        - PFX: set M365_CERT_PFX_PATH and M365_CERT_PFX_PASSWORD (Windows-friendly)
        """
        tenant_id = os.getenv("M365_TENANT_ID") or ""
        client_id = os.getenv("M365_CLIENT_ID") or ""
        cert_thumbprint = os.getenv("M365_CERT_THUMBPRINT") or ""

        private_key_pem = os.getenv("M365_CERT_PRIVATE_KEY_PEM")
        private_key_path = os.getenv("M365_CERT_PRIVATE_KEY_PATH")

        pfx_path = os.getenv("M365_CERT_PFX_PATH")
        pfx_password = os.getenv("M365_CERT_PFX_PASSWORD")

        if not private_key_pem and private_key_path:
            with open(private_key_path, "r", encoding="utf-8") as f:
                private_key_pem = f.read()

        site_url = os.getenv("SP_SITE_URL") or ""
        library = os.getenv("SP_LIBRARY") or "Shared Documents"
        source_folder = cls._normalize_folder_path(os.getenv("SP_SOURCE_FOLDER") or "/source_documents")
        output_folder = cls._normalize_folder_path(os.getenv("SP_OUTPUT_FOLDER") or "/output/intermediate/normalized_docs")

        missing = []
        for name, value in [
            ("M365_TENANT_ID", tenant_id),
            ("M365_CLIENT_ID", client_id),
            ("M365_CERT_THUMBPRINT", cert_thumbprint),
            ("SP_SITE_URL", site_url),
        ]:
            if not value:
                missing.append(name)

        has_pem = bool(private_key_pem)
        has_pfx = bool(pfx_path and pfx_password)

        if not (has_pem or has_pfx):
            missing.append(
                "M365_CERT_PRIVATE_KEY_PEM or M365_CERT_PRIVATE_KEY_PATH or (M365_CERT_PFX_PATH + M365_CERT_PFX_PASSWORD)"
            )

        if missing:
            raise ValueError(f"Missing required env vars: {', '.join(missing)}")

        if has_pfx:
            with open(pfx_path, "rb") as f:
                pfx_bytes = f.read()

            return cls(
                tenant_id=tenant_id,
                client_id=client_id,
                cert_thumbprint=cert_thumbprint,
                private_key_pem="",
                location=SharePointLocation(
                    site_url=site_url,
                    library=library,
                    source_folder=source_folder,
                    output_folder=output_folder,
                ),
                msal_app=msal.ConfidentialClientApplication(
                    client_id=client_id,
                    authority=f"https://login.microsoftonline.com/{tenant_id}",
                    client_credential={
                        "thumbprint": cert_thumbprint,
                        "private_key_pfx": pfx_bytes,
                        "passphrase": pfx_password,
                    },
                ),
            )

        return cls(
            tenant_id=tenant_id,
            client_id=client_id,
            cert_thumbprint=cert_thumbprint,
            private_key_pem=private_key_pem or "",
            location=SharePointLocation(
                site_url=site_url,
                library=library,
                source_folder=source_folder,
                output_folder=output_folder,
            ),
        )

    def _get_access_token(self) -> str:
        result = self._app.acquire_token_silent(GRAPH_SCOPE, account=None)
        if not result:
            result = self._app.acquire_token_for_client(scopes=GRAPH_SCOPE)

        if "access_token" not in result:
            raise GraphAuthError(f"Failed to acquire token: {result.get('error')}: {result.get('error_description')}")
        return result["access_token"]

    def _request(self, method: str, url: str, *, json_body: Any = None) -> requests.Response:
        token = self._get_access_token()
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        }
        if json_body is not None:
            headers["Content-Type"] = "application/json"

        resp = self.session.request(
            method=method,
            url=url,
            headers=headers,
            json=json_body,
            timeout=self.timeout_s,
        )
        if resp.status_code >= 400:
            # Try to extract Graph error payload
            try:
                err = resp.json()
            except Exception:
                err = {"raw": resp.text}
            raise GraphRequestError(f"Graph {method} {url} failed: {resp.status_code} {err}")
        return resp

    def resolve_site_id(self) -> str:
        if self._cached_site_id:
            return self._cached_site_id

        parsed = urlparse(self.location.site_url)
        hostname = parsed.hostname
        if not hostname:
            raise ValueError(f"Invalid SP_SITE_URL: {self.location.site_url}")

        # path like /sites/allcompany
        site_path = parsed.path.rstrip("/")
        if not site_path:
            raise ValueError(f"SP_SITE_URL must include a site path, e.g. https://tenant.sharepoint.com/sites/name")

        url = f"{GRAPH_BASE_URL}/sites/{hostname}:{site_path}"
        data = self._request("GET", url).json()
        site_id = data.get("id")
        if not site_id:
            raise GraphRequestError(f"Could not resolve site id from response: {data}")
        self._cached_site_id = site_id
        return site_id

    def resolve_drive_id(self) -> str:
        if self._cached_drive_id:
            return self._cached_drive_id

        site_id = self.resolve_site_id()
        url = f"{GRAPH_BASE_URL}/sites/{site_id}/drives"
        data = self._request("GET", url).json()

        drives = data.get("value", [])
        target = None
        for d in drives:
            if d.get("name") == self.location.library:
                target = d
                break
        if not target and drives:
            # fallback: use first drive and warn
            logging.warning(
                "Could not find drive named '%s'. Falling back to first drive '%s'.",
                self.location.library,
                drives[0].get("name"),
            )
            target = drives[0]

        if not target:
            raise GraphRequestError(f"No drives found for site. Response: {data}")

        drive_id = target.get("id")
        if not drive_id:
            raise GraphRequestError(f"Could not resolve drive id from response: {target}")

        self._cached_drive_id = drive_id
        return drive_id

    def _drive_root_path_endpoint(self, path: str) -> str:
        drive_id = self.resolve_drive_id()
        # Graph expects URL encoded path segments after :/ ... : (spaces etc.)
        # path must start with /
        normalized = self._normalize_folder_path(path)
        encoded = quote(normalized)
        return f"{GRAPH_BASE_URL}/drives/{drive_id}/root:/{encoded.lstrip('/')}:"

    def list_children(self, folder_path: str) -> List[Dict[str, Any]]:
        """List children items in a folder."""
        endpoint = self._drive_root_path_endpoint(folder_path) + "/children"
        data = self._request("GET", endpoint).json()
        return data.get("value", [])

    def download_file_bytes(self, item_id: str) -> bytes:
        drive_id = self.resolve_drive_id()
        url = f"{GRAPH_BASE_URL}/drives/{drive_id}/items/{item_id}/content"
        token = self._get_access_token()
        resp = self.session.get(
            url,
            headers={"Authorization": f"Bearer {token}"},
            timeout=self.timeout_s,
        )
        if resp.status_code >= 400:
            raise GraphRequestError(f"Download failed {resp.status_code}: {resp.text}")
        return resp.content

    def upload_json(self, folder_path: str, filename: str, payload: Dict[str, Any]) -> str:
        """Upload a JSON file to a folder (creates/overwrites). Returns item id."""
        drive_id = self.resolve_drive_id()
        folder_path = self._normalize_folder_path(folder_path)
        if folder_path == "/":
            dest = f"{filename}"
        else:
            dest = f"{folder_path.lstrip('/')}/{filename}"

        encoded_dest = quote(dest)
        url = f"{GRAPH_BASE_URL}/drives/{drive_id}/root:/{encoded_dest}:/content"

        token = self._get_access_token()
        resp = self.session.put(
            url,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json; charset=utf-8",
            },
            data=json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"),
            timeout=self.timeout_s,
        )
        if resp.status_code >= 400:
            raise GraphRequestError(f"Upload failed {resp.status_code}: {resp.text}")

        data = resp.json()
        return data.get("id", "")

    def healthcheck(self) -> Dict[str, Any]:
        """Validate token acquisition + site/drive resolution + folder listing."""
        token = self._get_access_token()
        site_id = self.resolve_site_id()
        drive_id = self.resolve_drive_id()

        # best-effort listing
        items = self.list_children(self.location.source_folder)

        return {
            "token_acquired": bool(token),
            "site_id": site_id,
            "drive_id": drive_id,
            "library": self.location.library,
            "source_folder": self.location.source_folder,
            "items_count": len(items),
        }
