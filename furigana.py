"""Pure, zero-dependency Japanese kana conversion, furigana alignment, and title chunk matching."""

from __future__ import annotations

import html
import unicodedata

from models import Chunk

Segment = tuple[str, str | None]

_ITERATION_MARKS = frozenset("々〆〇")
_EDGE_PUNCT = frozenset("、。！？「」『』【】・〜―…,.!?:; \t\u3000[]")
_SILENT_SEPARATORS = frozenset(" \t\u3000「」『』【】")
_CONSONANTS = frozenset("bcdfghjklmpqrstvwxyz")

_MACRON_MAP: dict[str, str] = {
    "ā": "aa",
    "â": "aa",
    "ī": "ii",
    "î": "ii",
    "ū": "uu",
    "û": "uu",
    "ē": "ei",
    "ê": "ei",
    "ō": "ou",
    "ô": "ou",
}

_ROMAJI_TABLE: dict[str, str] = {
    # 3-char combinations
    "kya": "きゃ",
    "kyu": "きゅ",
    "kyo": "きょ",
    "sha": "しゃ",
    "shu": "しゅ",
    "sho": "しょ",
    "she": "しぇ",
    "sya": "しゃ",
    "syu": "しゅ",
    "syo": "しょ",
    "cha": "ちゃ",
    "chu": "ちゅ",
    "cho": "ちょ",
    "che": "ちぇ",
    "tya": "ちゃ",
    "tyu": "ちゅ",
    "tyo": "ちょ",
    "cya": "ちゃ",
    "cyu": "ちゅ",
    "cyo": "ちょ",
    "nya": "にゃ",
    "nyu": "にゅ",
    "nyo": "にょ",
    "hya": "ひゃ",
    "hyu": "ひゅ",
    "hyo": "ひょ",
    "mya": "みゃ",
    "myu": "みゅ",
    "myo": "みょ",
    "rya": "りゃ",
    "ryu": "りゅ",
    "ryo": "りょ",
    "gya": "ぎゃ",
    "gyu": "ぎゅ",
    "gyo": "ぎょ",
    "jya": "じゃ",
    "jyu": "じゅ",
    "jyo": "じょ",
    "zya": "じゃ",
    "zyu": "じゅ",
    "zyo": "じょ",
    "dya": "ぢゃ",
    "dyu": "ぢゅ",
    "dyo": "ぢょ",
    "bya": "びゃ",
    "byu": "びゅ",
    "byo": "びょ",
    "pya": "ぴゃ",
    "pyu": "ぴゅ",
    "pyo": "ぴょ",
    "tsu": "つ",
    "tsa": "つぁ",
    "tsi": "つぃ",
    "tse": "つぇ",
    "tso": "つぉ",
    "chi": "ち",
    "shi": "し",
    "thi": "てぃ",
    "dhi": "でぃ",
    "kwa": "くぁ",
    "gwa": "ぐぁ",
    "fya": "ふゃ",
    "fyu": "ふゅ",
    "fyo": "ふょ",
    # 2-char combinations
    "ka": "か",
    "ki": "き",
    "ku": "く",
    "ke": "け",
    "ko": "こ",
    "sa": "さ",
    "si": "し",
    "su": "す",
    "se": "せ",
    "so": "そ",
    "ta": "た",
    "ti": "ち",
    "tu": "つ",
    "te": "て",
    "to": "と",
    "na": "な",
    "ni": "に",
    "nu": "ぬ",
    "ne": "ね",
    "no": "の",
    "ha": "は",
    "hi": "ひ",
    "hu": "ふ",
    "fu": "ふ",
    "he": "へ",
    "ho": "ほ",
    "ma": "ま",
    "mi": "み",
    "mu": "む",
    "me": "め",
    "mo": "も",
    "ya": "や",
    "yu": "ゆ",
    "yo": "よ",
    "ye": "いぇ",
    "ra": "ら",
    "ri": "り",
    "ru": "る",
    "re": "れ",
    "ro": "ろ",
    "wa": "わ",
    "wi": "うぃ",
    "we": "うぇ",
    "wo": "を",
    "ga": "が",
    "gi": "ぎ",
    "gu": "ぐ",
    "ge": "げ",
    "go": "ご",
    "za": "ざ",
    "zi": "じ",
    "ji": "じ",
    "zu": "ず",
    "ze": "ぜ",
    "zo": "ぞ",
    "da": "だ",
    "di": "ぢ",
    "du": "づ",
    "de": "で",
    "do": "ど",
    "ba": "ば",
    "bi": "び",
    "bu": "ぶ",
    "be": "べ",
    "bo": "ぼ",
    "pa": "ぱ",
    "pi": "ぴ",
    "pu": "ぷ",
    "pe": "ぺ",
    "po": "ぽ",
    "ja": "じゃ",
    "ju": "じゅ",
    "jo": "じょ",
    "je": "じぇ",
    "fa": "ふぁ",
    "fi": "ふぃ",
    "fe": "ふぇ",
    "fo": "ふぉ",
    "va": "ゔぁ",
    "vi": "ゔぃ",
    "vu": "ゔ",
    "ve": "ゔぇ",
    "vo": "ゔぉ",
    # 1-char vowels
    "a": "あ",
    "i": "い",
    "u": "う",
    "e": "え",
    "o": "お",
}

