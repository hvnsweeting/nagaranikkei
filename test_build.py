#!/usr/bin/env python3
import json
import os
import tempfile
import unittest
import urllib.request
import difflib
from unittest.mock import patch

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
    sanitize_audio_url,
    episode_page_slug,
    normalize_history,
    load_history,
    save_history,
    Chunk,
    Episode,
    History,
    PodcastSource,
    PodcastSourceId,
    PODCAST_SOURCES,
    PODCAST_SITE_URL,
    BASE_URL,
    RSS_URL,
    get_source,
    parse_source_id,
)
from models import (
    DEFAULT_SOURCE_ID,
    JapaneseText,
    EnglishText,
    JSTDateTime,
    AudioURL,
)
from utils import is_http_url, is_safe_slug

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
        page_title = f"ながら日経 Tracker • {jp_title}"
        page_desc = f"English Translation: {en_trans}"
        og_page_url = f"{BASE_URL}/2026-05-31.html"

        actual_html = render_html_content(
            f"{back_link_html}\n{card_html}",
            title=page_title,
            description=page_desc,
            og_url=og_page_url,
            show_source_filters=False,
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
        nagara_malicious = Episode(
            japanese_title=JapaneseText("テスト"),
            english_translation=EnglishText("Test"),
            published_at=JSTDateTime("2026-05-31 15:30:00"),
            audio_url=AudioURL("javascript:alert('xss')"),
            chunks=[],
            is_mock=False,
            translation_model="mock",
            source=PodcastSourceId.NAGARA_NIKKEI,
        )
        teppei_malicious = Episode(
            japanese_title=JapaneseText("てっぺいテスト"),
            english_translation=EnglishText("Teppei Test"),
            published_at=JSTDateTime("2026-05-31 15:30:00"),
            audio_url=AudioURL("javascript:alert('xss')"),
            chunks=[],
            is_mock=False,
            translation_model="mock",
            source=PodcastSourceId.TEPPEI,
        )
        nagara_card = format_episode_card(nagara_malicious)
        nagara_rss = format_rss_item(nagara_malicious)
        teppei_card = format_episode_card(teppei_malicious)
        teppei_rss = format_rss_item(teppei_malicious)

        # Verify both sources fall back to their own safe site_url and do not contain javascript:
        self.assertNotIn("javascript:alert('xss')", nagara_card)
        self.assertNotIn("javascript:alert('xss')", nagara_rss)
        self.assertIn("https://www.radionikkei.jp/nagara/", nagara_card)
        self.assertIn("https://www.radionikkei.jp/nagara/", nagara_rss)

        self.assertNotIn("javascript:alert('xss')", teppei_card)
        self.assertNotIn("javascript:alert('xss')", teppei_rss)
        self.assertIn("https://nihongoconteppei.com/", teppei_card)
        self.assertIn("https://nihongoconteppei.com/", teppei_rss)

    # 3. Multi-source unit tests
    def test_podcast_sources_configuration(self) -> None:
        self.assertEqual(PodcastSourceId.NAGARA_NIKKEI, "nagaranikkei")
        self.assertEqual(PodcastSourceId.TEPPEI, "teppei")
        self.assertEqual(DEFAULT_SOURCE_ID, PodcastSourceId.NAGARA_NIKKEI)
        self.assertEqual(len(PODCAST_SOURCES), 2)
        self.assertEqual(PODCAST_SOURCES[0].id, PodcastSourceId.NAGARA_NIKKEI)
        self.assertEqual(PODCAST_SOURCES[0].name, "ながら日経")
        self.assertEqual(
            PODCAST_SOURCES[0].rss_url, "https://feeds.megaphone.fm/nagara"
        )
        self.assertEqual(
            PODCAST_SOURCES[0].site_url, "https://www.radionikkei.jp/nagara/"
        )
        self.assertEqual(
            PODCAST_SOURCES[0].ignored_title_prefixes, ("NIKKEI THE PITCH",)
        )
        self.assertEqual(PODCAST_SOURCES[1].id, PodcastSourceId.TEPPEI)
        self.assertEqual(PODCAST_SOURCES[1].name, "Nihongo con Teppei")
        self.assertEqual(
            PODCAST_SOURCES[1].rss_url, "https://nihongoconteppei.com/feed/podcast"
        )
        self.assertEqual(PODCAST_SOURCES[1].site_url, "https://nihongoconteppei.com/")
        self.assertEqual(PODCAST_SOURCES[1].ignored_title_prefixes, ())
        self.assertEqual(RSS_URL, "https://feeds.megaphone.fm/nagara")
        self.assertEqual(PODCAST_SITE_URL, "https://www.radionikkei.jp/nagara/")
        self.assertIsInstance(get_source(PodcastSourceId.TEPPEI), PodcastSource)

    def test_parse_source_id(self) -> None:
        self.assertEqual(parse_source_id("nagaranikkei"), PodcastSourceId.NAGARA_NIKKEI)
        self.assertEqual(parse_source_id("teppei"), PodcastSourceId.TEPPEI)
        self.assertEqual(parse_source_id(None), DEFAULT_SOURCE_ID)
        self.assertEqual(parse_source_id(""), DEFAULT_SOURCE_ID)
        self.assertEqual(parse_source_id("unknown"), DEFAULT_SOURCE_ID)
        self.assertEqual(parse_source_id(123), DEFAULT_SOURCE_ID)

    def test_sanitize_audio_url_with_fallback(self) -> None:
        self.assertEqual(
            sanitize_audio_url(
                "  https://example.com/ep.mp3  ",
                fallback_url="https://nihongoconteppei.com/",
            ),
            "https://example.com/ep.mp3",
        )
        self.assertEqual(
            sanitize_audio_url(
                "HTTPS://nihongoconteppei.com/ep1.mp3",
                fallback_url="https://nihongoconteppei.com/",
            ),
            "HTTPS://nihongoconteppei.com/ep1.mp3",
        )
        self.assertEqual(
            sanitize_audio_url(
                "javascript:alert(1)",
                fallback_url="HTTP://nihongoconteppei.com/",
            ),
            "HTTP://nihongoconteppei.com/",
        )
        self.assertEqual(
            sanitize_audio_url(
                None,
                fallback_url="javascript:bad()",
            ),
            PODCAST_SITE_URL,
        )
        self.assertTrue(is_http_url("HTTPS://example.com/a.mp3"))
        self.assertFalse(is_http_url("javascript:alert(1)"))

    def test_is_safe_slug_and_episode_page_slug(self) -> None:
        self.assertTrue(is_safe_slug("2026-05-31"))
        self.assertTrue(is_safe_slug("teppei-2026-05-31"))
        self.assertTrue(is_safe_slug("abc_123"))
        self.assertFalse(is_safe_slug(""))
        self.assertFalse(is_safe_slug("../etc"))
        self.assertFalse(is_safe_slug("2026/05/31"))
        self.assertFalse(is_safe_slug("bad slug"))
        self.assertFalse(is_safe_slug("日本語"))

        nagara_ep = self.mock_history[0]
        self.assertEqual(episode_page_slug(nagara_ep), "2026-05-31")

        teppei_ep = Episode(
            japanese_title=JapaneseText("日本語の勉強"),
            english_translation=EnglishText("Studying Japanese"),
            published_at=JSTDateTime("2026-05-31 15:30:00"),
            audio_url=AudioURL("https://nihongoconteppei.com/ep.mp3"),
            chunks=[],
            source=PodcastSourceId.TEPPEI,
        )
        self.assertEqual(episode_page_slug(teppei_ep), "teppei-2026-05-31")

        for reserved in ("index", "learning-words", "../baddate", "２０２６-０５-３１"):
            reserved_ep = Episode(
                japanese_title=JapaneseText("Reserved"),
                english_translation=EnglishText("Reserved"),
                published_at=JSTDateTime(reserved),
                audio_url=AudioURL("https://nihongoconteppei.com/ep.mp3"),
                chunks=[],
                source=PodcastSourceId.NAGARA_NIKKEI,
            )
            self.assertEqual(episode_page_slug(reserved_ep), "")

    def test_parse_xml_with_custom_prefixes_and_fallback(self) -> None:
        xml_bytes = b"""<?xml version="1.0" encoding="UTF-8"?>
        <rss>
          <channel>
            <item>
              <title>NIKKEI THE PITCH Talk</title>
              <pubDate>Mon, 01 Jun 2026 00:00:00 GMT</pubDate>
              <link>javascript:evil()</link>
            </item>
            <item>
              <title>Unsafe Link With Safe Enclosure</title>
              <pubDate>Tue, 02 Jun 2026 00:00:00 GMT</pubDate>
              <link>javascript:evil()</link>
              <enclosure url="https://cdn.example.com/ep.mp3" type="audio/mpeg" />
            </item>
          </channel>
        </rss>"""
        episodes = parse_xml_to_episodes_metadata(
            xml_bytes,
            limit=5,
            ignored_prefixes=(),
            fallback_url="https://nihongoconteppei.com/",
        )
        self.assertEqual(len(episodes), 2)
        self.assertEqual(episodes[0][0], "NIKKEI THE PITCH Talk")
        self.assertEqual(episodes[0][2], "https://nihongoconteppei.com/")
        self.assertEqual(episodes[1][0], "Unsafe Link With Safe Enclosure")
        self.assertEqual(episodes[1][2], "https://cdn.example.com/ep.mp3")

    def test_normalize_history_caps_per_source_and_sorts(self) -> None:
        episodes: History = [
            Episode(
                japanese_title=JapaneseText(f"N{i}"),
                english_translation=EnglishText(f"N{i}"),
                published_at=JSTDateTime(f"2026-06-0{i} 10:00:00"),
                audio_url=AudioURL("https://feeds.megaphone.fm/n.mp3"),
                chunks=[],
                source=PodcastSourceId.NAGARA_NIKKEI,
            )
            for i in range(1, 5)
        ] + [
            Episode(
                japanese_title=JapaneseText(f"T{i}"),
                english_translation=EnglishText(f"T{i}"),
                published_at=JSTDateTime(f"2026-05-0{i} 10:00:00"),
                audio_url=AudioURL("https://nihongoconteppei.com/t.mp3"),
                chunks=[],
                source=PodcastSourceId.TEPPEI,
            )
            for i in range(1, 5)
        ]
        # Even though all Nagara episodes are newer than all Teppei episodes,
        # capping at 2 per source retains 2 Nagara and 2 Teppei in descending order.
        normalized = normalize_history(episodes, max_per_source=2)
        self.assertEqual(
            [ep.japanese_title for ep in normalized],
            ["N4", "N3", "T4", "T3"],
        )
        self.assertEqual(normalize_history(episodes, max_per_source=0), [])

        # Duplicate (source, title) entries keep only the newest, while distinct sources with same title are both kept
        dup_history: History = [
            Episode(
                japanese_title=JapaneseText("Same"),
                english_translation=EnglishText("Old Teppei"),
                published_at=JSTDateTime("2026-05-01 10:00:00"),
                audio_url=AudioURL("https://nihongoconteppei.com/old.mp3"),
                chunks=[],
                source=PodcastSourceId.TEPPEI,
            ),
            Episode(
                japanese_title=JapaneseText("Same"),
                english_translation=EnglishText("New Teppei"),
                published_at=JSTDateTime("2026-06-05 10:00:00"),
                audio_url=AudioURL("https://nihongoconteppei.com/new.mp3"),
                chunks=[],
                source=PodcastSourceId.TEPPEI,
            ),
            Episode(
                japanese_title=JapaneseText("Other Teppei"),
                english_translation=EnglishText("Other Teppei"),
                published_at=JSTDateTime("2026-06-04 10:00:00"),
                audio_url=AudioURL("https://nihongoconteppei.com/other.mp3"),
                chunks=[],
                source=PodcastSourceId.TEPPEI,
            ),
            Episode(
                japanese_title=JapaneseText("Same"),
                english_translation=EnglishText("Nagara Same"),
                published_at=JSTDateTime("2026-06-03 10:00:00"),
                audio_url=AudioURL("https://feeds.megaphone.fm/n.mp3"),
                chunks=[],
                source=PodcastSourceId.NAGARA_NIKKEI,
            ),
        ]
        deduped = normalize_history(dup_history, max_per_source=2)
        self.assertEqual(
            [(ep.source, ep.english_translation) for ep in deduped],
            [
                (PodcastSourceId.TEPPEI, "New Teppei"),
                (PodcastSourceId.TEPPEI, "Other Teppei"),
                (PodcastSourceId.NAGARA_NIKKEI, "Nagara Same"),
            ],
        )

    def test_load_and_save_history_with_sources(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            hist_path = os.path.join(tmpdir, "history.json")
            raw = [
                {
                    "japanese_title": "Legacy",
                    "english_translation": "Legacy",
                    "published_at": "2026-05-01 10:00:00",
                    "audio_url": "https://feeds.megaphone.fm/a.mp3",
                    "chunks": [],
                },
                {
                    "japanese_title": "Teppei Ep",
                    "english_translation": "Teppei Ep",
                    "published_at": "2026-06-01 10:00:00",
                    "audio_url": "https://nihongoconteppei.com/b.mp3",
                    "chunks": [],
                    "source": "teppei",
                },
                {
                    "japanese_title": "Invalid Source",
                    "english_translation": "Invalid",
                    "published_at": "2026-04-01 10:00:00",
                    "audio_url": "https://feeds.megaphone.fm/c.mp3",
                    "chunks": [],
                    "source": "unknown-feed",
                },
            ]
            with open(hist_path, "w", encoding="utf-8") as f:
                json.dump(raw, f)

            loaded = load_history(hist_path)
            self.assertEqual(loaded[0].source, PodcastSourceId.NAGARA_NIKKEI)
            self.assertEqual(loaded[1].source, PodcastSourceId.TEPPEI)
            self.assertEqual(loaded[2].source, PodcastSourceId.NAGARA_NIKKEI)

            save_history(loaded, hist_path)
            reloaded = load_history(hist_path)
            self.assertEqual(
                [ep.japanese_title for ep in reloaded],
                ["Teppei Ep", "Legacy", "Invalid Source"],
            )
            self.assertEqual(reloaded[0].source, PodcastSourceId.TEPPEI)

    def test_teppei_rendering_and_rss(self) -> None:
        teppei_ep = Episode(
            japanese_title=JapaneseText("日本語の勉強"),
            english_translation=EnglishText("Studying Japanese"),
            published_at=JSTDateTime("2026-06-02 09:00:00"),
            audio_url=AudioURL("https://nihongoconteppei.com/ep1.mp3"),
            chunks=[
                Chunk(
                    japanese=JapaneseText("日本語"),
                    romaji="nihongo",
                    meaning=EnglishText("Japanese language"),
                )
            ],
            is_mock=False,
            translation_model="gemini-mock",
            source=PodcastSourceId.TEPPEI,
        )
        card = format_episode_card(teppei_ep)
        self.assertIn('data-source="teppei"', card)
        self.assertIn(
            '<span class="source-badge source-teppei">Nihongo con Teppei</span>', card
        )
        self.assertIn('href="teppei-2026-06-02.html" class="permalink"', card)
        self.assertIn('data-url="teppei-2026-06-02.html"', card)

        rss_item = format_rss_item(teppei_ep)
        self.assertIn(f"<link>{BASE_URL}/teppei-2026-06-02.html</link>", rss_item)
        self.assertIn('<guid isPermaLink="false">teppei:日本語の勉強</guid>', rss_item)
        self.assertIn("<category>Nihongo con Teppei</category>", rss_item)

        empty_slug_ep = Episode(
            japanese_title=JapaneseText("日本語"),
            english_translation=EnglishText("Japanese"),
            published_at=JSTDateTime("bad/date"),
            audio_url=AudioURL("https://nihongoconteppei.com/ep1.mp3"),
            chunks=[
                Chunk(
                    japanese=JapaneseText("日本語"),
                    romaji="nihongo",
                    meaning=EnglishText("Japanese language"),
                )
            ],
            source=PodcastSourceId.TEPPEI,
        )
        empty_card = format_episode_card(empty_slug_ep)
        self.assertIn('href="index.html" class="permalink"', empty_card)
        self.assertIn('data-url=""', empty_card)
        self.assertNotIn('data-url=".html"', empty_card)

    def test_render_html_source_filters_toggle(self) -> None:
        with_filters = render_html_content("<div>card</div>", show_source_filters=True)
        self.assertIn('id="source-filter-bar"', with_filters)
        self.assertIn('role="group"', with_filters)
        self.assertIn('aria-pressed="true"', with_filters)
        self.assertIn('aria-pressed="false"', with_filters)
        self.assertNotIn('role="tablist"', with_filters)
        self.assertNotIn('aria-selected="', with_filters)
        self.assertIn("new Set(matchingCards)", with_filters)
        self.assertIn('data-source="all"', with_filters)
        self.assertIn('data-source="nagaranikkei"', with_filters)
        self.assertIn('data-source="teppei"', with_filters)
        self.assertIn('id="filter-empty-state"', with_filters)

        without_filters = render_html_content(
            "<div>card</div>", show_source_filters=False
        )
        self.assertNotIn('id="source-filter-bar"', without_filters)
        self.assertNotIn('id="filter-empty-state"', without_filters)

    def test_build_main_handles_partial_feed_failure_and_dedups_per_source(
        self,
    ) -> None:
        import build

        teppei_xml = b"""<?xml version="1.0" encoding="UTF-8"?>
        <rss><channel><item>
          <title>\xe6\x97\xa5\xe6\x9c\xac\xe8\xaa\x9e</title>
          <pubDate>Tue, 02 Jun 2026 00:00:00 GMT</pubDate>
          <link>https://nihongoconteppei.com/ep1.mp3</link>
        </item></channel></rss>"""

        class FakeResponse:
            def __init__(self, data: bytes) -> None:
                self._data = data

            def read(self) -> bytes:
                return self._data

            def __enter__(self) -> "FakeResponse":
                return self

            def __exit__(self, *args: object) -> None:
                return None

        def fake_urlopen(req: object, timeout: int = 30) -> FakeResponse:
            url = getattr(req, "full_url", "")
            if "megaphone.fm" in url:
                raise OSError("network timeout")
            return FakeResponse(teppei_xml)

        with tempfile.TemporaryDirectory() as tmpdir:
            dist_dir = os.path.join(tmpdir, "dist")
            hist_path = os.path.join(tmpdir, "history.json")
            initial_history: History = [
                Episode(
                    japanese_title=JapaneseText("日本語"),
                    english_translation=EnglishText("Nagara version"),
                    published_at=JSTDateTime("2026-06-01 10:00:00"),
                    audio_url=AudioURL("https://feeds.megaphone.fm/n.mp3"),
                    chunks=[],
                    is_mock=False,
                    translation_model="gemini-mock",
                    source=PodcastSourceId.NAGARA_NIKKEI,
                )
            ]
            save_history(initial_history, hist_path)

            def fake_load() -> History:
                return load_history(hist_path)

            def fake_save(h: History) -> None:
                save_history(h, hist_path)

            with (
                patch.object(build, "DIST_DIR", dist_dir),
                patch.object(urllib.request, "urlopen", side_effect=fake_urlopen),
                patch.object(build, "load_history", side_effect=fake_load),
                patch.object(build, "save_history", side_effect=fake_save),
                patch.object(build, "get_api_key", return_value=None),
            ):
                build.main()

            saved = load_history(hist_path)
            self.assertEqual(len(saved), 2)
            sources = {ep.source for ep in saved}
            self.assertEqual(
                sources, {PodcastSourceId.NAGARA_NIKKEI, PodcastSourceId.TEPPEI}
            )
            self.assertTrue(os.path.exists(os.path.join(dist_dir, "index.html")))
            self.assertTrue(os.path.exists(os.path.join(dist_dir, "2026-06-01.html")))
            self.assertTrue(
                os.path.exists(os.path.join(dist_dir, "teppei-2026-06-02.html"))
            )
            self.assertTrue(os.path.exists(os.path.join(dist_dir, "rss.xml")))
            self.assertTrue(
                os.path.exists(os.path.join(dist_dir, "learning-words.html"))
            )


if __name__ == "__main__":
    unittest.main()
