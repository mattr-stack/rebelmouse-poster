from __future__ import annotations

import html
from typing import Iterable, Optional

from .media_resolver import MediaAsset
from .payload_builder import build_payload


def build_rebelmouse_post(
    raw_text: str,
    *,
    content_type: str,
    media_assets: Optional[Iterable[MediaAsset]] = None,
    basename: str | None = None,
) -> dict:
    """Assemble a RebelMouse-style post payload using the parser pipeline."""
    base_payload = build_payload(raw_text, content_type=content_type, media_assets=media_assets)
    metadata = base_payload["metadata"]
    body_html: str = base_payload["body_html"]

    teaser_html = _wrap_paragraph(metadata.get("teaser"))
    brief_html = base_payload["brief_html"] or teaser_html or ""

    post: dict[str, object] = {
        "content_type": content_type,
        "basename": basename,
        "headline": metadata.get("headline") or metadata.get("web_headline") or "",
        "web_headline": metadata.get("web_headline"),
        "subheadline": metadata.get("subheadline"),
        "body": body_html,
        "continue_reading": body_html,
        "brief": brief_html,
        "description": brief_html,
        "byline": metadata.get("byline"),
        "teaser": teaser_html,
        "notes": metadata.get("notes"),
        "meta": {
            "seo_headline": metadata.get("seo_headline") or metadata.get("headline"),
            "seo_description": metadata.get("seo_description") or _strip_tags(brief_html),
            "seo_terms": metadata.get("seo_terms"),
        },
        "media_context": base_payload["media"],
        "blocks": base_payload["blocks"],
        "warnings": base_payload["warnings"],
    }

    sections = _blocks_to_sections(base_payload["blocks"])
    if sections:
        post["sections"] = sections
    listicle = _build_listicle(sections, content_type=content_type)
    if listicle:
        post["listicle"] = listicle
    return post


def _wrap_paragraph(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    return f"<p>{html.escape(text.strip())}</p>"


def _strip_tags(html_text: Optional[str]) -> Optional[str]:
    if not html_text:
        return None
    # very naive fallback; good enough for brief strings
    return html_text.replace("<p>", "").replace("</p>", "").strip()


def _blocks_to_sections(blocks: list[dict]) -> list[dict]:
    sections: list[dict] = []
    for block in blocks:
        block_type = block.get("type")
        if block_type not in {"lesson_step", "rundown_section", "review_section"}:
            continue
        headline = block.get("headline")
        if block_type == "review_section" and isinstance(headline, str) and headline.lower() == "intro":
            continue
        body_parts = block.get("body") or []
        if isinstance(body_parts, list):
            body_html = "".join(f"<p>{html.escape(part)}</p>" for part in body_parts if part)
        else:
            body_html = ""
        section = {
            "type": block_type,
            "headline": headline,
            "body": body_html,
        }
        media_items = block.get("media")
        if media_items:
            section["media"] = media_items
        sections.append(section)
    return sections


def _build_listicle(sections: list[dict], *, content_type: str) -> Optional[dict]:
    if content_type not in {"lesson", "review"}:
        return None
    if not sections:
        return None

    slides = []
    for index, section in enumerate(sections, start=1):
        headline = section.get("headline") or f"Item {index}"
        slide = {
            "index": index,
            "headline": headline,
            "body": section.get("body") or "",
            "media": section.get("media"),
        }
        slides.append(slide)

    if not slides:
        return None

    return {
        "settings": {
            "layout": "multicolumn",
            "show_thumbnails": True,
        },
        "slides": slides,
    }


__all__ = ["build_rebelmouse_post"]
