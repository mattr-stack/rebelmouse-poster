from __future__ import annotations

import quopri
import re
from dataclasses import dataclass, field
from typing import Iterable, List, Optional, Sequence


@dataclass(slots=True)
class Metadata:
    headline: Optional[str] = None
    web_headline: Optional[str] = None
    teaser: Optional[str] = None
    subheadline: Optional[str] = None
    byline: Optional[str] = None
    seo_headline: Optional[str] = None
    seo_description: Optional[str] = None
    seo_terms: Optional[str] = None
    notes: dict[str, str] = field(default_factory=dict)


@dataclass(slots=True)
class Token:
    kind: str
    text: str
    data: dict[str, str] = field(default_factory=dict)

    def __repr__(self) -> str:  # pragma: no cover - debugging helper
        return f"Token({self.kind!r}, {self.text!r}, {self.data!r})"


@dataclass(slots=True)
class ParsedDoc:
    content_type: str
    metadata: Metadata
    tokens: List[Token]
    warnings: List[str] = field(default_factory=list)


def parse_document(raw: str, *, content_type: str) -> ParsedDoc:
    """Entry point. Cleans text, extracts metadata, tokenises the body."""
    clean = _preprocess_text(raw)
    meta, body = _extract_metadata(clean, content_type=content_type)
    tokens, warnings = _tokenise_body(body, content_type=content_type)
    return ParsedDoc(content_type=content_type, metadata=meta, tokens=tokens, warnings=warnings)


def _preprocess_text(raw: str) -> str:
    """Normalise whitespace and decode quoted-printable artefacts."""
    if not raw:
        return ""
    # 1) decode quoted-printable sequences
    try:
        decoded = quopri.decodestring(raw.encode("utf-8")).decode("utf-8")
    except Exception:  # pragma: no cover - defensive
        decoded = raw

    # 1b) insert hard breaks before metadata keys that occasionally lack newlines
    compound_keys = [
        "WEB HED:",
        "PRINT HED:",
        "SEO HED:",
        "MAIN BODY:",
    ]
    for key in compound_keys:
        decoded = re.sub(rf"(?<!\n){re.escape(key)}", f"\n{key}", decoded)

    colon_keys = [
        "HEADLINE:",
        "TEASER:",
        "Chops:",
        "Theory:",
        "Lesson Overview:",
        "PQ:",
        "SEO TERMS:",
        "ED NOTE:",
        "BODY:",
    ]
    if colon_keys:
        key_pattern = re.compile(rf"(?<!\n)(?<![A-Z])({'|'.join(map(re.escape, colon_keys))})")
        decoded = key_pattern.sub(r"\n\1", decoded)
    decoded = re.sub(r"(?<!\n)(FOR IMMEDIATE RELEASE)", r"\n\1", decoded, flags=re.IGNORECASE)
    decoded = re.sub(r"(?<!\n)(By\s+[A-Z])", r"\n\1", decoded)

    # 2) normalise Windows and Mac line endings
    decoded = decoded.replace("\r\n", "\n").replace("\r", "\n")

    # 3) collapse trailing spaces, ensure consistent blank lines
    lines = [line.rstrip() for line in decoded.split("\n")]
    cleaned_lines: list[str] = []
    blank_streak = 0
    for line in lines:
        if not line.strip():
            # keep at most one consecutive blank line
            if blank_streak == 0:
                cleaned_lines.append("")
            blank_streak += 1
        else:
            cleaned_lines.append(line)
            blank_streak = 0
    return "\n".join(cleaned_lines).strip()


def _extract_metadata(text: str, *, content_type: str) -> tuple[Metadata, str]:
    matchers: list[tuple[str, str]] = [
        (r"^HEADLINE:\s*(.+)$", "headline"),
        (r"^HED:\s*(.+)$", "headline"),
        (r"^PRINT HED:\s*(.+)$", "headline"),
        (r"^WEB HED:\s*(.+)$", "web_headline"),
        (r"^TEASER:\s*(.+)$", "teaser"),
        (r"^DECK:\s*(.+)$", "subheadline"),
        (r"^BODY:\s*$", "body_marker"),
        (r"^MAIN BODY:?$", "body_marker"),
        (r"^By\s+(.+)$", "byline"),
        (r"^By\s*[:\-]\s*(.+)$", "byline"),
        (r"^PQ:\s*(.+)$", "pull_quote"),
        (r"^SEO HED:\s*(.+)$", "seo_headline"),
        (r"^SEO DESCRIPTION:\s*(.+)$", "seo_description"),
        (r"^SEO TERMS:\s*(.+)$", "seo_terms"),
        (r"^ED NOTE:\s*(.+)$", "editor_note"),
    ]
    meta = Metadata()
    notes: dict[str, str] = {}

    lines = text.split("\n")
    body_start_index = len(lines)
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue
        hit = False
        for pattern, key in matchers:
            m = re.match(pattern, stripped, flags=re.IGNORECASE)
            if not m:
                continue
            hit = True
            value = m.group(1).strip() if m.lastindex else ""
            if key == "body_marker":
                body_start_index = idx + 1
            elif hasattr(meta, key):
                setattr(meta, key, value)
            else:
                notes.setdefault(key, value)
            break
        if not hit:
            # heuristics: once we enter body, stop metadata extraction
            if body_start_index <= idx:
                break
            if content_type == "press_release" and stripped.upper().startswith("FOR IMMEDIATE RELEASE"):
                notes.setdefault("press_header", stripped)
            if content_type == "lesson" and stripped.upper().startswith("CHOPS"):
                notes.setdefault("lesson_overview", stripped)

    # Body text is everything from body_start_index or first blank line after metadata
    body_lines = lines[body_start_index:] if body_start_index < len(lines) else lines
    # Drop leading blank lines
    while body_lines and not body_lines[0].strip():
        body_lines.pop(0)
    meta.notes = notes
    return meta, "\n".join(body_lines)


