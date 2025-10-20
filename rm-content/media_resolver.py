from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional

from .doc_parser import Token


@dataclass(slots=True)
class MediaAsset:
    name: str
    file_id: str
    mime_type: Optional[str] = None
    caption: Optional[str] = None
    credit: Optional[str] = None
    url: Optional[str] = None  # direct download/share link if available


@dataclass(slots=True)
class MediaRef:
    token: Token
    resolved: Optional[MediaAsset]
    source_name: str
    note: Optional[str] = None


@dataclass(slots=True)
class MediaResolution:
    refs: List[MediaRef]
    warnings: List[str]


def resolve_media_tokens(tokens: Iterable[Token], assets: Iterable[MediaAsset]) -> MediaResolution:
    """Match image-related tokens against Drive assets."""
    asset_lookup: Dict[str, MediaAsset] = {}
    for asset in assets:
        asset_lookup[asset.name.lower()] = asset

    refs: list[MediaRef] = []
    warnings: list[str] = []

    def _resolve(name: str, token: Token) -> MediaRef:
        asset = asset_lookup.get(name.lower())
        if not asset:
            warnings.append(f"Missing Drive asset for '{name}'")
        return MediaRef(token=token, resolved=asset, source_name=name, note=None)

    for token in tokens:
        if token.kind == "image":
            refs.append(_resolve(token.text, token))
        elif token.kind == "combine_images":
            for filename in token.data.get("filenames", []):
                refs.append(_resolve(filename, token))
        elif token.kind == "placeholder":
            # Placeholders rely on external mapping (EX.1) to asset.
            refs.append(MediaRef(token=token, resolved=None, source_name=token.text, note="Placeholder needs mapping"))

    return MediaResolution(refs=refs, warnings=warnings)


def build_media_context(resolution: MediaResolution) -> dict[str, list[dict]]:
    """Organise resolved assets by originating token for easy block enrichment."""
    context: dict[str, list[dict]] = {}
    for ref in resolution.refs:
        key = ref.source_name
        context.setdefault(key, [])
        if ref.resolved:
            context[key].append(
                {
                    "file_id": ref.resolved.file_id,
                    "name": ref.resolved.name,
                    "caption": ref.resolved.caption,
                    "credit": ref.resolved.credit,
                    "url": ref.resolved.url,
                    "mime_type": ref.resolved.mime_type,
                }
            )
    return context

