from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

DEFAULT_SITE_BASE = "https://www.premierguitar.com"
CENTRAL_BASE = "https://api.rebelmouse.com"
TIMEOUT = 8
RETRY_STATUS = (429, 500, 502, 503, 504)


def _make_session() -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=3,
        backoff_factor=0.5,
        status_forcelist=RETRY_STATUS,
        allowed_methods=frozenset({"GET", "POST", "PUT", "PATCH"}),
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def _clean_base(raw_base: Optional[str]) -> str:
    base = (raw_base or "").strip().strip("'\"")
    if not base:
        return DEFAULT_SITE_BASE
    return base.rstrip("/")


def _env_default(name: str, fallback: Optional[str] = None) -> Optional[str]:
    value = os.environ.get(name)
    if value:
        return value.strip()
    return fallback


@dataclass
class RebelMouseClient:
    api_key: str
    api_base: Optional[str] = None
    use_central: bool = False
    site_slug: Optional[str] = field(default_factory=lambda: _env_default("RM_SITE"))
    site_domain: Optional[str] = field(default_factory=lambda: _env_default("RM_SITE_DOMAIN"))
    session: requests.Session = field(default_factory=_make_session)
    timeout: float = TIMEOUT

    def __post_init__(self) -> None:
        if not self.api_key:
            raise ValueError("api_key is required to publish to RebelMouse.")
        base = _clean_base(self.api_base)
        if self.use_central:
            self.base_url = CENTRAL_BASE
        else:
            self.base_url = base or DEFAULT_SITE_BASE

    # ---------------- Public API ---------------- #

    def create_post(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Create a new RebelMouse post and return the JSON response."""
        response = self._request(
            "POST",
            "/api/1.3/posts",
            json=payload,
        )
        return response.json()

    def update_post(self, post_id: str | int, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Update an existing RebelMouse post."""
        endpoint = f"/api/1.3/posts/{post_id}"
        response = self._request("PUT", endpoint, json=payload)
        return response.json()

    def set_status(self, post_id: str | int, status: str) -> Dict[str, Any]:
        """Update the post's status (e.g., 'draft', 'publish')."""
        endpoint = f"/api/1.3/posts/{post_id}"
        response = self._request("PUT", endpoint, json={"status": status})
        return response.json()

    # ---------------- Internals ---------------- #

    def _build_headers(self) -> Dict[str, str]:
        headers = {
            "Accept": "application/json",
            "User-Agent": "PG/1.0 (+scripts) requests",
        }
        if not self.use_central:
            headers["X-RMAuth"] = self.api_key
        else:
            remote_user = _env_default("RM_REMOTE_USER")
            if remote_user:
                headers["X-RMRemoteUser"] = remote_user
        return headers

    def _request(
        self,
        method: str,
        endpoint: str,
        *,
        params: Optional[Dict[str, Any]] = None,
        json: Optional[Dict[str, Any]] = None,
    ) -> requests.Response:
        endpoint = endpoint if endpoint.startswith("/") else f"/{endpoint}"
        url = f"{self.base_url}{endpoint}"
        params = dict(params or {})
        headers = self._build_headers()

        if self.use_central:
            params.setdefault("api_key", self.api_key)
            if self.site_slug:
                params.setdefault("site", self.site_slug)
            if self.site_domain:
                params.setdefault("site_domain", self.site_domain)

        response = self.session.request(
            method,
            url,
            params=params,
            json=json,
            headers=headers,
            timeout=self.timeout,
        )

        if response.status_code >= 400:
            snippet = response.text[:500].strip()
            raise requests.HTTPError(
                f"{method} {url} -> {response.status_code} | body: {snippet}",
                response=response,
            )
        return response


__all__ = ["RebelMouseClient"]
