from __future__ import annotations

import unittest

from rm_content.drive_assets import DRIVE_LIST_FIELDS, fetch_drive_media_assets, media_assets_from_drive_list


class DriveAssetsTestCase(unittest.TestCase):
    def test_media_assets_from_drive_list(self) -> None:
        files = [
            {
                "id": "abc123",
                "name": "2G6A9941.JPG",
                "mimeType": "image/jpeg",
                "description": "Telecaster hero shot",
                "owners": [{"displayName": "Perry Bean"}],
            },
            {
                "id": "def456",
                "name": "Rig Rundown - Daniel Donato.mov",
                "mimeType": "video/quicktime",
                "properties": {"credit": "PG Video Team"},
            },
            {
                "id": None,
                "name": "broken",
            },
        ]
        assets = media_assets_from_drive_list(files)
        self.assertEqual(len(assets), 2)
        jpeg = next(asset for asset in assets if asset.name == "2G6A9941.JPG")
        self.assertEqual(jpeg.caption, "Telecaster hero shot")
        self.assertEqual(jpeg.credit, "Perry Bean")

    def test_fetch_drive_media_assets_paginates(self) -> None:
        responses = [
            {"files": [{"id": "1", "name": "file1.jpg"}], "nextPageToken": "token"},
            {"files": [{"id": "2", "name": "file2.jpg"}]},
        ]
        recorder = FakeDriveService(responses)
        assets = fetch_drive_media_assets(recorder, "folder123", page_size=1)
        self.assertEqual(len(assets), 2)
        # Ensure query included folder id and fields
        first_call = recorder.calls[0]
        self.assertIn("folder123", first_call["q"])
        self.assertEqual(first_call["fields"], DRIVE_LIST_FIELDS)
        self.assertEqual(first_call["pageSize"], 1)


class FakeDriveService:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def files(self):
        return FakeFilesResource(self.responses, self.calls)


class FakeFilesResource:
    def __init__(self, responses, calls):
        self.responses = responses
        self.calls = calls
        self.index = 0

    def list(self, **kwargs):
        self.calls.append(kwargs)
        response = self.responses[self.index]
        self.index += 1
        return FakeRequest(response)


class FakeRequest:
    def __init__(self, response):
        self._response = response

    def execute(self):
        return self._response


if __name__ == "__main__":
    unittest.main()

