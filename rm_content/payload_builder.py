from __future__ import annotations

import html
from dataclasses import asdict
from typing import Iterable, Mapping, Optional, Sequence

from .doc_parser import Metadata, Token, extract_media_tokens, parse_document, tokens_to_blocks
from .media_resolver import MediaAsset, MediaResolution, build_media_context, resolve_media_tokens

HtmlStr = str


def build_payload(
    raw_text: str,
    *,
    content_type: str,
    media_assets: Optional[Iterable[MediaAsset]] = None,
) -> dict:
    """Parse raw doc text and return a RebelMouse-ready payload skeleton."""
    parsed = parse_document(raw_text, content_type=content_type)
    tokens = parsed.tokens
    blocks = tokens_to_blocks(tokens, content_type=content_type)

    media_resolution: Optional[MediaResolution] = None
    media_context: Mapping[str, list[dict]] = {}
    media_warnings: list[str] = []
    if media_assets is not None:
        media_resolution = resolve_media_tokens(extract_media_tokens(tokens), media_assets)
        media_context = build_media_context(media_resolution)
        media_warnings = media_resolution.warnings

    body_html = render_tokens_to_html(tokens, media_context=media_context)
    brief_html = _derive_brief_html(tokens)

    return {
        "content_type": content_type,
        "metadata": asdict(parsed.metadata),
        "body_html": body_html,
        "brief_html": brief_html,
        "blocks": blocks,
        "media": media_context,
        "warnings": [*parsed.warnings, *media_warnings],
    }


def render_tokens_to_html(
    tokens: Sequence[Token],
    *,
    media_context: Mapping[str, Sequence[dict]] | None = None,
) -> HtmlStr:
    """Convert tokens into a simple chunk of HTML."""
    parts: list[str] = []
    pending_list: list[str] = []

    def flush_list() -> None:
        if not pending_list:
            return
        parts.append("<ul>")
        for item in pending_list:
            parts.append(f"<li>{html.escape(item)}</li>")
        parts.append("</ul>")
        pending_list.clear()

    for token in tokens:
        if token.kind == "list_item":
            pending_list.append(token.text)
            continue

        flush_list()
        if token.kind == "paragraph":
            parts.append(f"<p>{html.escape(token.text)}</p>")
        elif token.kind == "heading":
            parts.append(f"<h2>{html.escape(token.text)}</h2>")
        elif token.kind == "image":
            parts.append(_render_single_image(token.text, media_context))
        elif token.kind == "combine_images":
            parts.append(_render_combo_image(token, media_context))
        elif token.kind == "placeholder":
            parts.append(f'<div data-placeholder="{html.escape(token.text)}"></div>')
        else:
            parts.append(f"<p>{html.escape(token.text)}</p>")

    flush_list()
    return "".join(parts)


def _render_single_image(
    name: str,
    media_context: Mapping[str, Sequence[dict]] | None,
) -> HtmlStr:
    assets = (media_context or {}).get(name, [])
    if assets:
        asset = assets[0]
        file_id = html.escape(asset.get("file_id", ""))
        url = html.escape(asset.get("url") or "")
        caption = asset.get("caption")
        credit = asset.get("credit")
        alt = html.escape(caption or name)
        pieces = [f'<figure data-file-id="{file_id}">']
        img_attrs = [f'alt="{alt}"']
        if url:
            img_attrs.append(f'src="{url}"')
        pieces.append(f"<img {' '.join(img_attrs)}>")
        if caption or credit:
            caption_text = html.escape(caption or "")
            credit_text = html.escape(credit or "")
            fig_parts: list[str] = []
            if caption_text:
                fig_parts.append(caption_text)
            if credit_text:
                fig_parts.append(f"<span class=\"credit\">{credit_text}</span>")
            pieces.append(f"<figcaption>{' '.join(fig_parts)}</figcaption>")
        pieces.append("</figure>")
        return "".join(pieces)
    placeholder = html.escape(name)
    return f'<figure data-missing-image="{placeholder}"><figcaption>{placeholder}</figcaption></figure>'


def _render_combo_image(
    token: Token,
    media_context: Mapping[str, Sequence[dict]] | None,
) -> HtmlStr:
    filenames = token.data.get("filenames", []) if token.data else []
    items = []
    for name in filenames:
        items.append(_render_single_image(name, media_context))
    combo = "".join(items) if items else html.escape(token.text)
    return f'<div class="image-combo">{combo}</div>'


def _derive_brief_html(tokens: Sequence[Token]) -> Optional[str]:
    for token in tokens:
        if token.kind == "paragraph":
            return f"<p>{html.escape(token.text)}</p>"
    return None


__all__ = ["build_payload", "render_tokens_to_html"]
