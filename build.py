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
    BASE_URL,
    DIST_DIR,
    RSS_URL,
    JapaneseText,
    EnglishText,
    JSTDateTime,
    AudioURL,
    TranslationSuccess,
    TranslationFailure,
)
from utils import (
    parse_date,
    clean_json_text,
    sanitize_audio_url,
    get_api_key,
    read_from_env_file,
)
from history import load_history, save_history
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
    "BASE_URL",
    "DIST_DIR",
    "RSS_URL",
    "parse_date",
    "clean_json_text",
    "sanitize_audio_url",
    "get_api_key",
    "read_from_env_file",
    "load_history",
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

    # 2. Fetch RSS XML
    print(f"Fetching RSS from {RSS_URL}...")
    try:
        req = urllib.request.Request(RSS_URL, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as response:
            xml_data = response.read()
    except Exception as e:
        print(f"Failed to fetch RSS: {e}")
        return

    # 3. Parse XML for first 5 episodes
    episodes_metadata = parse_xml_to_episodes_metadata(xml_data, limit=5)
    if not episodes_metadata:
        print("No metadata parsed from feed.")
        return

    # We will build a set of titles that are processed to log them cleanly
    api_key = get_api_key()
    has_changes = False

    # 4. Self-Healing scan loop
    for title, pub_date_str, audio_url in episodes_metadata:
        parsed_date = parse_date(pub_date_str)

        # Check if the title is already in history and is fully translated
        existing_index = next(
            (i for i, ep in enumerate(history) if ep.japanese_title == title), -1
        )

        needs_translation = (existing_index == -1) or history[existing_index].is_mock

        if needs_translation:
            print(f"Attempting to translate/heal episode: {title}")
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
                    )
                case unreachable:
                    assert_never(unreachable)

            if existing_index != -1:
                # Heal/replace the existing mock entry
                history[existing_index] = new_episode
                print(
                    f"Successfully healed existing mock episode using {new_episode.translation_model}: {title}"
                )
            else:
                # Prepend new episode
                history.append(new_episode)
                print(
                    f"Added new episode using {new_episode.translation_model}: {title}"
                )

            has_changes = True
        else:
            existing_ep = history[existing_index]
            model_used = existing_ep.translation_model
            # Self-heal metadata timezones or audio URLs if generator configurations updated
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
                print(f"Self-healed timezone/metadata for: {title} -> {parsed_date}")
            else:
                print(f"Episode already translated (using {model_used}): {title}")

    # 5. Persist database if any additions or heals occurred
    if has_changes:
        save_history(history)
        # Reload history to ensure it is sorted and truncated correctly
        history = load_history()

    # 6. Build static outputs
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
                title="Nihongo con Teppei Podcast Tracker",
                description="Daily Japanese learning chunks, kana ruby, romaji, and translations from the latest Nihongo con Teppei podcast titles.",
                og_url=f"{BASE_URL}/",
            )
        )

    print("Generating individual episode pages...")
    for ep in history:
        date_formatted = ep.published_at[:10]
        if date_formatted:
            back_link_html = """            <div class="back-link-container">
              <a href="index.html" class="back-link">← Back to Dashboard</a>
            </div>"""
            card_html = format_episode_card(ep)

            # Dynamic social media preview metadata (Telegram, Discord, Twitter/X, etc.)
            jp_title = ep.japanese_title
            en_trans = ep.english_translation
            page_title = f"Nihongo con Teppei Tracker • {jp_title}"
            page_desc = f"English Translation: {en_trans}"
            og_page_url = f"{BASE_URL}/{date_formatted}.html"

            single_page_content = render_html_content(
                f"{back_link_html}\n{card_html}",
                title=page_title,
                description=page_desc,
                og_url=og_page_url,
            )
            page_path = os.path.join(DIST_DIR, f"{date_formatted}.html")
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
