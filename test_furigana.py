#!/usr/bin/env python3
"""Unit tests for pure furigana alignment, romaji-to-kana conversion, and title chunk matching."""

import json
import os
import unittest

from furigana import (
    is_kanji,
    kata_to_hira,
    romaji_to_kana,
    segment_furigana,
    format_ruby_html,
    split_title_with_chunks,
    chunk_reading_kana,
)
from models import Chunk, EnglishText, JapaneseText


class TestRomajiToKana(unittest.TestCase):
    def test_basic_hepburn_and_macrons(self) -> None:
        self.assertEqual(romaji_to_kana("yūryō tokkyū"), "ゆうりょうとっきゅう")
        self.assertEqual(romaji_to_kana("hanraku"), "はんらく")
        self.assertEqual(romaji_to_kana("nikkei heikin"), "にっけいへいきん")
        self.assertEqual(romaji_to_kana("mokuteki aimai na"), "もくてきあいまいな")

    def test_apostrophe_n_and_m_before_labials(self) -> None:
        self.assertEqual(
            romaji_to_kana("kin'yūchō ga chōsa"), "きんゆうちょうがちょうさ"
        )
        self.assertEqual(romaji_to_kana("Nisen'okuen kibo"), "にせんおくえんきぼ")
        self.assertEqual(romaji_to_kana("shimbun"), "しんぶん")
        self.assertEqual(romaji_to_kana("matchi"), "まっち")

    def test_capitalization_hyphens_and_parentheses(self) -> None:
        self.assertEqual(
            romaji_to_kana("Shichigatsu Mikka (Kin)"), "しちがつみっか（きん）"
        )
        self.assertEqual(romaji_to_kana("sanjū-nen buri ni"), "さんじゅうねんぶりに")
        self.assertEqual(romaji_to_kana("Fujitsū"), "ふじつう")

    def test_empty_and_non_romaji(self) -> None:
        self.assertEqual(romaji_to_kana(""), "")
        self.assertEqual(romaji_to_kana("   "), "")

    def test_nfd_macrons_and_digits(self) -> None:
        self.assertEqual(romaji_to_kana("To\u0304kyo\u0304"), "とうきょう")
        self.assertEqual(romaji_to_kana("100-oku-en"), "")


