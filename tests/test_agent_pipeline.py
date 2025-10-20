from __future__ import annotations

import pytest

from rm_content.agent_pipeline import (
    AirtableRecord,
    AgentConfig,
    RebelMouseAgentPipeline,
    SeriesMetadata,
)


class StubRebelMouseClient:
    def __init__(self) -> None:
        self.created_payload = None
        self.updated_payload = None
        self.post_id = None

    def create_post(self, payload):
        self.created_payload = payload
        return {"id": 42, "post_url": "https://premierguitar.com/test", "basename": payload.get("basename")}

    def update_post(self, post_id, payload):
        self.post_id = post_id
        self.updated_payload = payload
        return {"id": post_id, "post_url": "https://premierguitar.com/updated", "basename": payload.get("basename")}


def sample_document_loader(doc_id: str) -> str:
    assert doc_id == "abc123"
    return (
        "HEADLINE: Sample Lesson\n"
        "By Jane Doe\n\n"
        "Intro paragraph.\n\n"
        "INSERT EX. 1\n\n"
        "Another paragraph."
    )


def sample_drive_loader(folder_id: str):
    assert folder_id == "folder1"
    return [
        {
            "id": "file1",
            "name": "image1.jpg",
            "webContentLink": "https://drive.google.com/uc?id=file1",
        }
    ]


def test_process_record_creates_payload_and_updates_airtable():
    client = StubRebelMouseClient()
    updates: dict[str, object] = {}

    def airtable_update(record_id: str, fields):
        updates.update(fields)
        assert record_id == "rec001"

    pipeline = RebelMouseAgentPipeline(
        document_loader=sample_document_loader,
        drive_asset_loader=sample_drive_loader,
        rebelmouse_client=client,
        airtable_updater=airtable_update,
        config=AgentConfig(
            doc_field="Doc",
            media_folder_field="Folder",
            content_type_field="Type",
            basename_field="Slug",
            tags_field="Manual Tags",
            sections_field="Manual Sections",
            series_field="Series",
            airtable_post_url_field="CMS URL",
            airtable_status_field="CMS Status",
            airtable_status_value="Drafted",
            airtable_basename_field="CMS Basename",
        ),
        series_metadata={
            "ser1": SeriesMetadata(sections=["Series Section"], tags=["Series Tag"])
        },
    )

    record = AirtableRecord(
        record_id="rec001",
        fields={
            "Status": "Approved",
            "Doc": "https://docs.google.com/document/d/abc123/edit",
            "Folder": "https://drive.google.com/drive/folders/folder1",
            "Type": "lesson",
            "Slug": "sample-lesson",
            "Manual Tags": ["Manual Tag", {"name": "Another Tag"}],
            "Manual Sections": ["Intro"],
            "Series": ["ser1"],
        },
    )

    result = pipeline.process_record(record)

    assert "lesson" == result.payload["content_type"]
    assert result.payload["status"] == "draft"
    assert set(result.payload["tags"]) == {"Manual Tag", "Another Tag", "Series Tag"}
    assert set(result.payload["taxonomy_sections"]) == {"Intro", "Series Section"}
    assert result.response["post_url"] == "https://premierguitar.com/test"
    assert updates == {
        "CMS Status": "Drafted",
        "CMS URL": "https://premierguitar.com/test",
        "CMS Basename": "sample-lesson",
        "RebelMouse ID": 42,
    }


def test_process_record_dry_run_skips_publish_and_updates():
    client = StubRebelMouseClient()
    pipeline = RebelMouseAgentPipeline(
        document_loader=sample_document_loader,
        drive_asset_loader=None,
        rebelmouse_client=client,
        airtable_updater=None,
        config=AgentConfig(
            doc_field="Doc",
            media_folder_field=None,
            content_type_field="Type",
        ),
    )

    record = AirtableRecord(
        record_id="rec002",
        fields={
            "Status": "Approved",
            "Doc": "https://docs.google.com/document/d/abc123/edit",
            "Type": "lesson",
        },
    )

    result = pipeline.process_record(record, execute=False)

    assert client.created_payload is None
    assert result.response is None
    assert result.airtable_updates == {}


def test_process_record_with_existing_post_updates():
    client = StubRebelMouseClient()
    pipeline = RebelMouseAgentPipeline(
        document_loader=sample_document_loader,
        drive_asset_loader=None,
        rebelmouse_client=client,
        airtable_updater=None,
        config=AgentConfig(
            doc_field="Doc",
            content_type_field="Type",
            airtable_post_id_field="CMS ID",
        ),
    )

    record = AirtableRecord(
        record_id="rec003",
        fields={
            "Status": "Approved",
            "Doc": "https://docs.google.com/document/d/abc123/edit",
            "Type": "lesson",
            "CMS ID": "999",
        },
    )

    result = pipeline.process_record(record)

    assert client.post_id == "999"
    assert client.updated_payload is not None
    assert result.response["post_url"] == "https://premierguitar.com/updated"


def test_process_record_rejects_unapproved_status():
    pipeline = RebelMouseAgentPipeline(
        document_loader=sample_document_loader,
        drive_asset_loader=None,
        rebelmouse_client=StubRebelMouseClient(),
    )

    record = AirtableRecord(
        record_id="rec004",
        fields={
            "Status": "In Progress",
            "Google Doc": "https://docs.google.com/document/d/abc123/edit",
            "Content Type": "lesson",
        },
    )

    with pytest.raises(ValueError):
        pipeline.process_record(record)
