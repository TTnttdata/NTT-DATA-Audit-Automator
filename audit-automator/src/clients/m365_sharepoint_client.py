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


def _sanitize_graph_error_payload(payload: Any) -> Any:
    """Reduce risk of leaking sensitive details from Graph error payloads into logs/exceptions.

    Keeps only common safe fields when present.
    """
    try:
        if isinstance(payload, dict) and "error" in payload and isinstance(payload["error"], dict):
            err = payload["error"]
            return {
                "code": err.get("code"),
                "message": err.get("message"),
                "innerError": err.get("innerError", {}).get("date") if isinstance(err.get("innerError"), dict) else None,
            }
    except Exception:
        pass
    # fallback: return a short string representation
    s = str(payload)
    return s[:500]


def _should_retry(status_code: int) -> bool:
    return status_code in (429, 502, 503, 504)


def _get_retry_after_s(resp: requests.Response) -> Optional[int]:
    ra = resp.headers.get("Retry-After")
    if not ra:
        return None
    try:
        return int(ra)
    except Exception:
        return None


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

    def _request(
        self,
        method: str,
        url: str,
        *,
        json_body: Any = None,
        data: Any = None,
        headers: Optional[Dict[str, str]] = None,
        accept: str = "application/json",
        max_retries: int = 5,
    ) -> requests.Response:
        """Perform a Graph request with basic retry/backoff for throttling and transient errors."""
        base_headers: Dict[str, str] = {
            "Authorization": f"Bearer {self._get_access_token()}",
            "Accept": accept,
        }
        if json_body is not None:
            base_headers["Content-Type"] = "application/json"
        if headers:
            base_headers.update(headers)

        last_error: Optional[Exception] = None

        for attempt in range(max_retries + 1):
            resp = self.session.request(
                method=method,
                url=url,
                headers=base_headers,
                json=json_body,
                data=data,
                timeout=self.timeout_s,
            )

            if resp.status_code < 400:
                return resp

            if attempt < max_retries and _should_retry(resp.status_code):
                retry_after = _get_retry_after_s(resp)
                # simple exponential backoff, capped; honor Retry-After when present
                backoff_s = retry_after if retry_after is not None else min(2**attempt, 16)
                logging.warning(
                    "Graph request transient failure (%s). Retrying in %ss (attempt %s/%s): %s %s",
                    resp.status_code,
                    backoff_s,
                    attempt + 1,
                    max_retries,
                    method,
                    url,
                )
                import time

                time.sleep(backoff_s)
                continue

            # Non-retryable or retries exhausted: sanitize error payload
            try:
                err_payload = resp.json()
            except Exception:
                err_payload = {"raw": resp.text[:500]}

            sanitized = _sanitize_graph_error_payload(err_payload)
            raise GraphRequestError(f"Graph {method} {url} failed: {resp.status_code} {sanitized}")

        # Should not happen, but keep mypy happy
        raise GraphRequestError(f"Graph {method} {url} failed after retries.")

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
        resp = self._request("GET", url, accept="application/octet-stream")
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

        resp = self._request(
            "PUT",
            url,
            data=json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"),
            headers={"Content-Type": "application/json; charset=utf-8"},
        )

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