class TestSegmentFurigana(unittest.TestCase):
    def test_kanji_compatibility_and_extension_b(self) -> None:
        self.assertTrue(is_kanji("﨑"))
        self.assertTrue(is_kanji("𠮷"))
        self.assertEqual(
            segment_furigana("﨑が", "ざきが"),
            [("﨑", "ざき"), ("が", None)],
        )
        self.assertEqual(
            segment_furigana("𠮷野", "よしの"),
            [("𠮷野", "よしの")],
        )

    def test_kata_to_hira(self) -> None:
        self.assertEqual(kata_to_hira("カタカナ"), "かたかな")

    def test_all_kanji_chunk(self) -> None:
        self.assertEqual(
            segment_furigana("有料特急", "ゆうりょうとっきゅう"),
            [("有料特急", "ゆうりょうとっきゅう")],
        )

    def test_okurigana_and_internal_kana(self) -> None:
        self.assertEqual(
            segment_furigana("払い込み", "はらいこみ"),
            [("払", "はら"), ("い", None), ("込", "こ"), ("み", None)],
        )
        self.assertEqual(
            segment_furigana("金融庁が調査", "きんゆうちょうがちょうさ"),
            [("金融庁", "きんゆうちょう"), ("が", None), ("調査", "ちょうさ")],
        )
        self.assertEqual(
            segment_furigana("黄色い声", "きいろいこえ"),
            [("黄色", "きいろ"), ("い", None), ("声", "こえ")],
        )

    def test_romaji_particle_equivalents(self) -> None:
        # Romaji encodes particle は as wa (-> わ), へ as e (-> え), を as o (-> お).
        self.assertEqual(
            segment_furigana("家計には", "かけいにわ", from_romaji=True),
            [("家計", "かけい"), ("には", None)],
        )
        self.assertEqual(
            segment_furigana("の世界へ", "のせかいえ", from_romaji=True),
            [("の", None), ("世界", "せかい"), ("へ", None)],
        )
        # Trailing particle へ must match the end of the reading, not stem え.
        self.assertEqual(
            segment_furigana("2兆円へ", "にちょうえんえ", from_romaji=True),
            [("2兆円", "にちょうえん"), ("へ", None)],
        )
        self.assertEqual(
            segment_furigana("前へ", "まええ", from_romaji=True),
            [("前", "まえ"), ("へ", None)],
        )
        self.assertEqual(
            segment_furigana("経営へ", "けいえいえ", from_romaji=True),
            [("経営", "けいえい"), ("へ", None)],
        )

    def test_kana_only_and_latin_only_need_no_ruby(self) -> None:
        self.assertEqual(segment_furigana("トヨタ", "とよた"), [("トヨタ", None)])
        self.assertEqual(
            segment_furigana("OpenAIに", "おーぷんえーあいに"), [("OpenAIに", None)]
        )
        self.assertEqual(segment_furigana("など", "など"), [("など", None)])

    def test_trailing_punctuation_stays_outside_ruby(self) -> None:
        self.assertEqual(
            segment_furigana("恩恵か？", "おんけいか"),
            [("恩恵", "おんけい"), ("か？", None)],
        )

    def test_parenthesized_date_alignment(self) -> None:
        self.assertEqual(
            segment_furigana("7月4日（土）", "しちがつよっか（どようび）"),
            [
                ("7月4日", "しちがつよっか"),
                ("（", None),
                ("土", "どようび"),
                ("）", None),
            ],
        )

    def test_mixed_verbatim_latin_and_kanji_chunk(self) -> None:
        c1 = Chunk(
            JapaneseText("ChatGPT内に"), "ChatGPT nai ni", EnglishText("inside ChatGPT")
        )
        k1 = chunk_reading_kana(c1)
        self.assertEqual(
            segment_furigana(c1.japanese, k1, from_romaji=True),
            [("ChatGPT", None), ("内", "ない"), ("に", None)],
        )
        c2 = Chunk(JapaneseText("CVC担当者"), "CVC Tantōsha", EnglishText("CVC staff"))
        k2 = chunk_reading_kana(c2)
        self.assertEqual(
            segment_furigana(c2.japanese, k2, from_romaji=True),
            [("CVC", None), ("担当者", "たんとうしゃ")],
        )
        # Vowel-only acronym AI stays plain instead of becoming あい.
        c3 = Chunk(
            JapaneseText("AIパソコン向け"), "AI pasokon muke", EnglishText("for AI PCs")
        )
        k3 = chunk_reading_kana(c3)
        self.assertEqual(
            segment_furigana(c3.japanese, k3, from_romaji=True),
            [("AIパソコン", None), ("向", "む"), ("け", None)],
        )
        # Space-separated verbatim Latin + kanji keeps Latin outside ruby.
        c4 = Chunk(
            JapaneseText("NIKKEI THE PITCH会議室"),
            "NIKKEI THE PITCH Kaigishitsu",
            EnglishText("meeting room"),
        )
        k4 = chunk_reading_kana(c4)
        self.assertEqual(
            segment_furigana(c4.japanese, k4, from_romaji=True),
            [("NIKKEI THE PITCH", None), ("会議室", "かいぎしつ")],
        )
        # Internal brackets around verbatim Latin keep brackets and Latin plain.
        c5 = Chunk(
            JapaneseText("半導体「Windows」で"),
            'Handoutai "Windows" de',
            EnglishText("on Windows"),
        )
        k5 = chunk_reading_kana(c5)
        self.assertEqual(
            segment_furigana(c5.japanese, k5, from_romaji=True),
            [("半導体", "はんどうたい"), ("「Windows」で", None)],
        )
        # Internal quotes around kana + kanji.
        c6 = Chunk(
            JapaneseText("「ショート」化"), "shōto-ka", EnglishText("becoming short")
        )
        k6 = chunk_reading_kana(c6)
        self.assertEqual(
            segment_furigana(c6.japanese, k6, from_romaji=True),
            [("「ショート」", None), ("化", "か")],
        )
        # Hyphenated verbatim token and verbatim digits.
        c7 = Chunk(
            JapaneseText("ChatGPT-4oで"),
            "ChatGPT-4o de",
            EnglishText("with ChatGPT-4o"),
        )
        k7 = chunk_reading_kana(c7)
        self.assertEqual(
            segment_furigana(c7.japanese, k7, from_romaji=True),
            [("ChatGPT-4oで", None)],
        )
        c8 = Chunk(JapaneseText("100億円"), "100-oku-en", EnglishText("10 billion yen"))
        k8 = chunk_reading_kana(c8)
        self.assertEqual(
            segment_furigana(c8.japanese, k8, from_romaji=True),
            [("100", None), ("億円", "おくえん")],
        )

    def test_format_ruby_html_escapes_html(self) -> None:
        self.assertEqual(
            format_ruby_html("反落", "はんらく"),
            "<ruby>反落<rt>はんらく</rt></ruby>",
        )
        html_out = format_ruby_html("<script>漢</script>", "かん")
        self.assertNotIn("<script>", html_out)
        self.assertIn("&lt;script&gt;", html_out)


