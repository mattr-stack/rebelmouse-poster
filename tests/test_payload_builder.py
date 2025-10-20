from __future__ import annotations

import unittest

from rm_content.media_resolver import MediaAsset
from rm_content.payload_builder import build_payload


class PayloadBuilderTestCase(unittest.TestCase):
    def test_build_payload_renders_html_and_metadata(self) -> None:
        raw_doc = """HEADLINE: Sample Title
TEASER: Quick hit
BODY:
Intro paragraph for the article.

Section Heading
- Bullet one
- Bullet two

guitar.jpg
PLEASE COMBINE: amp.jpg, pedal.png
"""
        assets = [
            MediaAsset(name="guitar.jpg", file_id="gtr-1", url="https://cdn.example/gtr.jpg", caption="Guitar Hero"),
            MediaAsset(name="amp.jpg", file_id="amp-1"),
            MediaAsset(name="pedal.png", file_id="pedal-1"),
        ]

        payload = build_payload(raw_doc, content_type="review", media_assets=assets)

        self.assertEqual(payload["metadata"]["headline"], "Sample Title")
        self.assertIn("<p>Intro paragraph for the article.</p>", payload["body_html"])
        self.assertIn("<h2>Section Heading</h2>", payload["body_html"])
        self.assertIn("<ul><li>Bullet one</li><li>Bullet two</li></ul>", payload["body_html"])
        self.assertIn('data-file-id="gtr-1"', payload["body_html"])
        self.assertIn('class="image-combo"', payload["body_html"])
        self.assertIn('data-file-id="amp-1"', payload["body_html"])
        self.assertIn('data-file-id="pedal-1"', payload["body_html"])
        self.assertEqual(payload["brief_html"], "<p>Intro paragraph for the article.</p>")
        self.assertFalse(payload["warnings"])

    def test_build_payload_marks_missing_media(self) -> None:
        raw_doc = """HEADLINE: Another Title
BODY:
Paragraph with image reference.

missing.jpg
"""
        payload = build_payload(raw_doc, content_type="review", media_assets=None)
        self.assertIn('data-missing-image="missing.jpg"', payload["body_html"])


if __name__ == "__main__":
    unittest.main()
