from __future__ import annotations

import unittest

from rm_content.rebelmouse_payload import build_rebelmouse_post


class RebelMousePayloadTestCase(unittest.TestCase):
    def test_build_rebelmouse_post_shapes_expected_fields(self) -> None:
        raw_doc = """HEADLINE: Sample Title
WEB HED: Web Headline
TEASER: Short deck line.
SEO HED: SEO Sample
SEO DESCRIPTION: SEO description sample
SEO TERMS: guitar, tone
BODY:
Intro paragraph with some context.

Section One
This is the first section paragraph.

Section Two
Second section body line.
"""
        post = build_rebelmouse_post(raw_doc, content_type="review", media_assets=None, basename="sample-title")

        self.assertEqual(post["headline"], "Sample Title")
        self.assertEqual(post["web_headline"], "Web Headline")
        self.assertEqual(post["basename"], "sample-title")
        self.assertIn("<p>Intro paragraph with some context.</p>", post["brief"])
        self.assertIn("<p>Short deck line.</p>", post["teaser"])
        self.assertIn("SEO Sample", post["meta"]["seo_headline"])
        self.assertEqual(post["meta"]["seo_terms"], "guitar, tone")

        sections = post.get("sections")
        self.assertIsInstance(sections, list)
        self.assertEqual(len(sections), 2)
        self.assertEqual(sections[0]["headline"], "Section One")
        self.assertIn("<p>This is the first section paragraph.</p>", sections[0]["body"])

        listicle = post.get("listicle")
        self.assertIsNotNone(listicle)
        self.assertEqual(listicle["slides"][0]["headline"], "Section One")


if __name__ == "__main__":
    unittest.main()
