#!/usr/bin/env python3
import os
import urllib.request
from dataclasses import replace
from typing import assert_never

# 1. Backwards-compatible imports and re-exposures
from models import (
    Chunk,
    Episode,
    History,
    PodcastSource,
    PodcastSourceId,
    PODCAST_SOURCES,
    PODCAST_SITE_URL,
    BASE_URL,
    DIST_DIR,
    RSS_URL,
    JapaneseText,
    EnglishText,
    JSTDateTime,
    AudioURL,
    TranslationSuccess,
    TranslationFailure,
    get_source,
    parse_source_id,
)
from utils import (
    parse_date,
    clean_json_text,
    sanitize_audio_url,
    episode_page_slug,
    get_api_key,
    read_from_env_file,
)
from history import load_history, normalize_history, save_history
from parser import parse_xml_to_episodes_metadata
from analyzer import analyze_japanese, mock_analyze, try_models_recursively
from templates import (
    format_chunk_html,
    format_episode_card,
    format_interactive_title_html,
    render_html_content,
    render_learning_words_html,
)
from rss_generator import format_rss_item, render_rss_content, format_rss_table_row

__all__ = [
    "Chunk",
    "Episode",
    "History",
    "PodcastSource",
    "PodcastSourceId",
    "PODCAST_SOURCES",
    "PODCAST_SITE_URL",
    "BASE_URL",
    "DIST_DIR",
    "RSS_URL",
    "get_source",
    "parse_source_id",
    "parse_date",
    "clean_json_text",
    "sanitize_audio_url",
    "episode_page_slug",
    "get_api_key",
    "read_from_env_file",
    "load_history",
    "normalize_history",
    "save_history",
    "parse_xml_to_episodes_metadata",
    "analyze_japanese",
    "mock_analyze",
    "try_models_recursively",
    "format_chunk_html",
    "format_episode_card",
    "format_interactive_title_html",
    "render_html_content",
    "render_learning_words_html",
    "format_rss_item",
    "render_rss_content",
    "format_rss_table_row",
    "main",
]