_PARTICLE_HIRA_EQUIV: dict[str, str] = {
    "は": "わ",
    "へ": "え",
    "を": "お",
}

_LONG_VOWEL_FOR_KANA: dict[str, str] = {
    **{ch: "あ" for ch in "あかさたなはまやらわがざだばぱぁゃ"},
    **{ch: "い" for ch in "いきしちにひみりぎじぢびぴぃ"},
    **{ch: "う" for ch in "うくすつぬふむゆるぐずづぶぷぅゅゔ"},
    **{ch: "い" for ch in "えけせてねへめれげぜでべぺぇ"},
    **{ch: "う" for ch in "おこそとのほもよろをごぞどぼぽぉょ"},
}


def _expand_long_vowel_mark(hira: str) -> str:
    """Expand katakana long-vowel mark ー to match macron-expanded romaji (e.g. しょーと -> しょうと)."""
    out: list[str] = []
    for ch in hira:
        if ch == "ー" and out:
            out.append(_LONG_VOWEL_FOR_KANA.get(out[-1], "ー"))
        else:
            out.append(ch)
    return "".join(out)


def is_kanji(ch: str) -> bool:
    if not ch:
        return False
    code = ord(ch)
    in_cjk = 0x4E00 <= code <= 0x9FFF
    in_ext_a = 0x3400 <= code <= 0x4DBF
    in_compat = 0xF900 <= code <= 0xFAFF
    in_ext_b_plus = 0x20000 <= code <= 0x3FFFF
    return in_cjk or in_ext_a or in_compat or in_ext_b_plus or ch in _ITERATION_MARKS


def is_kana(ch: str) -> bool:
    if not ch:
        return False
    code = ord(ch)
    is_hira = 0x3041 <= code <= 0x309F
    is_kata = 0x30A1 <= code <= 0x30FF
    return is_hira or is_kata or ch == "ー"


def kata_to_hira(text: str) -> str:
    """Convert katakana to hiragana, leaving the long-vowel mark ー and other chars intact."""
    out: list[str] = []
    for ch in text:
        code = ord(ch)
        if 0x30A1 <= code <= 0x30F6:
            out.append(chr(code - 0x60))
        else:
            out.append(ch)
    return "".join(out)


def romaji_to_kana(romaji: str) -> str:
    """Convert Hepburn/Kunrei romaji (with NFC/NFD macrons, apostrophes, hyphens) to hiragana."""
    if not romaji or not romaji.strip():
        return ""

    normalized = unicodedata.normalize("NFC", romaji).lower()
    expanded: list[str] = []
    for ch in normalized:
        if ch in _MACRON_MAP:
            expanded.append(_MACRON_MAP[ch])
        elif ch == "(":
            expanded.append("（")
        elif ch == ")":
            expanded.append("）")
        else:
            expanded.append(ch)
    text = "".join(expanded)

    out: list[str] = []
    i = 0
    n = len(text)

    while i < n:
        ch = text[i]

        if ch in ' \t\n\r-–—/.,!?、。！？「」『』【】・〜―…[]"':
            i += 1
            continue

        if ch in ("（", "）"):
            out.append(ch)
            i += 1
            continue

        if is_kana(ch):
            out.append(kata_to_hira(ch))
            i += 1
            continue

        # Digits cannot be converted directly without risking silent drops (e.g. "100-oku-en").
        if "0" <= ch <= "9":
            return ""

        # Explicit syllabic n' before vowel or y (e.g. kin'yūchō, nisen'okuen)
        if ch == "n" and i + 1 < n and text[i + 1] in ("'", "’"):
            out.append("ん")
            i += 2
            continue

        if ch in ("'", "’"):
            i += 1
            continue

        # Geminate tch -> っ + ch...
        if text.startswith("tch", i):
            out.append("っ")
            i += 1
            continue

        # Traditional Hepburn m before b/p/m -> ん (e.g. shimbun)
        if ch == "m" and i + 1 < n and text[i + 1] in ("b", "p", "m"):
            out.append("ん")
            i += 1
            continue

        # Doubled consonant -> っ (except n)
        if ch in _CONSONANTS and ch != "n" and i + 1 < n and text[i + 1] == ch:
            out.append("っ")
            i += 1
            continue

        # Longest match 3 -> 2 -> 1
        matched = False
        for length in (3, 2, 1):
            if i + length <= n:
                chunk = text[i : i + length]
                kana = _ROMAJI_TABLE.get(chunk)
                if kana is not None:
                    out.append(kana)
                    i += length
                    matched = True
                    break
        if matched:
            continue

        # Standalone n (end of string, or followed by non-vowel / non-y)
        if ch == "n":
            out.append("ん")
            i += 1
            continue

        # Unconvertible ASCII letters (e.g. English words) cannot form clean kana ruby.
        if "a" <= ch <= "z":
            return ""

        i += 1

    return "".join(out)


