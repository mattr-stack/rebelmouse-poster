#!/usr/bin/env python3
"""Publish a parsed Google Doc to RebelMouse."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Iterable, Optional

import requests
from rm_content.drive_assets import media_assets_from_drive_list
from rm_content.media_resolver import MediaAsset
from rm_content.rebelmouse_client import RebelMouseClient
from rm_content.rebelmouse_payload import build_rebelmouse_post


def _load_text(source: str) -> str:
    if source == "-":
        return sys.stdin.read()
    path = Path(source)
    return path.read_text()


def _load_assets(path: Optional[str]) -> Optional[Iterable[MediaAsset]]:
    if not path:
        return None
    data = json.loads(Path(path).read_text())
    if not isinstance(data, list):
        raise SystemExit("--assets-json must point to a JSON list of Drive file dictionaries.")
    return media_assets_from_drive_list(data)


def _bool_env(name: str) -> bool:
    value = os.environ.get(name, "").strip().lower()
    return value in {"1", "true", "yes"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="Path to the raw doc text file (or '-' for stdin).")
    parser.add_argument("--content-type", required=True, help="Content type hint (lesson, review, rig_rundown, etc.).")
    parser.add_argument("--basename", help="Optional RebelMouse basename/slug.")
    parser.add_argument("--assets-json", help="JSON file with Google Drive file dictionaries for media resolution.")
    parser.add_argument("--status", default="draft", help="Post status to send when executing (default: draft).")
    parser.add_argument("--post-id", help="Existing post ID to update instead of creating a new one.")
    parser.add_argument("--api-base", help="Override API base (defaults to RM_API_BASE or site root).")
    parser.add_argument("--api-key", help="Override API key (defaults to RM_API_KEY env var).")
    parser.add_argument("--use-central", action="store_true", help="Use central api.rebelmouse.com host.")
    parser.add_argument("--site", help="Central host site slug (defaults to RM_SITE).")
    parser.add_argument("--site-domain", help="Central host site domain (defaults to RM_SITE_DOMAIN).")
    parser.add_argument("--execute", action="store_true", help="Perform the API call (default is dry-run).")
    parser.add_argument("--pretty", action="store_true", help="Pretty-print output JSON.")
    args = parser.parse_args()

    raw_text = _load_text(args.input)
    assets = _load_assets(args.assets_json)
    payload = build_rebelmouse_post(
        raw_text,
        content_type=args.content_type,
        media_assets=assets,
        basename=args.basename,
    )

    warnings = payload.get("warnings") or []
    for warning in warnings:
        print(f"! warning: {warning}", file=sys.stderr)

    output_payload = dict(payload)
    for key in ("warnings", "media_context", "blocks"):
        output_payload.pop(key, None)
    output_payload.setdefault("status", args.status)

    if not args.execute:
        json.dump(
            output_payload,
            sys.stdout,
            indent=2 if args.pretty else None,
            ensure_ascii=False,
        )
        if args.pretty:
            sys.stdout.write("\n")
        return

    api_key = args.api_key or os.environ.get("RM_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("Missing API key. Provide --api-key or set RM_API_KEY.")

    api_base = args.api_base or os.environ.get("RM_API_BASE")
    use_central = args.use_central or _bool_env("RM_USE_CENTRAL")
    site = args.site or os.environ.get("RM_SITE")
    site_domain = args.site_domain or os.environ.get("RM_SITE_DOMAIN")

    client = RebelMouseClient(
        api_key=api_key,
        api_base=api_base,
        use_central=use_central,
        site_slug=site,
        site_domain=site_domain,
    )

    try:
        if args.post_id:
            response = client.update_post(args.post_id, output_payload)
        else:
            response = client.create_post(output_payload)
    except requests.HTTPError as exc:  # type: ignore[name-defined]
        raise SystemExit(str(exc)) from exc

    json.dump(response, sys.stdout, indent=2 if args.pretty else None, ensure_ascii=False)
    if args.pretty:
        sys.stdout.write("\n")


if __name__ == "__main__":
    main()