def main() -> None:
    print(
        "Starting PodcastTracker Static Site Generator (Python Typed, Functional & Self-Healing)..."
    )
    os.makedirs(DIST_DIR, exist_ok=True)

    # 1. Load history
    history = load_history()

    api_key = get_api_key()
    has_changes = False

    # 2. Fetch, parse, and self-heal each podcast source independently
    for source in PODCAST_SOURCES:
        print(f"Fetching RSS for {source.name} from {source.rss_url}...")
        try:
            req = urllib.request.Request(
                source.rss_url, headers={"User-Agent": "Mozilla/5.0"}
            )
            with urllib.request.urlopen(req, timeout=30) as response:
                xml_data = response.read()
        except Exception as e:
            print(f"Failed to fetch RSS for {source.name}: {e}")
            continue

        episodes_metadata = parse_xml_to_episodes_metadata(
            xml_data,
            limit=5,
            ignored_prefixes=source.ignored_title_prefixes,
            fallback_url=source.site_url,
        )
        if not episodes_metadata:
            print(f"No metadata parsed from feed for {source.name}.")
            continue

        for title, pub_date_str, audio_url in episodes_metadata:
            parsed_date = parse_date(pub_date_str)

            # Deduplicate per source + title so identical titles across sources stay distinct
            existing_index = next(
                (
                    i
                    for i, ep in enumerate(history)
                    if ep.source == source.id and ep.japanese_title == title
                ),
                -1,
            )

            needs_translation = (existing_index == -1) or history[
                existing_index
            ].is_mock

            if needs_translation:
                print(
                    f"Attempting to translate/heal [{source.id.value}] episode: {title}"
                )
                res = analyze_japanese(JapaneseText(title), api_key)

                match res:
                    case TranslationSuccess(english, chunks, model_used):
                        new_episode = Episode(
                            japanese_title=JapaneseText(title),
                            english_translation=english,
                            published_at=JSTDateTime(parsed_date),
                            audio_url=AudioURL(audio_url),
                            chunks=chunks,
                            is_mock=False,
                            translation_model=model_used,
                            source=source.id,
                        )
                    case TranslationFailure(english, chunks, model_used):
                        new_episode = Episode(
                            japanese_title=JapaneseText(title),
                            english_translation=english,
                            published_at=JSTDateTime(parsed_date),
                            audio_url=AudioURL(audio_url),
                            chunks=chunks,
                            is_mock=True,
                            translation_model=model_used,
                            source=source.id,
                        )
                    case unreachable:
                        assert_never(unreachable)

                if existing_index != -1:
                    history[existing_index] = new_episode
                    print(
                        f"Successfully healed existing mock episode using {new_episode.translation_model}: {title}"
                    )
                else:
                    history.append(new_episode)
                    print(
                        f"Added new episode using {new_episode.translation_model}: {title}"
                    )

                has_changes = True
            else:
                existing_ep = history[existing_index]
                model_used = existing_ep.translation_model
                if (
                    existing_ep.published_at != parsed_date
                    or existing_ep.audio_url != audio_url
                ):
                    history[existing_index] = replace(
                        existing_ep,
                        published_at=JSTDateTime(parsed_date),
                        audio_url=AudioURL(audio_url),
                    )
                    has_changes = True
                    print(
                        f"Self-healed timezone/metadata for: {title} -> {parsed_date}"
                    )
                else:
                    print(f"Episode already translated (using {model_used}): {title}")

    # 3. Persist database if any additions or heals occurred
    if has_changes:
        save_history(history)
        history = load_history()

    # 4. Build static outputs
    print("Generating index.html...")
    cards_html = (
        "\n".join(format_episode_card(ep) for ep in history)
        if history
        else """<div class="empty-state">
  <p>No episodes translated yet. Running the workflow will fetch the latest!</p>
</div>"""
    )
    with open(os.path.join(DIST_DIR, "index.html"), "w", encoding="utf-8") as f:
        f.write(
            render_html_content(
                cards_html,
                title="ながら日経 Podcast Tracker",
                description="Daily Japanese learning chunks, kana ruby, romaji, and translations from ながら日経 and Nihongo con Teppei podcast titles.",
                og_url=f"{BASE_URL}/",
                show_source_filters=True,
            )
        )

    print("Generating individual episode pages...")
    for ep in history:
        slug = episode_page_slug(ep)
        if slug:
            source = get_source(ep.source)
            back_link_html = """            <div class="back-link-container">
              <a href="index.html" class="back-link">← Back to Dashboard</a>
            </div>"""
            card_html = format_episode_card(ep)

            jp_title = ep.japanese_title
            en_trans = ep.english_translation
            page_title = f"{source.name} Tracker • {jp_title}"
            page_desc = f"English Translation: {en_trans}"
            og_page_url = f"{BASE_URL}/{slug}.html"

            single_page_content = render_html_content(
                f"{back_link_html}\n{card_html}",
                title=page_title,
                description=page_desc,
                og_url=og_page_url,
                show_source_filters=False,
            )
            page_path = os.path.join(DIST_DIR, f"{slug}.html")
            with open(page_path, "w", encoding="utf-8") as f:
                f.write(single_page_content)

    print("Generating rss.xml...")
    items_xml = "\n".join(format_rss_item(ep) for ep in history)
    with open(os.path.join(DIST_DIR, "rss.xml"), "w", encoding="utf-8") as f:
        f.write(render_rss_content(items_xml))

    print("Generating learning-words.html...")
    with open(
        os.path.join(DIST_DIR, "learning-words.html"), "w", encoding="utf-8"
    ) as f:
        f.write(render_learning_words_html())

    print(f"Static build completed successfully in '{DIST_DIR}' folder!")


if __name__ == "__main__":
    main()