def _is_ascii_word_char(ch: str) -> bool:
    return ("a" <= ch <= "z") or ("A" <= ch <= "Z") or ("0" <= ch <= "9")


def _extract_verbatim_ascii_tokens(surface: str) -> set[str]:
    """Collect ASCII alphanumeric tokens (including hyphenated forms like ChatGPT-4o) in `surface`."""
    tokens: set[str] = set()
    i = 0
    n = len(surface)
    while i < n:
        if _is_ascii_word_char(surface[i]):
            j = i
            while j < n and (
                _is_ascii_word_char(surface[j])
                or (
                    surface[j] == "-"
                    and j + 1 < n
                    and _is_ascii_word_char(surface[j + 1])
                )
            ):
                j += 1
            whole = surface[i:j].lower()
            tokens.add(whole)
            if "-" in whole:
                for part in whole.split("-"):
                    if part:
                        tokens.add(part)
            i = j
        else:
            i += 1
    return tokens


def chunk_reading_kana(chunk: Chunk) -> str:
    """Return the preferred hiragana reading for a Chunk (explicit kana, else derived from romaji)."""
    if chunk.kana and chunk.kana.strip():
        return kata_to_hira(chunk.kana.strip())

    verbatim = _extract_verbatim_ascii_tokens(chunk.japanese)
    if verbatim and chunk.romaji and chunk.romaji.strip():
        parts: list[str] = []
        matched_verbatim = False
        valid = True
        for raw_tok in chunk.romaji.split():
            cleaned = raw_tok.strip("()[]\"'「」『』【】,.!?")
            if cleaned and cleaned.lower() in verbatim:
                parts.append(cleaned)
                matched_verbatim = True
                continue
            if "-" in cleaned:
                sub_parts = [p for p in cleaned.split("-") if p]
                if any(p.lower() in verbatim for p in sub_parts):
                    for sp in sub_parts:
                        if sp.lower() in verbatim:
                            parts.append(sp)
                            matched_verbatim = True
                        else:
                            k = romaji_to_kana(sp)
                            if not k:
                                valid = False
                                break
                            parts.append(k)
                    if not valid:
                        break
                    continue
            kana_part = romaji_to_kana(raw_tok)
            if not kana_part:
                valid = False
                break
            parts.append(kana_part)
        if valid and matched_verbatim:
            return "".join(parts)

    return romaji_to_kana(chunk.romaji)


def _strip_edge_punct(surface: str, reading: str) -> tuple[str, str, str]:
    """Separate leading/trailing punctuation not represented in the reading."""
    start = 0
    end = len(surface)

    while start < end and (
        surface[start] in _EDGE_PUNCT
        or (surface[start] in ("（", "(") and "（" not in reading)
    ):
        start += 1
    while end > start and (
        surface[end - 1] in _EDGE_PUNCT
        or (surface[end - 1] in ("）", ")") and "）" not in reading)
    ):
        end -= 1

    return surface[:start], surface[start:end], surface[end:]


