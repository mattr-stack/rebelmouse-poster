from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, Iterable, Mapping, MutableMapping, Optional, Sequence

from .drive_assets import media_assets_from_drive_list
from .rebelmouse_payload import build_rebelmouse_post

DriveFile = Mapping[str, object]
DocumentLoader = Callable[[str], str]
DriveAssetLoader = Callable[[str], Iterable[DriveFile]]
AirtableUpdater = Callable[[str, Mapping[str, object]], object]


@dataclass(slots=True)
class AirtableRecord:
    """Thin wrapper mirroring the Airtable API payload."""

    record_id: str
    fields: Mapping[str, object]


@dataclass(slots=True)
class SeriesMetadata:
    """Container for series-derived taxonomy hints."""

    sections: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)


@dataclass(slots=True)
class AgentConfig:
    """Runtime configuration for the agent pipeline."""

    status_field: str = "Status"
    ready_statuses: Sequence[str] = ("Approved",)
    content_type_field: str = "Content Type"
    doc_field: str = "Google Doc"
    media_folder_field: Optional[str] = "Media Folder"
    basename_field: Optional[str] = "Slug"
    tags_field: Optional[str] = "Tags"
    sections_field: Optional[str] = "Sections"
    author_field: Optional[str] = "Author"
    web_release_field: Optional[str] = "Web Release"
    series_field: Optional[str] = "Series"
    airtable_post_id_field: Optional[str] = "RebelMouse ID"
    airtable_post_url_field: Optional[str] = "RebelMouse URL"
    airtable_status_field: Optional[str] = "CMS Status"
    airtable_status_value: str = "Drafted"
    airtable_basename_field: Optional[str] = "RebelMouse Basename"
    post_status: str = "draft"
    prevent_modifying_updated_ts: bool = True


@dataclass(slots=True)
class ProcessResult:
    """Return value containing all relevant artefacts from processing a record."""

    record_id: str
    payload: Mapping[str, object]
    response: Optional[Mapping[str, object]]
    airtable_updates: Mapping[str, object]
    warnings: Sequence[str]


