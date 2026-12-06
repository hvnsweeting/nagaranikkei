import json
import dataclasses
from typing import Final
from models import (
    History,
    Episode,
    Chunk,
    HISTORY_FILE,
    JapaneseText,
    EnglishText,
    JSTDateTime,
    AudioURL,
    PodcastSourceId,
    parse_source_id,
)

MAX_HISTORY_PER_SOURCE: Final[int] = 100


def normalize_history(
    history: History, max_per_source: int = MAX_HISTORY_PER_SOURCE
) -> History:
    """Return history sorted descending by published_at, deduplicated by (source, title), and capped per source."""
    if max_per_source <= 0:
        return []
    sorted_history = sorted(history, key=lambda ep: ep.published_at, reverse=True)
    seen: set[tuple[PodcastSourceId, str]] = set()
    counts: dict[PodcastSourceId, int] = {}
    normalized: History = []
    for ep in sorted_history:
        key = (ep.source, str(ep.japanese_title))
        if key in seen:
            continue
        seen.add(key)
        count = counts.get(ep.source, 0)
        if count < max_per_source:
            normalized.append(ep)
            counts[ep.source] = count + 1
    return normalized


def load_history(history_file: str = HISTORY_FILE) -> History:
    """Loader that returns the current history list from file, parsed as strict dataclass instances."""
    try:
        with open(history_file, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, list):
                episodes: History = []
                for item in data:
                    chunks = [
                        Chunk(
                            japanese=JapaneseText(str(c.get("japanese") or "")),
                            romaji=str(c.get("romaji") or ""),
                            meaning=EnglishText(str(c.get("meaning") or "")),
                            kana=str(c.get("kana") or ""),
                        )
                        for c in item.get("chunks", [])
                    ]
                    episodes.append(
                        Episode(
                            japanese_title=JapaneseText(
                                str(item.get("japanese_title", ""))
                            ),
                            english_translation=EnglishText(
                                str(item.get("english_translation", ""))
                            ),
                            published_at=JSTDateTime(str(item.get("published_at", ""))),
                            audio_url=AudioURL(str(item.get("audio_url", ""))),
                            chunks=chunks,
                            is_mock=bool(item.get("is_mock", False)),
                            translation_model=str(
                                item.get("translation_model", "mock")
                            ),
                            source=parse_source_id(item.get("source")),
                        )
                    )
                return episodes
    except FileNotFoundError:
        pass
    except Exception:
        pass
    return []


def save_history(history: History, history_file: str = HISTORY_FILE) -> None:
    """Side-effect function that persists the normalized history list to file."""
    try:
        normalized_history = normalize_history(history)

        with open(history_file, "w", encoding="utf-8") as f:
            json.dump(
                [dataclasses.asdict(ep) for ep in normalized_history],
                f,
                indent=2,
                ensure_ascii=False,
            )
    except Exception as e:
        print(f"Failed to save history: {e}")
