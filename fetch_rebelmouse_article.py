#!/usr/bin/env python3
"""Fetch a RebelMouse article as JSON for inspection.

Usage:
    python fetch_rebelmouse_article.py [--central] <post-id-or-url>

Environment variables:
    RM_API_KEY      (required)
    RM_API_BASE     (optional, defaults to https://www.premierguitar.com)
    RM_SITE         (optional, central host only; e.g., 'premierguitar')
    RM_SITE_DOMAIN  (optional, central host only; e.g., 'premierguitar.com')
    RM_REMOTE_USER  (optional, central host only; forwarded as X-RMRemoteUser)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from urllib.parse import urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

TIMEOUT = 8
RETRY_STATUS = (429, 500, 502, 503, 504)

# ---------------- Session with retries ---------------- #

def _make_session() -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=3,
        status=3,
        backoff_factor=0.5,
        status_forcelist=RETRY_STATUS,
        allowed_methods=frozenset({"GET", "PUT"}),
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session

SESSION = _make_session()

# ---------------- Small helpers ---------------- #

def _resolve_basename(url_or_slug: str) -> str:
    """Return the basename portion of a RebelMouse URL or passthrough slug."""
    if re.match(r"^https?://", url_or_slug, re.I):
        path = urlparse(url_or_slug).path
        return re.sub(r"^/+", "", re.sub(r"/{2,}", "/", path))
    return url_or_slug.lstrip("/")

def _last_segment(slug: str) -> str:
    slug = slug.strip().strip("/")
    if "/" in slug:
        return slug.rsplit("/", 1)[-1]
    return slug

def _clean_base(raw_base: str | None) -> str:
    base = (raw_base or "https://www.premierguitar.com").strip().strip("'\"")
    if not base:
        base = "https://www.premierguitar.com"
    return base.rstrip("/")

def _central_base() -> str:
    return "https://api.rebelmouse.com"

def _detail_fields() -> str:
    return ",".join(["id", "headline", "body", "sections", "tags", "media", "meta", "author", "post_url", "basename"])

def _build_headers(api_key: str, use_central: bool) -> dict[str, str]:
    if not api_key:
        raise RuntimeError("Missing RM_API_KEY environment variable.")
    headers: dict[str, str] = {
        "Accept": "application/json",
        "User-Agent": "PG/1.0 (+scripts) requests",
    }
    if use_central:
        # Central usually ignores X-RMAuth; pass api_key in query instead.
        remote_user = os.environ.get("RM_REMOTE_USER", "").strip()
        if remote_user:
            headers["X-RMRemoteUser"] = remote_user
    else:
        headers["X-RMAuth"] = api_key
    return headers

# ---------------- Core request with smart fallback ---------------- #

def _request(
    method: str,
    base: str,
    api_key: str,
    endpoint: str,
    *,
    params: dict | None = None,
    headers: dict | None = None,
    use_central: bool = False,
) -> requests.Response:
    endpoint = endpoint if endpoint.startswith("/") else f"/{endpoint}"
    url = f"{base}{endpoint}"
    params = dict(params or {})

    if use_central:
        # Central host: include api_key and site/site_domain if provided
        params.setdefault("api_key", api_key)
        site_slug = os.environ.get("RM_SITE", "").strip()
        site_domain = os.environ.get("RM_SITE_DOMAIN", "").strip()
        if site_slug:
            params.setdefault("site", site_slug)
        if site_domain:
            params.setdefault("site_domain", site_domain)

    try:
        resp = SESSION.request(method, url, params=params, headers=headers, timeout=TIMEOUT)
    except requests.RequestException as exc:
        raise RuntimeError(f"{method} {url} failed: {exc}") from exc

    # If central host blocks/doesn't allow an endpoint, it may 403/405.
    if resp.status_code in (403, 405):
        if use_central:
            # Try site-root with header auth
            alt_base = _clean_base(os.environ.get("RM_API_BASE"))
            alt_headers = _build_headers(api_key, use_central=False)
            alt_url = f"{alt_base}{endpoint}"
            alt_params = dict(params)
            # Strip central-only params
            alt_params.pop("api_key", None)
            alt_params.pop("site", None)
            alt_params.pop("site_domain", None)
            alt_resp = SESSION.request(method, alt_url, params=alt_params, headers=alt_headers, timeout=TIMEOUT)
            if alt_resp.status_code < 400:
                return alt_resp
            snippet = resp.text[:300].strip()
            alt_snip = alt_resp.text[:300].strip()
            raise requests.HTTPError(
                f"{method} {url} -> {resp.status_code}; fallback {alt_url} -> {alt_resp.status_code} "
                f"(params={alt_params}) | body1: {snippet} | body2: {alt_snip}",
                response=alt_resp,
            )
        else:
            # Try central with query auth (+ optional site keys)
            alt_base = _central_base()
            alt_params = dict(params)
            alt_params.setdefault("api_key", api_key)
            site_slug = os.environ.get("RM_SITE", "").strip()
            site_domain = os.environ.get("RM_SITE_DOMAIN", "").strip()
            if site_slug:
                alt_params.setdefault("site", site_slug)
            if site_domain:
                alt_params.setdefault("site_domain", site_domain)
            alt_url = f"{alt_base}{endpoint}"
            alt_headers = {"Accept": "application/json", "User-Agent": "PG/1.0 (+scripts) requests"}
            alt_resp = SESSION.request(method, alt_url, params=alt_params, headers=alt_headers, timeout=TIMEOUT)
            if alt_resp.status_code < 400:
                return alt_resp
            snippet = resp.text[:300].strip()
            alt_snip = alt_resp.text[:300].strip()
            raise requests.HTTPError(
                f"{method} {url} -> {resp.status_code}; fallback {alt_url} -> {alt_resp.status_code} "
                f"(params={alt_params}) | body1: {snippet} | body2: {alt_snip}",
                response=alt_resp,
            )

    if resp.status_code >= 400:
        snippet = resp.text[:500].strip()
        raise requests.HTTPError(
            f"{method} {url} -> {resp.status_code} (params={params}) | body: {snippet}",
            response=resp,
        )
    return resp

# ---------------- Public function ---------------- #

def _basename_lookup(base: str, api_key: str, headers: dict, use_central: bool, slug: str) -> list[dict]:
    """Call /posts/basename once and return the JSON list (or [])."""
    resp = _request(
        "GET",
        base,
        api_key,
        "/api/1.3/posts/basename",
        params={"basename": slug, "include_fields": "id,post_url,headline,basename"},
        headers=headers,
        use_central=use_central,
    )
    try:
        return resp.json() or []
    except Exception:
        return []

def _search_lookup(base: str, api_key: str, headers: dict, use_central: bool, phrase: str) -> list[dict]:
    """Call /posts/search and return the JSON list (or [])."""
    resp = _request(
        "GET",
        base,
        api_key,
        "/api/1.3/posts/search",
        params={"phrase": phrase, "limit": 50, "include_fields": "id,post_url,headline,basename"},
        headers=headers,
        use_central=use_central,
    )
    try:
        return resp.json() or []
    except Exception:
        return []

def _best_match(matches: list[dict], target_url: str | None, fallback_slug: str) -> dict | None:
    """Pick the best match: exact post_url match; otherwise first item whose basename ends with fallback_slug; else first result."""
    if not matches:
        return None
    if target_url:
        tu = target_url.rstrip("/")
        for m in matches:
            if str(m.get("post_url", "")).rstrip("/") == tu:
                return m
    # Next best: basename ends with the last segment
    seg = _last_segment(fallback_slug)
    for m in matches:
        b = str(m.get("basename", "")).strip("/")
        if b.endswith(seg):
            return m
    return matches[0]

def fetch_article(api_base: str, api_key: str, identifier: str, *, use_central: bool = False) -> dict:
    """Fetch article JSON by RebelMouse post ID or full URL/slug with robust fallback."""
    if not api_key:
        raise RuntimeError("Missing RM_API_KEY environment variable.")

    base = _clean_base(api_base)
    headers = _build_headers(api_key, use_central)
    chosen_base = _central_base() if use_central else base

    # Log chosen host to stderr for clarity
    print(f"# host={chosen_base} central={use_central}", file=sys.stderr)

    # Numeric ID → direct
    if identifier.isdigit():
        resp = _request(
            "GET",
            chosen_base,
            api_key,
            f"/api/1.3/posts/{identifier}",
            params={"include_fields": _detail_fields()},
            headers=headers,
            use_central=use_central,
        )
        return resp.json()

    # Resolve URL/slug -> basename
    full_url = identifier if identifier.lower().startswith("http") else None
    slug_full = _resolve_basename(identifier)         # e.g., 'news/revv-launches-a-mk2-update'
    slug_tail = _last_segment(slug_full)              # e.g., 'revv-launches-a-mk2-update'

    # 1) Try full path basename
    m = _basename_lookup(chosen_base, api_key, headers, use_central, slug_full)
    best = _best_match(m, full_url, slug_full)

    # 2) If none, try last segment as basename
    if not best:
        m2 = _basename_lookup(chosen_base, api_key, headers, use_central, slug_tail)
        best = _best_match(m2, full_url, slug_tail)

    # 3) If still none, search by full path
    if not best:
        s1 = _search_lookup(chosen_base, api_key, headers, use_central, slug_full)
        best = _best_match(s1, full_url, slug_full)

    # 4) If still none, search by last segment
    if not best:
        s2 = _search_lookup(chosen_base, api_key, headers, use_central, slug_tail)
        best = _best_match(s2, full_url, slug_tail)

    if not best:
        raise RuntimeError(f"No posts found for basename '{slug_full}' (also tried '{slug_tail}' and search).")

    post_id = best["id"]

    # Fetch full details
    detail_resp = _request(
        "GET",
        chosen_base,
        api_key,
        f"/api/1.3/posts/{post_id}",
        params={"include_fields": _detail_fields()},
        headers=headers,
        use_central=use_central,
    )
    return detail_resp.json()

# ---------------- CLI ---------------- #

def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch a RebelMouse article as JSON for inspection.")
    parser.add_argument("identifier", help="RebelMouse post ID or full post URL (or slug).")
    parser.add_argument(
        "--central",
        action="store_true",
        help="Use the central api.rebelmouse.com host instead of the site root.",
    )
    args = parser.parse_args()

    api_base = os.environ.get("RM_API_BASE")
    api_key = os.environ.get("RM_API_KEY", "").strip()
    target = args.identifier
    use_central = args.central

    article = fetch_article(api_base or "https://www.premierguitar.com", api_key, target, use_central=use_central)
    json.dump(article, sys.stdout, indent=2, sort_keys=True)

if __name__ == "__main__":
    main()