def _anchor_candidates(kana_run: str, from_romaji: bool) -> list[str]:
    """Return candidate spellings for an anchor kana run in the reading."""
    base = kata_to_hira(kana_run)
    candidates = [base]
    if from_romaji and base:
        if "ー" in base:
            expanded = _expand_long_vowel_mark(base)
            if expanded not in candidates:
                candidates.append(expanded)
        last = base[-1]
        if last in _PARTICLE_HIRA_EQUIV:
            alt = base[:-1] + _PARTICLE_HIRA_EQUIV[last]
            if alt not in candidates:
                candidates.append(alt)
        replaced = "".join(_PARTICLE_HIRA_EQUIV.get(ch, ch) for ch in base)
        if replaced not in candidates:
            candidates.append(replaced)
    return candidates


def _merge_plain_segments(segments: list[Segment]) -> list[Segment]:
    merged: list[Segment] = []
    for text, rt in segments:
        if not text:
            continue
        if rt is None and merged and merged[-1][1] is None:
            merged[-1] = (merged[-1][0] + text, None)
        else:
            merged.append((text, rt))
    return merged


def _split_runs(core: str, reading: str) -> list[tuple[str, str]]:
    """Split into typed runs: 'ruby', 'anchor' (matched in reading), or 'silent' (plain separators)."""
    keep_parens = "（" in reading and "）" in reading
    reading_lower = reading.lower()
    verbatim_tokens = {
        tok for tok in _extract_verbatim_ascii_tokens(core) if tok in reading_lower
    }

    runs: list[tuple[str, str]] = []
    i = 0
    n = len(core)
    while i < n:
        ch = core[i]
        if ch in _SILENT_SEPARATORS:
            if runs and runs[-1][0] == "silent":
                runs[-1] = ("silent", runs[-1][1] + ch)
            else:
                runs.append(("silent", ch))
            i += 1
            continue

        if _is_ascii_word_char(ch):
            j = i
            while j < n and (
                _is_ascii_word_char(core[j])
                or (core[j] == "-" and j + 1 < n and _is_ascii_word_char(core[j + 1]))
            ):
                j += 1
            word = core[i:j]
            kind = "anchor" if word.lower() in verbatim_tokens else "ruby"
            if runs and runs[-1][0] == kind:
                runs[-1] = (kind, runs[-1][1] + word)
            else:
                runs.append((kind, word))
            i = j
            continue

        is_anchor = is_kana(ch) or (keep_parens and ch in ("（", "）"))
        kind = "anchor" if is_anchor else "ruby"
        if runs and runs[-1][0] == kind:
            runs[-1] = (kind, runs[-1][1] + ch)
        else:
            runs.append((kind, ch))
        i += 1
    return runs


def _match_anchor_at(
    reading: str, reading_lower: str, pos: int, text: str, from_romaji: bool
) -> int:
    for cand in _anchor_candidates(text, from_romaji):
        if reading.startswith(cand, pos):
            return len(cand)
        if cand.isascii() and reading_lower.startswith(cand.lower(), pos):
            return len(cand)
    return -1


def _find_anchor(
    reading: str,
    reading_lower: str,
    start: int,
    text: str,
    from_romaji: bool,
    *,
    at_end: bool,
) -> int:
    cands = _anchor_candidates(text, from_romaji)
    if at_end:
        for cand in cands:
            idx = len(reading) - len(cand)
            if idx >= start:
                if reading.endswith(cand):
                    return idx
                if cand.isascii() and reading_lower.endswith(cand.lower()):
                    return idx
        return -1

    for cand in cands:
        idx = (
            reading_lower.find(cand.lower(), start)
            if cand.isascii()
            else reading.find(cand, start)
        )
        if idx != -1:
            return idx
    return -1


