from dataclasses import dataclass
from enum import StrEnum
from typing import Final, NewType, Union


class PodcastSourceId(StrEnum):
    NAGARA_NIKKEI = "nagaranikkei"
    TEPPEI = "teppei"


@dataclass(frozen=True)
class PodcastSource:
    id: PodcastSourceId
    name: str
    rss_url: str
    site_url: str
    ignored_title_prefixes: tuple[str, ...] = ()


DEFAULT_SOURCE_ID: Final[PodcastSourceId] = PodcastSourceId.NAGARA_NIKKEI

PODCAST_SOURCES: Final[tuple[PodcastSource, ...]] = (
    PodcastSource(
        id=PodcastSourceId.NAGARA_NIKKEI,
        name="ながら日経",
        rss_url="https://feeds.megaphone.fm/nagara",
        site_url="https://www.radionikkei.jp/nagara/",
        ignored_title_prefixes=("NIKKEI THE PITCH",),
    ),
    PodcastSource(
        id=PodcastSourceId.TEPPEI,
        name="Nihongo con Teppei",
        rss_url="https://nihongoconteppei.com/feed/podcast",
        site_url="https://nihongoconteppei.com/",
        ignored_title_prefixes=(),
    ),
)

PODCAST_SOURCES_BY_ID: Final[dict[PodcastSourceId, PodcastSource]] = {
    s.id: s for s in PODCAST_SOURCES
}


def get_source(source_id: PodcastSourceId) -> PodcastSource:
    """Return the PodcastSource definition for the given source ID."""
    return PODCAST_SOURCES_BY_ID[source_id]


def parse_source_id(raw: object) -> PodcastSourceId:
    """Parse a raw value into a PodcastSourceId, defaulting to DEFAULT_SOURCE_ID."""
    if not isinstance(raw, str):
        return DEFAULT_SOURCE_ID
    try:
        return PodcastSourceId(raw)
    except ValueError:
        return DEFAULT_SOURCE_ID


# Project Configuration Constants
RSS_URL: Final[str] = PODCAST_SOURCES_BY_ID[DEFAULT_SOURCE_ID].rss_url
PODCAST_SITE_URL: Final[str] = PODCAST_SOURCES_BY_ID[DEFAULT_SOURCE_ID].site_url
HISTORY_FILE: Final[str] = "history.json"
DIST_DIR: Final[str] = "dist"
BASE_URL: Final[str] = "https://hvnsweeting.github.io/nagaranikkei"

# Rust-like NewType wrappers for semantic boundaries
JapaneseText = NewType("JapaneseText", str)
EnglishText = NewType("EnglishText", str)
JSTDateTime = NewType("JSTDateTime", str)
AudioURL = NewType("AudioURL", str)


@dataclass(frozen=True)
class Chunk:
    japanese: JapaneseText
    romaji: str
    meaning: EnglishText
    kana: str = ""


@dataclass(frozen=True)
class Episode:
    japanese_title: JapaneseText
    english_translation: EnglishText
    published_at: JSTDateTime
    audio_url: AudioURL
    chunks: list[Chunk]
    is_mock: bool = False
    translation_model: str = "mock"
    source: PodcastSourceId = DEFAULT_SOURCE_ID


# Algebraic Data Types (ADTs) for API outputs
@dataclass(frozen=True)
class TranslationSuccess:
    english_translation: EnglishText
    chunks: list[Chunk]
    model_used: str


@dataclass(frozen=True)
class TranslationFailure:
    english_translation: EnglishText
    chunks: list[Chunk]
    model_used: str = "mock"


TranslationResult = Union[TranslationSuccess, TranslationFailure]

# Modern PEP 585 Type Aliases
History = list[Episode]
