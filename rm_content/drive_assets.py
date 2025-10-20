from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Optional

from .media_resolver import MediaAsset

DRIVE_LIST_FIELDS = (
    "nextPageToken,"
    "files(id,name,mimeType,description,properties,webContentLink,webViewLink,"
    "imageMediaMetadata/cameraModel,imageMediaMetadata/time,digests/md5Checksum,"
    "parents,owners(displayName,name))"
)


def media_assets_from_drive_list(files: Iterable[dict]) -> List[MediaAsset]:
    """Convert raw Drive file dictionaries into MediaAsset objects."""
    assets: list[MediaAsset] = []
    for file_data in files:
        name = file_data.get("name")
        file_id = file_data.get("id")
        if not name or not file_id:
            continue
        caption = _derive_caption(file_data)
        credit = _derive_credit(file_data)
        url = file_data.get("webContentLink") or file_data.get("webViewLink")
        assets.append(
            MediaAsset(
                name=name,
                file_id=file_id,
                mime_type=file_data.get("mimeType"),
                caption=caption,
                credit=credit,
                url=url,
            )
        )
    return assets


def _derive_caption(file_data: dict) -> Optional[str]:
    """Return best-effort caption derived from description or properties."""
    description = file_data.get("description")
    if description:
        return description.strip()
    properties = file_data.get("properties") or {}
    return (properties.get("caption") or properties.get("Title") or "").strip() or None


def _derive_credit(file_data: dict) -> Optional[str]:
    properties = file_data.get("properties") or {}
    credit = properties.get("credit") or properties.get("Credit")
    if credit:
        return credit.strip()
    owners = file_data.get("owners") or []
    if owners:
        first = owners[0]
        return (first.get("displayName") or first.get("name") or "").strip() or None
    return None


def fetch_drive_media_assets(service, folder_id: str, *, page_size: int = 100) -> List[MediaAsset]:
    """Fetch Drive files under folder_id using an authenticated Drive service."""
    if service is None:
        raise ValueError("Drive service instance required.")
    if not folder_id:
        raise ValueError("folder_id is required.")

    files: list[dict] = []
    files_resource = service.files()
    page_token: Optional[str] = None
    while True:
        request = files_resource.list(
            q=f"'{folder_id}' in parents and trashed = false",
            spaces="drive",
            fields=DRIVE_LIST_FIELDS,
            pageToken=page_token,
            pageSize=page_size,
            orderBy="name",
        )
        response = request.execute()
        files.extend(response.get("files", []))
        page_token = response.get("nextPageToken")
        if not page_token:
            break
    return media_assets_from_drive_list(files)
