from __future__ import annotations

import unittest
from pathlib import Path

from rm_content.doc_parser import ParsedDoc, parse_document, tokens_to_blocks


class DocParserTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fixture_root = Path(__file__).resolve().parent.parent

    def load_fixture(self, name: str) -> str:
        path = self.fixture_root / name
        if not path.exists():
            self.skipTest(f"Fixture {name} missing")
        return path.read_text(encoding="utf-8")

    def test_lesson_parser_extracts_metadata_and_tokens(self) -> None:
        raw = self.load_fixture("Tony Rice Lesson.txt")
        parsed = parse_document(raw, content_type="lesson")
        self.assertIsInstance(parsed, ParsedDoc)
        self.assertTrue(parsed.metadata.headline.startswith("8 Licks Tony Rice"))
        self.assertTrue(parsed.metadata.teaser.startswith("A deep dive"))
        headings = [tok for tok in parsed.tokens if tok.kind == "heading"]
        self.assertTrue(headings, "expected heading tokens in lesson doc")
        placeholders = [tok for tok in parsed.tokens if tok.kind == "placeholder"]
        self.assertTrue(placeholders, "lesson doc should expose placeholders for examples")
        blocks = tokens_to_blocks(parsed.tokens, content_type="lesson")
        self.assertTrue(any(block["type"] == "lesson_step" for block in blocks))

    def test_press_release_parser_handles_quoted_printable_and_lists(self) -> None:
        raw = self.load_fixture("revv release.txt")
        parsed = parse_document(raw, content_type="press_release")
        self.assertTrue(any("Winnipeg" in tok.text for tok in parsed.tokens))
        list_items = [tok for tok in parsed.tokens if tok.kind == "list_item"]
        self.assertTrue(list_items, "press release should expose bullet list tokens")
        blocks = tokens_to_blocks(parsed.tokens, content_type="press_release")
        bullet_blocks = [blk for blk in blocks if blk["type"] == "bullet_list"]
        self.assertTrue(bullet_blocks and len(bullet_blocks[0]["items"]) >= 2)

    def test_review_parser_detects_sections(self) -> None:
        raw = self.load_fixture("Godin Review.txt")
        parsed = parse_document(raw, content_type="review")
        self.assertEqual(parsed.metadata.web_headline, "Godin Connaisseur MJ Review")
        headings = [tok.text for tok in parsed.tokens if tok.kind == "heading"]
        self.assertTrue(any("Maple Leaf Rag" in head for head in headings))
        blocks = tokens_to_blocks(parsed.tokens, content_type="review")
        self.assertTrue(
            any(block.get("headline") == "Maple Leaf Rag" for block in blocks if block["type"] == "review_section")
        )

    def test_rig_rundown_parser_captures_images(self) -> None:
        raw = self.load_fixture("Daniel Donato Rig Rundown.txt")
        parsed = parse_document(raw, content_type="rig_rundown")
        self.assertTrue(parsed.metadata.headline.startswith("Rig Rundown"))
        images = [tok for tok in parsed.tokens if tok.kind == "image"]
        self.assertTrue(images, "rig rundown should register image filenames")
        blocks = tokens_to_blocks(parsed.tokens, content_type="rig_rundown")
        self.assertTrue(any(block.get("media") for block in blocks if block["type"] == "rundown_section"))


if __name__ == "__main__":
    unittest.main()