class RebelMouseAgentPipeline:
    """High-level pipeline orchestrating the RebelMouse publishing flow."""

    def __init__(
        self,
        *,
        document_loader: DocumentLoader,
        drive_asset_loader: DriveAssetLoader | None,
        rebelmouse_client,
        airtable_updater: AirtableUpdater | None = None,
        config: AgentConfig | None = None,
        series_metadata: Mapping[str, SeriesMetadata] | None = None,
    ) -> None:
        self.document_loader = document_loader
        self.drive_asset_loader = drive_asset_loader
        self.client = rebelmouse_client
        self.airtable_updater = airtable_updater
        self.config = config or AgentConfig()
        self.series_metadata = series_metadata or {}

    # ---------------- Public API ---------------- #

    def process_record(
        self,
        record: AirtableRecord,
        *,
        execute: bool = True,
    ) -> ProcessResult:
        """Build, optionally publish, and persist metadata for ``record``."""

        if not self._record_is_ready(record):
            raise ValueError("Airtable record is not in an approvable status.")

        content_type = self._required_field(record, self.config.content_type_field)
        doc_id = self._extract_drive_id(
            self._required_field(record, self.config.doc_field)
        )
        folder_id = self._extract_drive_id(
            self._optional_field(record, self.config.media_folder_field)
        )
        basename = self._optional_field(record, self.config.basename_field)

        raw_text = self.document_loader(doc_id)
        drive_assets: Iterable[DriveFile] = []
        if folder_id and self.drive_asset_loader:
            drive_assets = list(self.drive_asset_loader(folder_id))

        media_assets = media_assets_from_drive_list(drive_assets)
        post = build_rebelmouse_post(
            raw_text,
            content_type=content_type,
            media_assets=media_assets,
            basename=basename,
        )

        warnings = list(post.get("warnings") or [])
        payload = self._prepare_publish_payload(record, post)

        response: Optional[Mapping[str, object]] = None
        updates: Mapping[str, object] = {}
        if execute:
            response = self._publish(record, payload)
            updates = self._prepare_airtable_updates(payload, response)
            if updates and self.airtable_updater:
                self.airtable_updater(record.record_id, updates)

        return ProcessResult(
            record_id=record.record_id,
            payload=payload,
            response=response,
            airtable_updates=updates,
            warnings=warnings,
        )

    # ---------------- Internals ---------------- #

    def _publish(
        self,
        record: AirtableRecord,
        payload: Mapping[str, object],
    ) -> Mapping[str, object]:
        post_id = self._optional_field(record, self.config.airtable_post_id_field)
        if post_id:
            return self.client.update_post(post_id, payload)
        return self.client.create_post(payload)

    def _record_is_ready(self, record: AirtableRecord) -> bool:
        value = self._optional_field(record, self.config.status_field)
        if value is None:
            return True
        ready = tuple(s.lower() for s in self.config.ready_statuses)
        return isinstance(value, str) and value.strip().lower() in ready

    def _prepare_publish_payload(
        self,
        record: AirtableRecord,
        post: MutableMapping[str, object],
    ) -> MutableMapping[str, object]:
        payload: MutableMapping[str, object] = dict(post)
        payload.pop("warnings", None)
        payload.pop("media_context", None)
        payload.pop("blocks", None)
        payload.setdefault("status", self.config.post_status)
        if self.config.prevent_modifying_updated_ts:
            payload.setdefault("prevent_modifying_updated_ts", True)

        # Merge taxonomy from series metadata and record-level fields.
        series_sections, series_tags = self._series_taxonomy(record)
        record_sections = self._extract_list_field(record, self.config.sections_field)
        record_tags = self._extract_list_field(record, self.config.tags_field)

        taxonomy_sections = self._merge_unique([], series_sections, record_sections)
        if taxonomy_sections:
            payload["taxonomy_sections"] = taxonomy_sections

        existing_tags = self._normalise_list(payload.get("tags"))
        payload_tags = self._merge_unique(existing_tags, series_tags, record_tags)
        if payload_tags:
            payload["tags"] = payload_tags

        author = self._optional_field(record, self.config.author_field)
        if author and not payload.get("author"):
            payload["author"] = author

        web_release = self._optional_field(record, self.config.web_release_field)
        if web_release:
            meta = dict(payload.get("meta") or {})
            meta.setdefault("web_release", web_release)
            payload["meta"] = meta

        return payload

    def _prepare_airtable_updates(
        self,
        payload: Mapping[str, object],
        response: Optional[Mapping[str, object]],
    ) -> Mapping[str, object]:
        updates: dict[str, object] = {}

        if self.config.airtable_status_field:
            updates[self.config.airtable_status_field] = self.config.airtable_status_value

        if self.config.airtable_post_url_field:
            url = None
            if response:
                url = _first_non_empty(response.get("post_url"), response.get("url"))
            if not url:
                url = _first_non_empty(payload.get("post_url"), payload.get("url"))
            if url:
                updates[self.config.airtable_post_url_field] = url

        if self.config.airtable_post_id_field and response:
            post_id = response.get("id")
            if post_id is not None:
                updates[self.config.airtable_post_id_field] = post_id

        if self.config.airtable_basename_field:
            basename = None
            if response:
                basename = response.get("basename")
            if not basename:
                basename = payload.get("basename")
            if basename:
                updates[self.config.airtable_basename_field] = basename

        return updates

    def _series_taxonomy(self, record: AirtableRecord) -> tuple[list[str], list[str]]:
        if not self.config.series_field:
            return [], []
        series_ids = self._extract_list_field(record, self.config.series_field)
        sections: list[str] = []
        tags: list[str] = []
        for series_id in series_ids:
            meta = self.series_metadata.get(series_id)
            if not meta:
                continue
            sections.extend(meta.sections)
            tags.extend(meta.tags)
        return sections, tags

    def _required_field(self, record: AirtableRecord, field_name: Optional[str]) -> str:
        value = self._optional_field(record, field_name)
        if not value:
            raise ValueError(f"Missing required Airtable field: {field_name}")
        return value

    def _optional_field(self, record: AirtableRecord, field_name: Optional[str]) -> Optional[str]:
        if not field_name:
            return None
        raw = record.fields.get(field_name)
        return _normalise_field_value(raw)

    def _extract_list_field(
        self, record: AirtableRecord, field_name: Optional[str]
    ) -> list[str]:
        if not field_name:
            return []
        raw = record.fields.get(field_name)
        return _normalise_to_list(raw)

    def _merge_unique(self, *sources: Sequence[str]) -> list[str]:
        seen: set[str] = set()
        merged: list[str] = []
        for source in sources:
            for item in source:
                if not item:
                    continue
                key = item.strip()
                if not key or key.lower() in seen:
                    continue
                seen.add(key.lower())
                merged.append(item)
        return merged

    def _normalise_list(self, value: object) -> list[str]:
        if isinstance(value, (list, tuple)):
            return [str(item) for item in value if item]
        if isinstance(value, str):
            return [value]
        return []

    def _extract_drive_id(self, value: Optional[str]) -> Optional[str]:
        if not value:
            return None
        doc_match = _DOC_ID_RE.search(value)
        if doc_match:
            return doc_match.group(1)
        folder_match = _FOLDER_ID_RE.search(value)
        if folder_match:
            return folder_match.group(1)
        return value.strip()


_DOC_ID_RE = re.compile(r"/d/([a-zA-Z0-9_-]+)")
_FOLDER_ID_RE = re.compile(r"/(?:folders|d)/([a-zA-Z0-9_-]+)")


def _normalise_field_value(value: object) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, str):
        return value.strip() or None
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, Mapping):
        for key in ("id", "fileId", "file_id", "value", "text", "name", "url"):
            nested = value.get(key)
            if nested:
                return _normalise_field_value(nested)
        return None
    if isinstance(value, Sequence):
        for item in value:
            result = _normalise_field_value(item)
            if result:
                return result
        return None
    return str(value)


def _normalise_to_list(value: object) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, Mapping):
        for key in ("name", "value", "text", "label", "id"):
            if key in value and value[key]:
                nested = value[key]
                if isinstance(nested, list):
                    return _normalise_to_list(nested)
                return _normalise_to_list(str(nested))
        return []
    if isinstance(value, Sequence):
        output: list[str] = []
        for item in value:
            output.extend(_normalise_to_list(item))
        return output
    return [str(value)]


def _first_non_empty(*values: object) -> Optional[str]:
    for value in values:
        text = _normalise_field_value(value)
        if text:
            return text
    return None


__all__ = [
    "AirtableRecord",
    "AgentConfig",
    "ProcessResult",
    "RebelMouseAgentPipeline",
    "SeriesMetadata",
]
