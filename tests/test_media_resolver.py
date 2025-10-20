from __future__ import annotations

import unittest

from rm_content.doc_parser import Token
from rm_content.media_resolver import MediaAsset, build_media_context, resolve_media_tokens


class MediaResolverTestCase(unittest.TestCase):
    def test_resolves_image_tokens_against_assets(self) -> None:
        tokens = [
            Token(kind="image", text="2G6A9941.JPG"),
            Token(kind="combine_images", text="2G6A0008.JPG, 2G6A0001.JPG", data={"filenames": ["2G6A0008.JPG", "2G6A0001.JPG"]}),
        ]
        assets = [
            MediaAsset(name="2G6A9941.JPG", file_id="file-9941"),
            MediaAsset(name="2G6A0001.JPG", file_id="file-0001"),
            MediaAsset(name="2G6A0008.JPG", file_id="file-0008"),
        ]
        resolution = resolve_media_tokens(tokens, assets)
        self.assertFalse(resolution.warnings)
        file_ids = [ref.resolved.file_id for ref in resolution.refs if ref.resolved]
        self.assertIn("file-0001", file_ids)
        self.assertIn("file-0008", file_ids)

        context = build_media_context(resolution)
        self.assertIn("2G6A9941.JPG", context)
        self.assertEqual(context["2G6A9941.JPG"][0]["file_id"], "file-9941")

    def test_missing_asset_yields_warning(self) -> None:
        tokens = [Token(kind="image", text="missing.JPG")]
        assets = []
        resolution = resolve_media_tokens(tokens, assets)
        self.assertEqual(len(resolution.warnings), 1)
        self.assertIn("missing.JPG", resolution.warnings[0])


if __name__ == "__main__":
    unittest.main()