LESSON_PLACEHOLDER_RE = re.compile(r"^INSERT\s+(EX\.\d+)", re.IGNORECASE)
IMAGE_NAME_RE = re.compile(r"^[A-Za-z0-9_\-]+\.(jpg|jpeg|png|gif)$", re.IGNORECASE)
COMBINE_RE = re.compile(r"^PLEASE COMBINE:\s*(.+)$", re.IGNORECASE)


def _tokenise_body(body: str, *, content_type: str) -> tuple[list[Token], list[str]]:
    tokens: list[Token] = []
    warnings: list[str] = []
    if not body:
        return tokens, warnings

    lines = body.split("\n")
    buffer: list[str] = []

    def flush_buffer() -> None:
        nonlocal buffer
        if buffer:
            paragraph = " ".join(part.strip() for part in buffer if part.strip())
            if paragraph:
                tokens.append(Token("paragraph", paragraph))
        buffer = []

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            flush_buffer()
            continue

        list_match = re.match(r"^[-*]\s+(.*)$", line)
        placeholder_match = LESSON_PLACEHOLDER_RE.match(line)
        combine_match = COMBINE_RE.match(line)
        image_match = IMAGE_NAME_RE.match(line)

        if placeholder_match:
            flush_buffer()
            tokens.append(Token("placeholder", placeholder_match.group(1).upper()))
            continue
        if combine_match:
            flush_buffer()
            filenames = [part.strip() for part in combine_match.group(1).split(",") if part.strip()]
            tokens.append(Token("combine_images", ", ".join(filenames), data={"filenames": filenames}))
            continue
        if image_match:
            flush_buffer()
            tokens.append(Token("image", image_match.group(0)))
            continue
        if list_match:
            flush_buffer()
            tokens.append(Token("list_item", list_match.group(1)))
            continue

        if _looks_like_heading(line, content_type=content_type):
            flush_buffer()
            tokens.append(Token("heading", line))
        else:
            buffer.append(raw_line)

    flush_buffer()

    if content_type == "lesson":
        has_placeholders = any(tok.kind == "placeholder" for tok in tokens)
        if not has_placeholders:
            warnings.append("Lesson doc missing INSERT EX.# placeholders.")
    if content_type == "rig_rundown":
        image_count = sum(1 for tok in tokens if tok.kind in {"image", "combine_images"})
        if image_count == 0:
            warnings.append("Rig rundown doc contains no image references.")

    return tokens, warnings


def _looks_like_heading(text: str, *, content_type: str) -> bool:
    if not text:
        return False
    if len(text.split()) <= 1:
        return False
    if content_type in {"lesson", "rig_rundown"}:
        if text.isupper():
            return False
        if text.endswith(":"):
            return False  # likely metadata cues
        if text[0].isupper():
            return True
    if content_type == "review":
        # Section headings often Title Case
        if (
            text
            and text[0].isupper()
            and text.lower() != text
            and not any(punct in text for punct in ".!?")
        ):
            return True
    if content_type == "press_release":
        return False
    return False


def tokens_to_blocks(tokens: Sequence[Token], *, content_type: str) -> list[dict]:
    """Convert tokens to higher-level blocks; primitive scaffolding."""
    blocks: list[dict] = []
    current: dict[str, object] | None = None

    def push_current():
        nonlocal current
        if current:
            blocks.append(current)
            current = None

    for token in tokens:
        if content_type == "lesson":
            if token.kind == "heading":
                push_current()
                current = {"type": "lesson_step", "headline": token.text, "body": []}
            elif token.kind == "paragraph":
                if current is None:
                    current = {"type": "intro", "body": []}
                current.setdefault("body", []).append(token.text)
            elif token.kind in {"placeholder", "image"}:
                if current is None:
                    current = {"type": "intro", "body": []}
                images = current.setdefault("media", [])
                images.append(token.data.get("filenames", token.text))
            elif token.kind == "combine_images":
                if current is None:
                    current = {"type": "intro", "body": []}
                current.setdefault("media", []).append(token.data["filenames"])
            else:
                if current is None:
                    current = {"type": "misc", "body": []}
                current.setdefault("body", []).append(token.text)
            continue

        if content_type == "press_release":
            if token.kind == "paragraph":
                blocks.append({"type": "paragraph", "text": token.text})
            elif token.kind == "list_item":
                if blocks and blocks[-1]["type"] == "bullet_list":
                    blocks[-1]["items"].append(token.text)
                else:
                    blocks.append({"type": "bullet_list", "items": [token.text]})
            continue

        if content_type == "rig_rundown":
            if token.kind == "heading":
                push_current()
                current = {"type": "rundown_section", "headline": token.text, "body": []}
            elif token.kind == "image":
                if current is None:
                    current = {"type": "rundown_section", "headline": "Intro", "body": []}
                current.setdefault("media", []).append(token.text)
            else:
                if current is None:
                    current = {"type": "rundown_section", "headline": "Intro", "body": []}
                current.setdefault("body", []).append(token.text)
            continue

        if content_type == "review":
            if token.kind == "heading":
                push_current()
                current = {"type": "review_section", "headline": token.text, "body": []}
            else:
                if current is None:
                    current = {"type": "review_section", "headline": "Intro", "body": []}
                current.setdefault("body", []).append(token.text)
            continue

        blocks.append({"type": token.kind, "text": token.text, "data": token.data})

    if current:
        push_current()

    return blocks


def extract_media_tokens(tokens: Sequence[Token]) -> list[Token]:
    """Return tokens related to media so that resolvers can use them."""
    return [tok for tok in tokens if tok.kind in {"image", "combine_images", "placeholder"}]
