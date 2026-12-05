#!/usr/bin/env python3
import os
import unittest
import difflib
import sys
from typing import Callable

# Import our builder functions
from build import (
    parse_date,
    parse_xml_to_episodes_metadata,
    format_chunk_html,
    format_episode_card,
    format_interactive_title_html,
    render_html_content,
    render_rss_content,
    format_rss_item,
    clean_json_text,
    Chunk,
    Episode,
    History,
    BASE_URL,
)
from models import JapaneseText, EnglishText, JSTDateTime, AudioURL

EXPECT_DIR = "test/expect"
UPDATE_EXPECT = os.environ.get("UPDATE_EXPECT") == "1"


class TestBuild(unittest.TestCase):
    def setUp(self) -> None:
        os.makedirs(EXPECT_DIR, exist_ok=True)

        # Consistent mock history for deterministic snapshot generation
        self.mock_history: History = [
            Episode(
                japanese_title=JapaneseText("日経平均は反落、米ハイテク安で売り優勢"),
                english_translation=EnglishText(
                    "Nikkei average falls back, selling dominant due to US tech decline"
                ),
                published_at=JSTDateTime("2026-05-31 15:30:00"),
                audio_url=AudioURL("https://feeds.megaphone.fm/nagara-sample"),
                chunks=[
                    Chunk(
                        japanese=JapaneseText("日経平均"),
                        romaji="nikkei heikin",
                        meaning=EnglishText("Nikkei average"),
                    ),
                    Chunk(
                        japanese=JapaneseText("は"),
                        romaji="wa",
                        meaning=EnglishText("is (particle)"),
                    ),
                    Chunk(
                        japanese=JapaneseText("反落"),
                        romaji="hanraku",
                        meaning=EnglishText("fell back / declined"),
                    ),
                ],
                is_mock=False,
                translation_model="gemini-mock",
            )
        ]

    def assert_expect(self, filename: str, actual: str) -> None:
        """Helper that compares actual output with expected golden file.

        If UPDATE_EXPECT=1 is set, it automatically updates the golden file.
        """
        filepath = os.path.join(EXPECT_DIR, filename)

        if UPDATE_EXPECT:
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(actual)
            print(f"Updated expectation: {filepath}")
            return

        if not os.path.exists(filepath):
            # If golden file doesn't exist, create it on first run
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(actual)
            print(f"Created expectation: {filepath}")
            return

        with open(filepath, "r", encoding="utf-8") as f:
            expected = f.read()

        if actual != expected:
            # Generate a beautiful git-style unified diff
            diff = difflib.unified_diff(
                expected.splitlines(keepends=True),
                actual.splitlines(keepends=True),
                fromfile=f"Expected ({filename})",
                tofile="Actual Output",
            )
            diff_text = "".join(diff)
            self.fail(
                f"Expectation mismatch in {filename}!\n"
                f"To update this expectation, run: UPDATE_EXPECT=1 python test_build.py\n\n"
                f"{diff_text}"
            )

    # 1. Unit Tests for pure functions
    def test_parse_date(self) -> None:
        self.assertEqual(
            parse_date("Sun, 31 May 2026 15:30:00 GMT"), "2026-06-01 00:30:00"
        )
        self.assertEqual(
            parse_date("Sun, 31 May 2026 15:30:00 +0000"), "2026-06-01 00:30:00"
        )

    def test_parse_xml_to_episodes_metadata(self) -> None:
        xml_bytes = b"""<?xml version="1.0" encoding="UTF-8"?>
        <rss>
          <channel>
            <item>
              <title>Sample Episode Title</title>
              <pubDate>Sun, 31 May 2026 15:30:00 GMT</pubDate>
              <link>https://www.radionikkei.jp/nagara/sample.html</link>
            </item>
          </channel>
        </rss>"""
        episodes = parse_xml_to_episodes_metadata(xml_bytes, limit=1)
        self.assertEqual(len(episodes), 1)
        title, pub_date, audio_url = episodes[0]
        self.assertEqual(title, "Sample Episode Title")
        self.assertEqual(pub_date, "Sun, 31 May 2026 15:30:00 GMT")
        self.assertEqual(audio_url, "https://www.radionikkei.jp/nagara/sample.html")

    def test_parse_xml_ignores_nikkei_the_pitch(self) -> None:
        """Titles starting with 'NIKKEI THE PITCH' must be skipped."""
        xml_bytes = b"""<?xml version="1.0" encoding="UTF-8"?>
        <rss>
          <channel>
            <item>
              <title>NIKKEI THE PITCH Season 3</title>
              <pubDate>Mon, 01 Jun 2026 00:00:00 GMT</pubDate>
              <link>https://example.com/pitch.html</link>
            </item>
            <item>
              <title>Valid Episode Title</title>
              <pubDate>Sun, 31 May 2026 15:30:00 GMT</pubDate>
              <link>https://www.radionikkei.jp/nagara/sample.html</link>
            </item>
            <item>
              <title>NIKKEI THE PITCH Special</title>
              <pubDate>Sat, 30 May 2026 10:00:00 GMT</pubDate>
              <link>https://example.com/pitch2.html</link>
            </item>
            <item>
              <title>Another Valid Episode</title>
              <pubDate>Fri, 29 May 2026 08:00:00 GMT</pubDate>
              <link>https://www.radionikkei.jp/nagara/another.html</link>
            </item>
          </channel>
        </rss>"""
        episodes = parse_xml_to_episodes_metadata(xml_bytes, limit=5)
        # Only the two valid episodes should be returned
        self.assertEqual(len(episodes), 2)
        self.assertEqual(episodes[0][0], "Valid Episode Title")
        self.assertEqual(episodes[1][0], "Another Valid Episode")

    def test_parse_xml_to_episodes_metadata_security_hardening(self) -> None:
        malicious_xml_doctype = b"""<?xml version="1.0" encoding="UTF-8"?>
        <!DOCTYPE rss [ <!ENTITY xxe "attack"> ]>
        <rss>
          <channel>
            <item>
              <title>Sample Episode Title &xxe;</title>
              <pubDate>Sun, 31 May 2026 15:30:00 GMT</pubDate>
              <link>https://www.radionikkei.jp/nagara/sample.html</link>
            </item>
          </channel>
        </rss>"""
        episodes_doctype = parse_xml_to_episodes_metadata(
            malicious_xml_doctype, limit=1
        )
        self.assertEqual(len(episodes_doctype), 0)

        malicious_xml_entity = b"""<?xml version="1.0" encoding="UTF-8"?>
        <!ENTITY xxe "attack">
        <rss>
          <channel>
            <item>
              <title>Sample Episode Title &xxe;</title>
              <pubDate>Sun, 31 May 2026 15:30:00 GMT</pubDate>
              <link>https://www.radionikkei.jp/nagara/sample.html</link>
            </item>
          </channel>
        </rss>"""
        episodes_entity = parse_xml_to_episodes_metadata(malicious_xml_entity, limit=1)
        self.assertEqual(len(episodes_entity), 0)

    def test_clean_json_text(self) -> None:
        raw_markdown = '```json\n{"english_translation": "Test", "chunks": []}\n```'
        raw_markdown_no_lang = '```\n{"english_translation": "Test", "chunks": []}\n```'
        clean_json = '{"english_translation": "Test", "chunks": []}'

        self.assertEqual(clean_json_text(raw_markdown).strip(), clean_json)
        self.assertEqual(clean_json_text(raw_markdown_no_lang).strip(), clean_json)
        self.assertEqual(clean_json_text(clean_json).strip(), clean_json)

    # 2. Expect (Snapshot) Tests for HTML & XML generation
    def test_expect_chunk_html(self) -> None:
        chunk = Chunk(
            japanese=JapaneseText("反落"),
            romaji="hanraku",
            meaning=EnglishText("fell back / declined"),
        )
        actual_html = format_chunk_html(
            chunk, "2026-05-31", "日経平均は反落、米ハイテク安で売り優勢"
        )
        self.assert_expect("chunk.html", actual_html)

    def test_expect_episode_card(self) -> None:
        actual_html = format_episode_card(self.mock_history[0])
        self.assert_expect("episode_card.html", actual_html)

    def test_expect_full_html_page(self) -> None:
        cards_html = "\n".join(format_episode_card(ep) for ep in self.mock_history)
        actual_html = render_html_content(cards_html)
        self.assert_expect("index.html", actual_html)

    def test_expect_individual_html_page(self) -> None:
        ep = self.mock_history[0]
        back_link_html = """            <div class="back-link-container">
              <a href="index.html" class="back-link">← Back to Dashboard</a>
            </div>"""
        card_html = format_episode_card(ep)
        jp_title = ep.japanese_title
        en_trans = ep.english_translation
        page_title = f"Nihongo con Teppei Tracker • {jp_title}"
        page_desc = f"English Translation: {en_trans}"
        og_page_url = f"{BASE_URL}/2026-05-31.html"

        actual_html = render_html_content(
            f"{back_link_html}\n{card_html}",
            title=page_title,
            description=page_desc,
            og_url=og_page_url,
        )
        self.assert_expect("episode_page.html", actual_html)

    def test_expect_rss_item(self) -> None:
        actual_xml = format_rss_item(self.mock_history[0])
        self.assert_expect("rss_item.xml", actual_xml)

    def test_expect_full_rss_feed(self) -> None:
        items_xml = "\n".join(format_rss_item(ep) for ep in self.mock_history)
        actual_xml = render_rss_content(items_xml)
        self.assert_expect("rss.xml", actual_xml)

    def test_interactive_title_ruby_and_xss_escaping(self) -> None:
        ep = Episode(
            japanese_title=JapaneseText("日経平均は<script>alert(1)</script>反落、"),
            english_translation=EnglishText("Test"),
            published_at=JSTDateTime("2026-05-31 15:30:00"),
            audio_url=AudioURL("https://feeds.megaphone.fm/nagara-sample"),
            chunks=[
                Chunk(
                    japanese=JapaneseText("日経平均"),
                    romaji="nikkei heikin",
                    meaning=EnglishText('Nikkei "avg" & <tag>'),
                ),
                Chunk(
                    japanese=JapaneseText("反落"),
                    romaji="hanraku",
                    meaning=EnglishText("decline"),
                ),
                Chunk(
                    japanese=JapaneseText("、"),
                    romaji=",",
                    meaning=EnglishText(","),
                ),
            ],
            is_mock=False,
            translation_model="mock",
        )
        rendered = format_interactive_title_html(ep)
        self.assertIn("<ruby>日経平均<rt>にっけいへいきん</rt></ruby>", rendered)
        self.assertIn("<ruby>反落<rt>はんらく</rt></ruby>", rendered)
        self.assertIn('class="w"', rendered)
        self.assertNotIn('data-jp="、"', rendered)
        self.assertNotIn("<script>", rendered)
        self.assertIn("&lt;script&gt;", rendered)
        self.assertIn("Nikkei &quot;avg&quot; &amp; &lt;tag&gt;", rendered)

    def test_malicious_audio_url_sanitization(self) -> None:
        malicious_episode = Episode(
            japanese_title=JapaneseText("テスト"),
            english_translation=EnglishText("Test"),
            published_at=JSTDateTime("2026-05-31 15:30:00"),
            audio_url=AudioURL("javascript:alert('xss')"),
            chunks=[],
            is_mock=False,
            translation_model="mock",
        )
        card_html = format_episode_card(malicious_episode)
        rss_item_xml = format_rss_item(malicious_episode)

        # Verify both formats fall back to a safe URL and do not contain javascript:
        self.assertNotIn("javascript:alert('xss')", card_html)
        self.assertNotIn("javascript:alert('xss')", rss_item_xml)
        self.assertIn("https://nihongoconteppei.com/", card_html)
        self.assertIn("https://nihongoconteppei.com/", rss_item_xml)


if __name__ == "__main__":
    unittest.main()