class TestSplitTitleWithChunks(unittest.TestCase):
    def test_matches_chunks_in_order_and_preserves_gaps(self) -> None:
        title = "日経平均は反落、米ハイテク安で売り優勢"
        chunks = [
            Chunk(
                JapaneseText("日経平均"), "nikkei heikin", EnglishText("Nikkei average")
            ),
            Chunk(JapaneseText("は"), "wa", EnglishText("topic particle")),
            Chunk(JapaneseText("反落"), "hanraku", EnglishText("fell back")),
        ]
        parts = split_title_with_chunks(title, chunks)
        rebuilt = "".join(text for text, _ in parts)
        self.assertEqual(rebuilt, title)
        matched = [c.japanese for _, c in parts if c is not None]
        self.assertEqual(matched, ["日経平均", "は", "反落"])

    def test_matches_nfkc_fullwidth_and_halfwidth_variants(self) -> None:
        title = "6月8日（月)日経平均７万円、アンソロピック｢AI開発減速｣"
        chunks = [
            Chunk(
                JapaneseText("6月8日（月）"),
                "rokugatsu yōka (getsu)",
                EnglishText("June 8"),
            ),
            Chunk(JapaneseText("7万円"), "nanaman'en", EnglishText("70,000 yen")),
            Chunk(
                JapaneseText("「AI開発減速」"),
                "ēai kaihatsu gensoku",
                EnglishText("AI slowdown"),
            ),
        ]
        parts = split_title_with_chunks(title, chunks)
        rebuilt = "".join(text for text, _ in parts)
        self.assertEqual(rebuilt, title)
        matched = [c.japanese for _, c in parts if c is not None]
        self.assertEqual(matched, ["6月8日（月）", "7万円", "「AI開発減速」"])

    def test_matches_halfwidth_voiced_kana_and_nfd_combining_marks(self) -> None:
        parts1 = split_title_with_chunks(
            "ﾊﾞﾅﾅ価格が上昇",
            [Chunk(JapaneseText("バナナ"), "banana", EnglishText("banana"))],
        )
        self.assertEqual("".join(t for t, _ in parts1), "ﾊﾞﾅﾅ価格が上昇")
        self.assertEqual([c.japanese for _, c in parts1 if c is not None], ["バナナ"])

        parts2 = split_title_with_chunks(
            "東京か\u3099発表",
            [Chunk(JapaneseText("東京が"), "tōkyō ga", EnglishText("Tokyo"))],
        )
        self.assertEqual("".join(t for t, _ in parts2), "東京か\u3099発表")
        self.assertEqual([c.japanese for _, c in parts2 if c is not None], ["東京が"])

    def test_real_history_preserves_every_title_and_matches_all_chunks(self) -> None:
        history_path = os.path.join(os.path.dirname(__file__), "history.json")
        if not os.path.exists(history_path):
            return
        with open(history_path, "r", encoding="utf-8") as f:
            episodes = json.load(f)
        if not episodes:
            return
        total_chunks = 0
        matched_chunks = 0
        for ep in episodes:
            title = ep["japanese_title"]
            chunks = [
                Chunk(
                    JapaneseText(c["japanese"]),
                    c["romaji"],
                    EnglishText(c["meaning"]),
                    c.get("kana", ""),
                )
                for c in ep.get("chunks", [])
            ]
            parts = split_title_with_chunks(title, chunks)
            self.assertEqual("".join(t for t, _ in parts), title)
            for c in chunks:
                total_chunks += 1
                kana = chunk_reading_kana(c)
                rebuilt = "".join(
                    t
                    for t, _ in segment_furigana(
                        c.japanese, kana, from_romaji=not c.kana
                    )
                )
                self.assertEqual(rebuilt, c.japanese)
            matched_chunks += sum(1 for _, c in parts if c is not None)
        self.assertGreater(total_chunks, 0)
        self.assertEqual(matched_chunks, total_chunks)


if __name__ == "__main__":
    unittest.main()