def segment_furigana(
    surface: str, reading: str, *, from_romaji: bool = False
) -> list[Segment]:
    """Split `surface` into (text, reading_or_None) ruby segments.

    Segments always concatenate back to `surface`. Pure kana/Latin/punctuation
    surfaces return a single plain segment with no ruby.
    """
    if not surface:
        return []
    hira_reading = kata_to_hira(reading.strip()) if reading else ""
    if not hira_reading:
        return [(surface, None)]

    if not any(is_kanji(ch) for ch in surface):
        return [(surface, None)]
    if kata_to_hira(surface) == hira_reading:
        return [(surface, None)]

    lead, core, trail = _strip_edge_punct(surface, hira_reading)
    if not core or not any(is_kanji(ch) for ch in core):
        return [(surface, None)]

    fallback = _merge_plain_segments(
        [(lead, None), (core, hira_reading), (trail, None)]
    )
    runs = _split_runs(core, hira_reading)
    reading_lower = hira_reading.lower()

    non_silent_indices = [idx for idx, (kind, _) in enumerate(runs) if kind != "silent"]
    last_non_silent = non_silent_indices[-1] if non_silent_indices else -1

    segments: list[Segment] = []
    if lead:
        segments.append((lead, None))

    pos = 0
    for index, (kind, text) in enumerate(runs):
        if kind == "silent":
            segments.append((text, None))
            continue

        if kind == "anchor":
            matched_len = _match_anchor_at(
                hira_reading, reading_lower, pos, text, from_romaji
            )
            if matched_len == -1:
                return fallback
            segments.append((text, None))
            pos += matched_len
            continue

        # kind == "ruby"
        if index == last_non_silent:
            if pos >= len(hira_reading):
                return fallback
            segments.append((text, hira_reading[pos:]))
            pos = len(hira_reading)
            continue

        next_non_silent = next(
            (j for j in range(index + 1, len(runs)) if runs[j][0] != "silent"), -1
        )
        if next_non_silent == -1 or runs[next_non_silent][0] != "anchor":
            return fallback

        next_text = runs[next_non_silent][1]
        is_final_anchor = next_non_silent == last_non_silent
        boundary = _find_anchor(
            hira_reading,
            reading_lower,
            pos + len(text),
            next_text,
            from_romaji,
            at_end=is_final_anchor,
        )
        if boundary == -1:
            boundary = _find_anchor(
                hira_reading,
                reading_lower,
                pos + 1,
                next_text,
                from_romaji,
                at_end=is_final_anchor,
            )
        if boundary == -1:
            return fallback

        segments.append((text, hira_reading[pos:boundary]))
        pos = boundary

    if pos != len(hira_reading):
        return fallback
    if trail:
        segments.append((trail, None))
    return _merge_plain_segments(segments)


def format_ruby_html(surface: str, reading: str, *, from_romaji: bool = False) -> str:
    """Render `surface` with context-escaped native <ruby> tags over kanji runs."""
    parts: list[str] = []
    for text, rt in segment_furigana(surface, reading, from_romaji=from_romaji):
        escaped_text = html.escape(text)
        if rt is None:
            parts.append(escaped_text)
        else:
            parts.append(f"<ruby>{escaped_text}<rt>{html.escape(rt)}</rt></ruby>")
    return "".join(parts)


def _find_nfkc_span(title: str, needle: str, start_pos: int) -> tuple[int, int] | None:
    """Find `needle` in `title` starting at or after `start_pos` using cluster-aware NFKC."""
    norm_needle = unicodedata.normalize("NFKC", needle)
    if not norm_needle:
        return None

    norm_chars: list[str] = []
    orig_starts: list[int] = []
    orig_ends: list[int] = []

    i = start_pos
    n = len(title)
    while i < n:
        j = i + 1
        while j < n and (
            unicodedata.combining(title[j]) > 0 or title[j] in ("\uff9e", "\uff9f")
        ):
            j += 1
        cluster = title[i:j]
        nk = unicodedata.normalize("NFKC", cluster)
        for ch in nk:
            norm_chars.append(ch)
            orig_starts.append(i)
            orig_ends.append(j)
        i = j

    norm_haystack = "".join(norm_chars)
    found = norm_haystack.find(norm_needle)
    if found == -1:
        return None
    end_norm = found + len(norm_needle) - 1
    return orig_starts[found], orig_ends[end_norm]


def split_title_with_chunks(
    title: str, chunks: list[Chunk]
) -> list[tuple[str, Chunk | None]]:
    """Overlay `chunks` onto `title` in order, preserving every original character."""
    if not title or not chunks:
        return [(title, None)] if title else []

    result: list[tuple[str, Chunk | None]] = []
    pos = 0

    for chunk in chunks:
        needle = str(chunk.japanese)
        if not needle:
            continue

        idx = title.find(needle, pos)
        if idx != -1:
            span_start, span_end = idx, idx + len(needle)
        else:
            nfkc_span = _find_nfkc_span(title, needle, pos)
            if nfkc_span is None:
                continue
            span_start, span_end = nfkc_span

        if span_start > pos:
            result.append((title[pos:span_start], None))
        result.append((title[span_start:span_end], chunk))
        pos = span_end

    if pos < len(title):
        result.append((title[pos:], None))

    return result
