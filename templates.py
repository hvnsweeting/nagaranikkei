import urllib.parse
import html
from models import Chunk, Episode, PODCAST_SOURCES, get_source
from utils import episode_page_slug, sanitize_audio_url
from furigana import (
    chunk_reading_kana,
    format_ruby_html,
    split_title_with_chunks,
)

_NON_TAPPABLE_PUNCT = frozenset("、。！？「」『』【】・〜―…,.!?:; \t\u3000[]()（）")


def _is_tappable_chunk(surface: str, chunk: Chunk) -> bool:
    """Return True when a matched title chunk carries meaningful content to look up."""
    if not surface or not chunk.meaning.strip():
        return False
    if all(ch in _NON_TAPPABLE_PUNCT for ch in surface):
        return False
    return True


def format_interactive_title_html(ep: Episode) -> str:
    """Render an episode's Japanese title with kana <ruby> over kanji and tappable word spans."""
    slug = episode_page_slug(ep)
    post_url = f"{slug}.html" if slug else ""
    escaped_post_url = html.escape(post_url)
    escaped_ep_title = html.escape(ep.japanese_title)
    parts: list[str] = []

    for segment_text, chunk in split_title_with_chunks(ep.japanese_title, ep.chunks):
        if chunk is None or not _is_tappable_chunk(segment_text, chunk):
            parts.append(html.escape(segment_text))
            continue

        kana = chunk_reading_kana(chunk)
        ruby_html = format_ruby_html(segment_text, kana, from_romaji=not chunk.kana)
        escaped_jp = html.escape(chunk.japanese)
        escaped_kana = html.escape(kana)
        escaped_ro = html.escape(chunk.romaji)
        escaped_en = html.escape(chunk.meaning)
        parts.append(
            f'<span class="w" role="button" tabindex="0"'
            f' data-jp="{escaped_jp}" data-kana="{escaped_kana}"'
            f' data-ro="{escaped_ro}" data-en="{escaped_en}"'
            f' data-url="{escaped_post_url}" data-title="{escaped_ep_title}">'
            f"{ruby_html}</span>"
        )

    return "".join(parts)


def format_chunk_html(c: Chunk, slug: str, ep_title: str) -> str:
    """Pure formatter that transforms a vocabulary chunk to HTML list items with ruby and save buttons."""
    jp_encoded = urllib.parse.quote_plus(c.japanese)
    jp = c.japanese
    ro = c.romaji
    en = c.meaning
    kana = chunk_reading_kana(c)
    ruby_html = format_ruby_html(jp, kana, from_romaji=not c.kana)

    # HTML attributes escaping
    escaped_jp = html.escape(jp)
    escaped_kana = html.escape(kana)
    escaped_ro = html.escape(ro)
    escaped_en = html.escape(en)
    post_url = f"{slug}.html" if slug else ""
    escaped_post_url = html.escape(post_url)
    escaped_ep_title = html.escape(ep_title)

    return f"""              <div class="chunk">
                <dt>
                  <a href="https://jisho.org/search/{jp_encoded}" target="_blank" rel="noopener noreferrer" class="chunk-jp-link">
                    <span class="chunk-jp">{ruby_html}</span>
                  </a>
                  <span class="chunk-ro">{escaped_ro}</span>
                </dt>
                <dd class="chunk-en">{escaped_en}</dd>
                <div>
                  <button class="save-word-btn" onclick="toggleSaveWord(this)" data-jp="{escaped_jp}" data-kana="{escaped_kana}" data-ro="{escaped_ro}" data-en="{escaped_en}" data-url="{escaped_post_url}" data-title="{escaped_ep_title}" title="Save to learning list" aria-label="Save to learning list">
                    ☆
                  </button>
                </div>
              </div>"""


def format_episode_card(ep: Episode) -> str:
    """Pure formatter that transforms an Episode card structure to beautiful dynamic HTML."""
    date_formatted = ep.published_at[:10]
    slug = episode_page_slug(ep)
    permalink_href = f"{slug}.html" if slug else "index.html"
    ep_title = ep.japanese_title
    source = get_source(ep.source)

    chunks_list = ep.chunks
    chunks_html = ""
    if chunks_list:
        chunks_html = "\n".join(
            format_chunk_html(c, slug, ep_title) for c in chunks_list
        )
        chunks_container = f"""            <dl class="chunks-container collapsed">
{chunks_html}
            </dl>"""
    else:
        chunks_container = ""

    audio_url = sanitize_audio_url(ep.audio_url, fallback_url=source.site_url)

    is_mock = ep.is_mock
    title_class = "english-title translation-pending" if is_mock else "english-title"
    interactive_title = format_interactive_title_html(ep)

    num_chunks = len(chunks_list)
    toggle_btn = ""
    if num_chunks > 0:
        toggle_btn = f"""            <button onclick="toggleChunks(this)" data-count="{num_chunks}" class="toggle-chunks-btn" aria-expanded="false">
              📖 Show Vocabulary Chunks ({num_chunks})
            </button>"""

    return f"""          <div class="episode-card" data-source="{html.escape(ep.source.value)}">
            <div class="card-meta">
              <span class="date">{html.escape(date_formatted)}</span>
              <span class="source-badge source-{html.escape(ep.source.value)}">{html.escape(source.name)}</span>
              <a href="{html.escape(audio_url)}" target="_blank" rel="noopener noreferrer" class="podcast-link">
                Podcast Link
              </a>
              <span class="meta-divider">•</span>
              <a href="{html.escape(permalink_href)}" class="permalink">
                Permalink
              </a>
            </div>
            <h2 class="japanese-title">
              {interactive_title}
              <button onclick="speakTitle(this)" data-title="{html.escape(ep.japanese_title)}" class="listen-badge" title="Read title aloud">
                🔊
              </button>
            </h2>
            <p class="{title_class}">{html.escape(ep.english_translation)}</p>
{toggle_btn}
{chunks_container}
          </div>"""


def _format_source_filter_bar() -> str:
    """Build the source filter bar HTML for the main dashboard."""
    source_buttons = "\n".join(
        f'        <button type="button" class="source-filter-btn" data-source="{html.escape(source.id.value)}" aria-pressed="false">{html.escape(source.name)}</button>'
        for source in PODCAST_SOURCES
    )
    return f"""      <div id="source-filter-bar" class="source-filter-bar" role="group" aria-label="Filter episodes by podcast source">
        <button type="button" class="source-filter-btn active" data-source="all" aria-pressed="true">All</button>
{source_buttons}
      </div>"""


def render_html_content(
    cards_html: str,
    title: str = "ながら日経 Podcast Tracker",
    description: str = "Daily Japanese learning chunks, kana ruby, romaji, and translations from ながら日経 and Nihongo con Teppei podcast titles.",
    og_url: str = "https://hvnsweeting.github.io/nagaranikkei/",
    show_source_filters: bool = True,
) -> str:
    """Pure formatter that produces the full-page static index.html dashboard template."""
    source_filter_bar_html = (
        f"\n{_format_source_filter_bar()}\n" if show_source_filters else "\n"
    )
    filter_empty_state_html = (
        '\n        <div id="filter-empty-state" class="empty-state" hidden><p>No episodes for this source yet.</p></div>'
        if show_source_filters
        else ""
    )
    return f"""<!DOCTYPE html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>{html.escape(title)}</title>
    <meta name="description" content="{html.escape(description)}" />

    <!-- Open Graph / Facebook -->
    <meta property="og:type" content="website" />
    <meta property="og:url" content="{html.escape(og_url)}" />
    <meta property="og:title" content="{html.escape(title)}" />
    <meta property="og:description" content="{html.escape(description)}" />

    <!-- Twitter -->
    <meta property="twitter:card" content="summary" />
    <meta property="twitter:url" content="{html.escape(og_url)}" />
    <meta property="twitter:title" content="{html.escape(title)}" />
    <meta property="twitter:description" content="{html.escape(description)}" />
    <style>
      @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600&family=Noto+Sans+JP:wght@400;600&display=swap');

      :root {{
        --bg-color: #0f172a;
        --card-bg: #1e293b;
        --popup-bg: #243247;
        --text-main: #f8fafc;
        --text-muted: #94a3b8;
        --accent: #38bdf8;
        --accent-glow: rgba(56, 189, 248, 0.2);
        --border-color: #334155;
      }}
      body {{
        background-color: var(--bg-color);
        color: var(--text-main);
        font-family: 'Inter', 'Hiragino Kaku Gothic ProN', 'Yu Gothic', 'Noto Sans CJK JP', 'Noto Sans JP', system-ui, -apple-system, sans-serif;
        margin: 0;
        padding: 0;
        line-height: 1.6;
        -webkit-font-smoothing: antialiased;
      }}
      .top-bar {{
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 12px;
        flex-wrap: wrap;
        margin-bottom: 40px;
        padding-bottom: 20px;
        border-bottom: 1px solid var(--border-color);
      }}
      .top-bar-actions {{
        display: flex;
        align-items: center;
        gap: 10px;
      }}
      .logo-link {{
        text-decoration: none;
        color: var(--text-main);
        font-weight: 600;
        font-size: 1.2rem;
        transition: color 0.2s ease;
      }}
      .logo-link:hover {{
        color: var(--accent);
      }}
      .furigana-toggle-btn {{
        background: var(--card-bg);
        border: 1px solid var(--border-color);
        color: var(--text-muted);
        font-size: 0.85rem;
        padding: 8px 12px;
        border-radius: 8px;
        cursor: pointer;
        font-family: inherit;
        font-weight: 600;
        transition: background-color 0.2s ease, border-color 0.2s ease, color 0.2s ease;
      }}
      .furigana-toggle-btn.active {{
        border-color: var(--accent);
        background: var(--accent-glow);
        color: var(--accent);
      }}
      .furigana-toggle-btn:hover {{
        border-color: var(--accent);
        color: var(--text-main);
      }}
      .saved-words-btn {{
        background: var(--card-bg);
        border: 1px solid var(--border-color);
        color: var(--text-main);
        font-size: 0.9rem;
        padding: 8px 16px;
        border-radius: 8px;
        cursor: pointer;
        text-decoration: none;
        font-weight: 600;
        display: inline-flex;
        align-items: center;
        gap: 8px;
        transition: background-color 0.2s ease, border-color 0.2s ease, transform 0.2s ease;
      }}
      .saved-words-btn:hover {{
        background: rgba(255, 255, 255, 0.05);
        border-color: var(--accent);
        transform: scale(1.02);
      }}
      .saved-words-btn .badge {{
        background: var(--accent);
        color: var(--bg-color);
        font-size: 0.75rem;
        padding: 2px 8px;
        border-radius: 9999px;
        font-weight: bold;
      }}
      .container {{
        max-width: 800px;
        margin: 0 auto;
        padding: 40px 20px;
      }}
      header {{
        text-align: center;
        margin-bottom: 50px;
      }}
      h1 {{
        font-size: 2.5rem;
        margin: 0;
        background: linear-gradient(135deg, #38bdf8, #818cf8);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
      }}
      p.subtitle {{
        color: var(--text-muted);
        font-size: 1.1rem;
      }}
      .episode-card {{
        background: var(--card-bg);
        border: 1px solid var(--border-color);
        border-radius: 16px;
        padding: 30px;
        margin-bottom: 30px;
        box-shadow: 0 10px 30px rgba(0,0,0,0.2);
      }}
      .card-meta {{
        display: flex;
        align-items: center;
        flex-wrap: wrap;
        gap: 12px;
        margin-bottom: 10px;
      }}
      .date {{
        font-size: 0.9rem;
        color: var(--accent);
        text-transform: uppercase;
        letter-spacing: 1px;
        display: inline-block;
      }}
      .source-badge {{
        font-size: 0.75rem;
        font-weight: 600;
        padding: 2px 10px;
        border-radius: 9999px;
        border: 1px solid transparent;
        line-height: 1.4;
      }}
      .source-nagaranikkei {{
        color: #38bdf8;
        background: rgba(56, 189, 248, 0.12);
        border-color: rgba(56, 189, 248, 0.35);
      }}
      .source-teppei {{
        color: #34d399;
        background: rgba(52, 211, 153, 0.12);
        border-color: rgba(52, 211, 153, 0.35);
      }}
      .source-filter-bar {{
        display: flex;
        justify-content: center;
        align-items: center;
        gap: 10px;
        flex-wrap: wrap;
        margin-bottom: 30px;
      }}
      .source-filter-btn {{
        background: var(--card-bg);
        border: 1px solid var(--border-color);
        color: var(--text-muted);
        font-size: 0.9rem;
        padding: 8px 16px;
        border-radius: 9999px;
        cursor: pointer;
        font-family: inherit;
        font-weight: 600;
        transition: background-color 0.2s ease, border-color 0.2s ease, color 0.2s ease;
      }}
      .source-filter-btn:hover {{
        border-color: var(--accent);
        color: var(--text-main);
      }}
      .source-filter-btn.active {{
        border-color: var(--accent);
        background: var(--accent-glow);
        color: var(--accent);
      }}
      .podcast-link {{
        font-size: 0.85rem;
        color: var(--text-muted);
        text-decoration: none;
        display: inline-flex;
        align-items: center;
        transition: color 0.2s ease;
      }}
      .podcast-link:hover {{
        color: var(--accent);
        text-decoration: underline;
      }}
      .meta-divider {{
        color: var(--text-muted);
        opacity: 0.5;
        font-size: 0.85rem;
      }}
      .permalink {{
        font-size: 0.85rem;
        color: var(--text-muted);
        text-decoration: none;
        transition: color 0.2s ease;
      }}
      .permalink:hover {{
        color: var(--accent);
        text-decoration: underline;
      }}
      .back-link-container {{
        margin-bottom: 30px;
      }}
      .back-link {{
        color: var(--accent);
        text-decoration: none;
        font-weight: 600;
        display: inline-flex;
        align-items: center;
        gap: 6px;
        transition: transform 0.2s ease;
      }}
      .back-link:hover {{
        transform: translateX(-4px);
        text-decoration: underline;
      }}
      .toggle-chunks-btn {{
        background: transparent;
        border: 1px solid var(--border-color);
        color: var(--text-muted);
        font-size: 0.85rem;
        padding: 6px 16px;
        border-radius: 8px;
        cursor: pointer;
        font-family: inherit;
        font-weight: 600;
        display: inline-flex;
        align-items: center;
        gap: 6px;
        transition: background-color 0.2s ease, border-color 0.2s ease, color 0.2s ease;
        margin-top: 10px;
      }}
      .toggle-chunks-btn:hover {{
        background: rgba(255, 255, 255, 0.03);
        border-color: var(--accent);
        color: var(--accent);
      }}
      .chunks-container.collapsed {{
        display: none;
      }}
      .japanese-title {{
        font-size: 1.5rem;
        margin: 0 0 10px 0;
        font-weight: 600;
        letter-spacing: 0.5px;
        line-height: 2.15;
      }}
      .w {{
        cursor: pointer;
        border-radius: 5px;
        padding: 1px 2px;
        transition: background-color 0.12s ease;
        touch-action: manipulation;
        -webkit-tap-highlight-color: transparent;
      }}
      .w:hover {{
        background-color: var(--accent-glow);
      }}
      .w.active {{
        background-color: var(--accent-glow);
        outline: 1px solid var(--accent);
      }}
      .w.saved {{
        border-bottom: 2px solid #eab308;
      }}
      rt {{
        font-size: 0.5em;
        color: var(--accent);
        font-weight: 400;
        user-select: none;
      }}
      body.no-furigana rt {{
        display: none;
      }}
      body.no-furigana #dict-popup rt {{
        display: revert;
      }}
      .english-title {{
        font-size: 1.1rem;
        color: var(--text-muted);
        margin: 0 0 25px 0;
        font-style: italic;
      }}
      .english-title.translation-pending {{
        color: #f59e0b;
        opacity: 0.8;
      }}
      .chunks-container {{
        display: flex;
        flex-direction: column;
        background: rgba(255, 255, 255, 0.01);
        border: 1px solid var(--border-color);
        border-radius: 12px;
        overflow: hidden;
        margin-top: 15px;
        margin-bottom: 0;
        padding: 0;
      }}
      .chunk {{
        display: grid;
        grid-template-columns: 220px 1fr auto;
        align-items: center;
        gap: 20px;
        padding: 16px 20px;
        border-bottom: 1px solid var(--border-color);
        margin: 0;
        transition: background-color 0.2s ease;
        cursor: default;
      }}
      .save-word-btn {{
        background: transparent;
        border: none;
        color: var(--text-muted);
        cursor: pointer;
        font-size: 1.25rem;
        padding: 4px;
        transition: color 0.2s ease, transform 0.2s ease;
        line-height: 1;
      }}
      .save-word-btn:hover {{
        color: #eab308;
        transform: scale(1.2);
      }}
      .save-word-btn.saved {{
        color: #eab308;
      }}
      .chunk:last-child {{
        border-bottom: none;
      }}
      .chunk:hover {{
        background-color: rgba(255, 255, 255, 0.03);
      }}
      .chunk dt, .chunk dd {{
        margin: 0;
        padding: 0;
      }}
      .chunk dt {{
        display: flex;
        flex-direction: column;
        gap: 4px;
      }}
      .chunk-jp-link {{
        text-decoration: none;
        color: #fff;
        transition: color 0.2s ease;
      }}
      .chunk-jp-link:hover {{
        color: var(--accent);
        text-decoration: underline;
      }}
      .chunk-jp {{
        font-size: 1.25rem;
        font-weight: 600;
        color: inherit;
        line-height: 1.9;
      }}
      .chunk-ro {{
        font-size: 0.85rem;
        color: var(--accent);
        letter-spacing: 0.5px;
      }}
      .chunk-en {{
        font-size: 1rem;
        color: var(--text-main);
        line-height: 1.5;
      }}
      .listen-badge {{
        display: inline-flex;
        align-items: center;
        gap: 6px;
        background: var(--accent-glow);
        border: 1px solid var(--accent);
        color: var(--accent);
        font-size: 0.85rem;
        padding: 4px 12px;
        border-radius: 9999px;
        margin-left: 12px;
        text-decoration: none;
        vertical-align: middle;
        font-weight: 500;
        cursor: pointer;
        font-family: inherit;
        transition: background-color 0.2s ease, transform 0.2s ease;
      }}
      .listen-badge:hover {{
        background: var(--accent);
        color: var(--bg-color);
        transform: scale(1.05);
      }}
      .listen-badge:disabled {{
        opacity: 0.7;
        cursor: not-allowed;
      }}
      .dict-popup {{
        box-sizing: border-box;
        position: absolute;
        z-index: 100;
        width: 330px;
        max-width: calc(100vw - 24px);
        background: var(--popup-bg);
        border: 1px solid var(--accent);
        border-radius: 12px;
        padding: 16px;
        box-shadow: 0 14px 36px rgba(0, 0, 0, 0.55);
      }}
      .dict-popup[hidden] {{
        display: none;
      }}
      .dict-popup.sheet {{
        position: fixed;
        left: 10px;
        right: 10px;
        bottom: 12px;
        top: auto;
        width: auto;
        max-width: none;
        max-height: 55vh;
        overflow-y: auto;
      }}
      .dict-head {{
        display: flex;
        align-items: baseline;
        gap: 10px;
        flex-wrap: wrap;
      }}
      .dict-hw {{
        font-size: 1.45rem;
        font-weight: 600;
        line-height: 1.8;
      }}
      .dict-kana {{
        font-size: 0.95rem;
        color: var(--accent);
      }}
      .dict-ro {{
        font-size: 0.85rem;
        color: var(--text-muted);
        margin-top: 2px;
      }}
      .dict-en {{
        font-size: 1rem;
        color: var(--text-main);
        margin: 10px 0 14px;
        line-height: 1.5;
      }}
      .dict-foot {{
        display: flex;
        align-items: center;
        gap: 8px;
        flex-wrap: wrap;
      }}
      .dict-btn {{
        background: var(--card-bg);
        border: 1px solid var(--border-color);
        color: var(--text-main);
        border-radius: 8px;
        padding: 6px 10px;
        font-size: 0.85rem;
        font-family: inherit;
        cursor: pointer;
        text-decoration: none;
        display: inline-flex;
        align-items: center;
        gap: 4px;
      }}
      .dict-btn:hover {{
        border-color: var(--accent);
        color: var(--accent);
      }}
      .dict-btn.saved {{
        border-color: #eab308;
        color: #eab308;
      }}
      .empty-state {{
        text-align: center;
        padding: 50px;
        color: var(--text-muted);
        border: 1px dashed var(--border-color);
        border-radius: 16px;
      }}
      .empty-state[hidden] {{
        display: none;
      }}
      .rss-info {{
        text-align: center;
        margin-top: 40px;
        padding: 20px;
        background: rgba(255,255,255,0.02);
        border: 1px solid var(--border-color);
        border-radius: 12px;
      }}
      .rss-link {{
        color: var(--accent);
        font-weight: 600;
        text-decoration: none;
      }}
      .rss-link:hover {{
        text-decoration: underline;
      }}
      .pagination-container {{
        display: flex;
        align-items: center;
        justify-content: center;
        gap: 20px;
        margin-top: 40px;
        margin-bottom: 20px;
      }}
      .page-btn {{
        background: var(--card-bg);
        border: 1px solid var(--border-color);
        color: var(--text-main);
        padding: 10px 20px;
        border-radius: 8px;
        cursor: pointer;
        font-weight: 600;
        transition: background-color 0.2s ease, border-color 0.2s ease;
      }}
      .page-btn:hover:not(:disabled) {{
        background: rgba(255, 255, 255, 0.05);
        border-color: var(--accent);
      }}
      .page-btn:disabled {{
        opacity: 0.5;
        cursor: not-allowed;
      }}
      .page-info {{
        font-size: 1rem;
        color: var(--text-muted);
        font-weight: 500;
      }}
      @media (max-width: 600px) {{
        .chunk {{
          grid-template-columns: 1fr;
          gap: 8px;
          padding: 14px 16px;
        }}
        .listen-badge {{
          margin-left: 0;
          margin-top: 8px;
          display: inline-flex;
        }}
      }}
    </style>
  </head>
  <body>
    <div class="container">
      <div class="top-bar">
        <a href="index.html" class="logo-link">
          ながら日経 Tracker
        </a>
        <div class="top-bar-actions">
          <button id="furigana-toggle-btn" class="furigana-toggle-btn active" type="button" aria-pressed="true" title="Toggle kana ruby over kanji">
            あ Furigana
          </button>
          <a href="learning-words.html" class="saved-words-btn">
            ⭐ Saved Words <span class="badge" id="saved-words-count">0</span>
          </a>
        </div>
      </div>

      <header style="text-align: center; margin-bottom: 50px;">
        <p class="subtitle">Daily Japanese learning through podcast titles — tap any word for dictionary</p>
      </header>
{source_filter_bar_html}      <main>
        {cards_html}{filter_empty_state_html}
      </main>

      <div class="pagination-container" id="pagination-controls">
        <button id="prev-btn" class="page-btn">Previous</button>
        <span id="page-info" class="page-info">Page 1 of 1</span>
        <button id="next-btn" class="page-btn">Next</button>
      </div>

      <footer class="rss-info">
        <p>💡 Want to learn inside your favorite RSS reader? Subscribe to our custom vocabulary feed:</p>
        <p>🔗 <a class="rss-link" href="rss.xml" target="_blank">Subscribe to rss.xml Feed</a></p>
      </footer>
    </div>

    <div id="dict-popup" class="dict-popup" role="dialog" aria-label="Word dictionary" hidden></div>

    <script>
      function readSavedWords() {{
        try {{
          const parsed = JSON.parse(localStorage.getItem('learning_words') || '[]');
          if (!Array.isArray(parsed)) return [];
          return parsed.filter(item => item && typeof item === 'object' && typeof item.japanese === 'string');
        }} catch (_err) {{
          return [];
        }}
      }}

      function writeSavedWords(words) {{
        try {{
          localStorage.setItem('learning_words', JSON.stringify(words));
          return true;
        }} catch (_err) {{
          return false;
        }}
      }}

      function speakJapaneseText(text, btn) {{
        if (!('speechSynthesis' in window)) {{
          alert('Text-to-speech is not supported in this browser.');
          return;
        }}
        window.speechSynthesis.cancel();
        const utterance = new SpeechSynthesisUtterance(text);
        const voices = window.speechSynthesis.getVoices();
        const jaVoice = voices.find(voice => voice.lang.startsWith('ja'));
        if (jaVoice) {{
          utterance.voice = jaVoice;
        }}
        utterance.lang = 'ja-JP';

        if (!btn) {{
          window.speechSynthesis.speak(utterance);
          return;
        }}
        const originalText = btn.textContent;
        btn.textContent = '🔊 Speaking...';
        btn.disabled = true;

        const restore = () => {{
          btn.textContent = originalText;
          btn.disabled = false;
        }};
        utterance.onend = restore;
        utterance.onerror = restore;

        window.speechSynthesis.speak(utterance);
      }}

      function speakTitle(btn) {{
        const text = btn.getAttribute('data-title') || '';
        speakJapaneseText(text, btn);
      }}

      function toggleChunks(btn) {{
        const card = btn.closest('.episode-card');
        const container = card.querySelector('.chunks-container');
        if (container) {{
          const isCollapsed = container.classList.toggle('collapsed');
          btn.setAttribute('aria-expanded', String(!isCollapsed));
          const count = btn.getAttribute('data-count');
          btn.textContent = isCollapsed ? `📖 Show Vocabulary Chunks (${{count}})` : `📘 Hide Vocabulary Chunks`;
        }}
      }}

      function toggleWordInStorage(wordData) {{
        const saved = readSavedWords();
        const index = saved.findIndex(item => item.japanese === wordData.japanese);
        let isNowSaved = false;

        if (index > -1) {{
          saved.splice(index, 1);
          isNowSaved = false;
        }} else {{
          saved.push({{
            japanese: wordData.japanese,
            kana: wordData.kana || '',
            romaji: wordData.romaji || '',
            meaning: wordData.meaning || '',
            post_url: wordData.post_url || '',
            post_title: wordData.post_title || '',
            saved_at: new Date().toISOString()
          }});
          isNowSaved = true;
        }}

        if (!writeSavedWords(saved)) {{
          syncSavedWordButtons();
          return null;
        }}
        syncSavedWordButtons();
        return isNowSaved;
      }}

      function toggleSaveWord(btn) {{
        toggleWordInStorage({{
          japanese: btn.getAttribute('data-jp') || '',
          kana: btn.getAttribute('data-kana') || '',
          romaji: btn.getAttribute('data-ro') || '',
          meaning: btn.getAttribute('data-en') || '',
          post_url: btn.getAttribute('data-url') || '',
          post_title: btn.getAttribute('data-title') || ''
        }});
      }}

      function syncSavedWordButtons() {{
        const saved = readSavedWords();
        const savedJps = new Set(saved.map(item => item.japanese));

        document.querySelectorAll('.save-word-btn').forEach(btn => {{
          const jp = btn.getAttribute('data-jp');
          if (savedJps.has(jp)) {{
            btn.classList.add('saved');
            btn.textContent = '★';
            btn.title = 'Saved';
          }} else {{
            btn.classList.remove('saved');
            btn.textContent = '☆';
            btn.title = 'Save to learning list';
          }}
        }});

        document.querySelectorAll('.w').forEach(span => {{
          const jp = span.getAttribute('data-jp');
          span.classList.toggle('saved', savedJps.has(jp));
        }});

        const badge = document.getElementById('saved-words-count');
        if (badge) {{
          badge.textContent = String(saved.length);
        }}
      }}

      function applyFuriganaPreference(show) {{
        document.body.classList.toggle('no-furigana', !show);
        const btn = document.getElementById('furigana-toggle-btn');
        if (btn) {{
          btn.classList.toggle('active', show);
          btn.setAttribute('aria-pressed', String(show));
        }}
      }}

      function initFuriganaToggle() {{
        let show = true;
        try {{
          const stored = localStorage.getItem('show_furigana');
          if (stored !== null) show = stored !== 'false';
        }} catch (_err) {{
          show = true;
        }}
        applyFuriganaPreference(show);

        const btn = document.getElementById('furigana-toggle-btn');
        if (btn) {{
          btn.addEventListener('click', () => {{
            const next = document.body.classList.contains('no-furigana');
            applyFuriganaPreference(next);
            try {{
              localStorage.setItem('show_furigana', String(next));
            }} catch (_err) {{}}
          }});
        }}
      }}

      // ---------- Yomu Yomu-style touch-to-dictionary popup ----------

      let activeWordSpan = null;

      function hideDictPopup() {{
        const popup = document.getElementById('dict-popup');
        if (activeWordSpan) {{
          activeWordSpan.classList.remove('active');
          activeWordSpan = null;
        }}
        if (!popup) return;
        popup.hidden = true;
        popup.classList.remove('sheet');
        popup.style.left = '';
        popup.style.top = '';
        popup.replaceChildren();
      }}

      function positionDictPopup(popup, anchor) {{
        if (!popup || popup.hidden) return;
        if (anchor && anchor.isConnected === false) {{
          hideDictPopup();
          return;
        }}
        const vw = document.documentElement.clientWidth;
        const vh = window.innerHeight;
        if (!Number.isFinite(vw) || !Number.isFinite(vh) || vw <= 600) {{
          popup.classList.add('sheet');
          popup.style.left = '';
          popup.style.top = '';
          return;
        }}
        if (!anchor || !anchor.getBoundingClientRect) {{
          hideDictPopup();
          return;
        }}
        popup.classList.remove('sheet');
        const rect = anchor.getBoundingClientRect();
        const margin = 8;
        const gap = 8;
        const pw = popup.offsetWidth;
        const ph = popup.offsetHeight;

        const maxLeft = Math.max(margin, vw - pw - margin);
        const centeredLeft = rect.left + rect.width / 2 - pw / 2;
        const left = Math.min(Math.max(centeredLeft, margin), maxLeft) + window.scrollX;

        const maxTop = Math.max(margin, vh - ph - margin);
        const spaceBelow = vh - rect.bottom - gap - margin;
        const spaceAbove = rect.top - gap - margin;
        const preferBelow = ph <= spaceBelow || spaceBelow >= spaceAbove;
        const rawTop = preferBelow ? rect.bottom + gap : rect.top - gap - ph;
        const top = Math.min(Math.max(rawTop, margin), maxTop) + window.scrollY;

        popup.style.left = `${{left}}px`;
        popup.style.top = `${{top}}px`;
      }}

      function appendSafeRubyClone(target, sourceSpan) {{
        for (const node of sourceSpan.childNodes) {{
          if (node.nodeType === Node.TEXT_NODE) {{
            target.append(document.createTextNode(node.textContent || ''));
          }} else if (node.nodeType === Node.ELEMENT_NODE && node.tagName === 'RUBY') {{
            const ruby = document.createElement('ruby');
            for (const child of node.childNodes) {{
              if (child.nodeType === Node.TEXT_NODE) {{
                ruby.append(document.createTextNode(child.textContent || ''));
              }} else if (child.nodeType === Node.ELEMENT_NODE && child.tagName === 'RT') {{
                const rt = document.createElement('rt');
                rt.textContent = child.textContent || '';
                ruby.append(rt);
              }}
            }}
            target.append(ruby);
          }}
        }}
      }}

      function openDictPopup(span) {{
        const popup = document.getElementById('dict-popup');
        if (!popup) return;
        if (!popup.hidden && activeWordSpan === span) {{
          hideDictPopup();
          return;
        }}
        if (activeWordSpan) {{
          activeWordSpan.classList.remove('active');
        }}
        activeWordSpan = span;
        activeWordSpan.classList.add('active');

        const jp = span.getAttribute('data-jp') || '';
        const kana = span.getAttribute('data-kana') || '';
        const ro = span.getAttribute('data-ro') || '';
        const en = span.getAttribute('data-en') || '';
        const url = span.getAttribute('data-url') || '';
        const title = span.getAttribute('data-title') || '';

        popup.replaceChildren();

        const head = document.createElement('div');
        head.className = 'dict-head';
        const hw = document.createElement('span');
        hw.className = 'dict-hw';
        appendSafeRubyClone(hw, span);
        head.append(hw);
        if (kana && kana !== jp) {{
          const kanaEl = document.createElement('span');
          kanaEl.className = 'dict-kana';
          kanaEl.textContent = kana;
          head.append(kanaEl);
        }}
        popup.append(head);

        if (ro) {{
          const roEl = document.createElement('div');
          roEl.className = 'dict-ro';
          roEl.textContent = ro;
          popup.append(roEl);
        }}

        const enEl = document.createElement('div');
        enEl.className = 'dict-en';
        enEl.textContent = en;
        popup.append(enEl);

        const foot = document.createElement('div');
        foot.className = 'dict-foot';

        const listenBtn = document.createElement('button');
        listenBtn.type = 'button';
        listenBtn.className = 'dict-btn';
        listenBtn.textContent = '🔊 Listen';
        listenBtn.addEventListener('click', () => speakJapaneseText(jp, listenBtn));
        foot.append(listenBtn);

        const saveBtn = document.createElement('button');
        saveBtn.type = 'button';
        saveBtn.className = 'dict-btn';
        const refreshSaveBtn = (saved) => {{
          saveBtn.classList.toggle('saved', saved);
          saveBtn.textContent = saved ? '★ Saved' : '☆ Save';
        }};
        refreshSaveBtn(readSavedWords().some(item => item.japanese === jp));
        saveBtn.addEventListener('click', () => {{
          const isNowSaved = toggleWordInStorage({{
            japanese: jp,
            kana: kana,
            romaji: ro,
            meaning: en,
            post_url: url,
            post_title: title
          }});
          if (isNowSaved !== null) {{
            refreshSaveBtn(isNowSaved);
          }}
        }});
        foot.append(saveBtn);

        const jisho = document.createElement('a');
        jisho.className = 'dict-btn';
        jisho.href = `https://jisho.org/search/${{encodeURIComponent(jp)}}`;
        jisho.target = '_blank';
        jisho.rel = 'noopener noreferrer';
        jisho.textContent = 'Jisho ↗';
        foot.append(jisho);

        const closeBtn = document.createElement('button');
        closeBtn.type = 'button';
        closeBtn.className = 'dict-btn';
        closeBtn.textContent = 'Close';
        closeBtn.addEventListener('click', hideDictPopup);
        foot.append(closeBtn);

        popup.append(foot);
        popup.hidden = false;
        positionDictPopup(popup, span);
      }}

      document.addEventListener('click', (event) => {{
        const popup = document.getElementById('dict-popup');
        const wordSpan = event.target.closest('.w');
        if (wordSpan) {{
          event.stopPropagation();
          openDictPopup(wordSpan);
          return;
        }}
        if (popup && !popup.contains(event.target)) {{
          hideDictPopup();
        }}
      }});

      document.addEventListener('keydown', (event) => {{
        if (event.key === 'Escape') {{
          hideDictPopup();
          return;
        }}
        if ((event.key === 'Enter' || event.key === ' ') && event.target && event.target.classList && event.target.classList.contains('w')) {{
          event.preventDefault();
          openDictPopup(event.target);
        }}
      }});

      window.addEventListener('resize', () => {{
        const popup = document.getElementById('dict-popup');
        if (popup && !popup.hidden) {{
          positionDictPopup(popup, activeWordSpan);
        }}
      }});

      document.addEventListener('DOMContentLoaded', () => {{
        initFuriganaToggle();
        const episodesPerPage = 5;
        let currentPage = 1;
        let activeSource = 'all';
        const cards = Array.from(document.querySelectorAll('.episode-card'));
        const controls = document.getElementById('pagination-controls');
        const filterButtons = Array.from(document.querySelectorAll('.source-filter-btn'));
        const filterEmptyState = document.getElementById('filter-empty-state');
        const pageInfo = document.getElementById('page-info');
        const prevBtn = document.getElementById('prev-btn');
        const nextBtn = document.getElementById('next-btn');

        filterButtons.forEach(btn => {{
          btn.addEventListener('click', () => {{
            activeSource = btn.getAttribute('data-source') || 'all';
            filterButtons.forEach(other => {{
              const isSelected = other === btn;
              other.classList.toggle('active', isSelected);
              other.setAttribute('aria-pressed', String(isSelected));
            }});
            if (cards.length > 0) {{
              showPage(1, false);
            }}
          }});
        }});

        if (cards.length === 0) {{
          if (controls) controls.style.display = 'none';
          syncSavedWordButtons();
          return;
        }}

        function getMatchingCards() {{
          if (activeSource === 'all') return cards;
          return cards.filter(card => card.getAttribute('data-source') === activeSource);
        }}

        function showPage(page, shouldScroll = false) {{
          hideDictPopup();
          const matchingCards = getMatchingCards();
          const matchingSet = new Set(matchingCards);

          cards.forEach(card => {{
            if (!matchingSet.has(card)) {{
              card.style.display = 'none';
            }}
          }});

          if (matchingCards.length === 0) {{
            if (filterEmptyState) filterEmptyState.hidden = false;
            if (controls) controls.style.display = 'none';
            return;
          }}

          if (filterEmptyState) filterEmptyState.hidden = true;
          if (controls) controls.style.display = 'flex';

          const totalPages = Math.ceil(matchingCards.length / episodesPerPage);
          if (page < 1) page = 1;
          if (page > totalPages) page = totalPages;
          currentPage = page;

          const start = (currentPage - 1) * episodesPerPage;
          const end = start + episodesPerPage;

          matchingCards.forEach((card, index) => {{
            if (index >= start && index < end) {{
              card.style.display = 'block';
              card.style.opacity = '0';
              card.style.transition = 'none';
              requestAnimationFrame(() => {{
                card.style.transition = 'opacity 0.4s ease';
                card.style.opacity = '1';
              }});
            }} else {{
              card.style.display = 'none';
            }}
          }});

          if (pageInfo) pageInfo.textContent = `Page ${{currentPage}} of ${{totalPages}}`;
          if (prevBtn) prevBtn.disabled = (currentPage === 1);
          if (nextBtn) nextBtn.disabled = (currentPage === totalPages);
          if (shouldScroll) {{
            window.scrollTo({{ top: 0, behavior: 'smooth' }});
          }}
        }}

        if (prevBtn) prevBtn.addEventListener('click', () => showPage(currentPage - 1, true));
        if (nextBtn) nextBtn.addEventListener('click', () => showPage(currentPage + 1, true));

        showPage(1, false);
        syncSavedWordButtons();
      }});
    </script>
  </body>
</html>"""


def render_learning_words_html() -> str:
    """Pure formatter that produces the static learning-words.html saved vocabulary page."""
    return r"""<!DOCTYPE html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>My Learning Words - Tracker</title>
    <style>
      @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600&family=Noto+Sans+JP:wght@400;600&display=swap');

      :root {
        --bg-color: #0f172a;
        --card-bg: #1e293b;
        --popup-bg: #243247;
        --text-main: #f8fafc;
        --text-muted: #94a3b8;
        --accent: #38bdf8;
        --border-color: #334155;
        --accent-glow: rgba(56, 189, 248, 0.2);
      }
      body {
        background-color: var(--bg-color);
        color: var(--text-main);
        font-family: 'Inter', 'Hiragino Kaku Gothic ProN', 'Yu Gothic', 'Noto Sans CJK JP', 'Noto Sans JP', system-ui, -apple-system, sans-serif;
        margin: 0;
        padding: 0;
        line-height: 1.6;
        -webkit-font-smoothing: antialiased;
      }
      .container {
        max-width: 800px;
        margin: 0 auto;
        padding: 40px 20px;
      }
      .top-bar {
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 12px;
        margin-bottom: 40px;
        padding-bottom: 20px;
        border-bottom: 1px solid var(--border-color);
      }
      .back-btn {
        color: var(--accent);
        text-decoration: none;
        font-weight: 600;
        display: inline-flex;
        align-items: center;
        gap: 6px;
        transition: transform 0.2s ease;
      }
      .back-btn:hover {
        transform: translateX(-4px);
      }
      .furigana-toggle-btn {
        background: var(--card-bg);
        border: 1px solid var(--border-color);
        color: var(--text-muted);
        font-size: 0.85rem;
        padding: 8px 12px;
        border-radius: 8px;
        cursor: pointer;
        font-family: inherit;
        font-weight: 600;
        transition: background-color 0.2s ease, border-color 0.2s ease, color 0.2s ease;
      }
      .furigana-toggle-btn.active {
        border-color: var(--accent);
        background: var(--accent-glow);
        color: var(--accent);
      }
      .furigana-toggle-btn:hover {
        border-color: var(--accent);
        color: var(--text-main);
      }
      h1 {
        font-size: 2.2rem;
        margin: 0 0 10px 0;
        background: linear-gradient(135deg, #38bdf8, #818cf8);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
      }
      p.subtitle {
        color: var(--text-muted);
        margin: 0 0 30px 0;
      }
      .view-selector {
        display: flex;
        gap: 15px;
        margin-bottom: 30px;
      }
      .view-btn {
        background: var(--card-bg);
        border: 1px solid var(--border-color);
        color: var(--text-main);
        padding: 10px 20px;
        border-radius: 8px;
        cursor: pointer;
        font-family: inherit;
        font-weight: 600;
        transition: background-color 0.2s ease, border-color 0.2s ease;
      }
      .view-btn.active {
        border-color: var(--accent);
        background: var(--accent-glow);
        color: var(--accent);
      }
      .word-list-container, .flashcard-container {
        background: var(--card-bg);
        border: 1px solid var(--border-color);
        border-radius: 16px;
        padding: 30px;
        box-shadow: 0 10px 30px rgba(0,0,0,0.2);
      }
      .empty-state {
        text-align: center;
        padding: 50px 20px;
        color: var(--text-muted);
      }
      .vocab-table {
        width: 100%;
        border-collapse: collapse;
        text-align: left;
      }
      .vocab-table th, .vocab-table td {
        padding: 14px 16px;
        border-bottom: 1px solid var(--border-color);
      }
      .vocab-table th {
        color: var(--text-muted);
        font-weight: 600;
        font-size: 0.9rem;
        text-transform: uppercase;
        letter-spacing: 0.5px;
      }
      .vocab-table tr:last-child td {
        border-bottom: none;
      }
      .jp-word {
        font-size: 1.2rem;
        font-weight: 600;
        line-height: 1.95;
      }
      .w {
        cursor: pointer;
        border-radius: 5px;
        padding: 1px 3px;
        transition: background-color 0.12s ease;
        touch-action: manipulation;
        -webkit-tap-highlight-color: transparent;
      }
      .w:hover {
        background-color: var(--accent-glow);
      }
      .w.active {
        background-color: var(--accent-glow);
        outline: 1px solid var(--accent);
      }
      rt {
        font-size: 0.5em;
        color: var(--accent);
        font-weight: 400;
        user-select: none;
      }
      body.no-furigana rt {
        display: none;
      }
      body.no-furigana #dict-popup rt {
        display: revert;
      }
      .ro-word {
        color: var(--accent);
        font-size: 0.9rem;
      }
      .source-link {
        font-size: 0.8rem;
        color: var(--accent);
        text-decoration: none;
        background: var(--accent-glow);
        padding: 4px 8px;
        border-radius: 4px;
        max-width: 150px;
        display: inline-block;
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
      }
      .source-link:hover {
        text-decoration: underline;
      }
      .delete-btn {
        background: transparent;
        border: none;
        color: #ef4444;
        cursor: pointer;
        font-size: 1.1rem;
        padding: 4px;
        border-radius: 4px;
        transition: background-color 0.2s ease;
      }
      .delete-btn:hover {
        background-color: rgba(239, 68, 68, 0.1);
      }
      .flashcard-widget {
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        min-height: 250px;
        text-align: center;
        padding: 20px;
      }
      .card-face {
        font-size: 2.5rem;
        font-weight: 600;
        margin-bottom: 20px;
        line-height: 1.9;
      }
      .card-detail {
        margin-bottom: 30px;
        min-height: 80px;
      }
      .card-kana {
        font-size: 1.15rem;
        color: var(--accent);
        margin-bottom: 4px;
      }
      .card-ro {
        font-size: 1rem;
        color: var(--text-muted);
        margin-bottom: 8px;
      }
      .card-en {
        font-size: 1.3rem;
        color: var(--text-main);
      }
      .reveal-btn {
        background: var(--accent);
        border: none;
        color: var(--bg-color);
        padding: 12px 30px;
        font-weight: 600;
        border-radius: 8px;
        cursor: pointer;
        font-family: inherit;
        transition: transform 0.2s ease, opacity 0.2s ease;
      }
      .reveal-btn:hover {
        transform: scale(1.05);
      }
      .flashcard-nav {
        display: flex;
        gap: 20px;
        margin-top: 20px;
      }
      .nav-btn {
        background: transparent;
        border: 1px solid var(--border-color);
        color: var(--text-main);
        padding: 8px 20px;
        border-radius: 6px;
        cursor: pointer;
        font-family: inherit;
        font-weight: 600;
        transition: border-color 0.2s ease, color 0.2s ease;
      }
      .nav-btn:hover:not(:disabled) {
        border-color: var(--accent);
        color: var(--accent);
      }
      .nav-btn:disabled {
        opacity: 0.5;
        cursor: not-allowed;
      }
      .keyboard-legend {
        margin-top: 25px;
        font-size: 0.85rem;
        color: var(--text-muted);
        opacity: 0.85;
        border-top: 1px solid var(--border-color);
        padding-top: 15px;
        width: 100%;
        text-align: center;
      }
      .keyboard-legend code {
        background: rgba(255, 255, 255, 0.08);
        border: 1px solid var(--border-color);
        border-radius: 4px;
        padding: 2px 6px;
        font-family: monospace;
        color: var(--accent);
      }
      .dict-popup {
        box-sizing: border-box;
        position: absolute;
        z-index: 100;
        width: 330px;
        max-width: calc(100vw - 24px);
        background: var(--popup-bg);
        border: 1px solid var(--accent);
        border-radius: 12px;
        padding: 16px;
        box-shadow: 0 14px 36px rgba(0, 0, 0, 0.55);
      }
      .dict-popup[hidden] {
        display: none;
      }
      .dict-popup.sheet {
        position: fixed;
        left: 10px;
        right: 10px;
        bottom: 12px;
        top: auto;
        width: auto;
        max-width: none;
        max-height: 55vh;
        overflow-y: auto;
      }
      .dict-head {
        display: flex;
        align-items: baseline;
        gap: 10px;
        flex-wrap: wrap;
      }
      .dict-hw {
        font-size: 1.45rem;
        font-weight: 600;
        line-height: 1.8;
      }
      .dict-kana {
        font-size: 0.95rem;
        color: var(--accent);
      }
      .dict-ro {
        font-size: 0.85rem;
        color: var(--text-muted);
        margin-top: 2px;
      }
      .dict-en {
        font-size: 1rem;
        color: var(--text-main);
        margin: 10px 0 14px;
        line-height: 1.5;
      }
      .dict-foot {
        display: flex;
        align-items: center;
        gap: 8px;
        flex-wrap: wrap;
      }
      .dict-btn {
        background: var(--card-bg);
        border: 1px solid var(--border-color);
        color: var(--text-main);
        border-radius: 8px;
        padding: 6px 10px;
        font-size: 0.85rem;
        font-family: inherit;
        cursor: pointer;
        text-decoration: none;
        display: inline-flex;
        align-items: center;
        gap: 4px;
      }
      .dict-btn:hover {
        border-color: var(--accent);
        color: var(--accent);
      }
    </style>
  </head>
  <body>
    <div class="container">
      <div class="top-bar">
        <a href="index.html" class="back-btn">← Back to Tracker</a>
        <button id="furigana-toggle-btn" class="furigana-toggle-btn active" type="button" aria-pressed="true" title="Toggle kana ruby over kanji">
          あ Furigana
        </button>
      </div>

      <h1>My Saved Vocabulary</h1>
      <p class="subtitle">Review and practice your saved words — tap any word in the list for its dictionary card.</p>

      <div class="view-selector">
        <button id="list-view-btn" class="view-btn active" onclick="switchView('list')">📋 List View</button>
        <button id="flash-view-btn" class="view-btn" onclick="switchView('flash')">🎴 Flashcard Mode</button>
      </div>

      <div id="list-view" class="word-list-container"></div>

      <div id="flash-view" class="flashcard-container" style="display: none;"></div>
    </div>

    <div id="dict-popup" class="dict-popup" role="dialog" aria-label="Word dictionary" hidden></div>

    <script>
      let savedWords = [];
      let currentCardIndex = 0;
      let isRevealed = false;
      let activeWordSpan = null;

      const ITERATION_MARKS = new Set(['々', '〆', '〇']);
      const EDGE_PUNCT = new Set(Array.from('、。！？「」『』【】・〜―…,.!?:; \t\u3000[]'));
      const SILENT_SEPS = new Set(Array.from(' \t\u3000「」『』【】'));
      const MACRON_MAP = { 'ā': 'aa', 'â': 'aa', 'ī': 'ii', 'î': 'ii', 'ū': 'uu', 'û': 'uu', 'ē': 'ei', 'ê': 'ei', 'ō': 'ou', 'ô': 'ou' };
      const ROMAJI_TABLE = {
        kya:'きゃ', kyu:'きゅ', kyo:'きょ', sha:'しゃ', shu:'しゅ', sho:'しょ', she:'しぇ',
        sya:'しゃ', syu:'しゅ', syo:'しょ', cha:'ちゃ', chu:'ちゅ', cho:'ちょ', che:'ちぇ',
        tya:'ちゃ', tyu:'ちゅ', tyo:'ちょ', cya:'ちゃ', cyu:'ちゅ', cyo:'ちょ',
        nya:'にゃ', nyu:'にゅ', nyo:'にょ', hya:'ひゃ', hyu:'ひゅ', hyo:'ひょ',
        mya:'みゃ', myu:'みゅ', myo:'みょ', rya:'りゃ', ryu:'りゅ', ryo:'りょ',
        gya:'ぎゃ', gyu:'ぎゅ', gyo:'ぎょ', jya:'じゃ', jyu:'じゅ', jyo:'じょ',
        zya:'じゃ', zyu:'じゅ', zyo:'じょ', dya:'ぢゃ', dyu:'ぢゅ', dyo:'ぢょ',
        bya:'びゃ', byu:'びゅ', byo:'びょ', pya:'ぴゃ', pyu:'ぴゅ', pyo:'ぴょ',
        tsu:'つ', tsa:'つぁ', tsi:'つぃ', tse:'つぇ', tso:'つぉ', chi:'ち', shi:'し',
        thi:'てぃ', dhi:'でぃ', kwa:'くぁ', gwa:'ぐぁ', fya:'ふゃ', fyu:'ふゅ', fyo:'ふょ',
        ka:'か', ki:'き', ku:'く', ke:'け', ko:'こ', sa:'さ', si:'し', su:'す', se:'せ', so:'そ',
        ta:'た', ti:'ち', tu:'つ', te:'て', to:'と', na:'な', ni:'に', nu:'ぬ', ne:'ね', no:'の',
        ha:'は', hi:'ひ', hu:'ふ', fu:'ふ', he:'へ', ho:'ほ', ma:'ま', mi:'み', mu:'む', me:'め', mo:'も',
        ya:'や', yu:'ゆ', yo:'よ', ye:'いぇ', ra:'ら', ri:'り', ru:'る', re:'れ', ro:'ろ',
        wa:'わ', wi:'うぃ', we:'うぇ', wo:'を', ga:'が', gi:'ぎ', gu:'ぐ', ge:'げ', go:'ご',
        za:'ざ', zi:'じ', ji:'じ', zu:'ず', ze:'ぜ', zo:'ぞ', da:'だ', di:'ぢ', du:'づ', de:'で', do:'ど',
        ba:'ば', bi:'び', bu:'ぶ', be:'べ', bo:'ぼ', pa:'ぱ', pi:'ぴ', pu:'ぷ', pe:'ぺ', po:'ぽ',
        ja:'じゃ', ju:'じゅ', jo:'じょ', je:'じぇ', fa:'ふぁ', fi:'ふぃ', fe:'ふぇ', fo:'ふぉ',
        va:'ゔぁ', vi:'ゔぃ', vu:'ゔ', ve:'ゔぇ', vo:'ゔぉ',
        a:'あ', i:'い', u:'う', e:'え', o:'お'
      };
      const PARTICLE_EQUIV = { 'は': 'わ', 'へ': 'え', 'を': 'お' };
      const LONG_VOWEL_ROWS = [
        ['あかさたなはまやらわがざだばぱぁゃ', 'あ'],
        ['いきしちにひみりぎじぢびぴぃ', 'い'],
        ['うくすつぬふむゆるぐずづぶぷぅゅゔ', 'う'],
        ['えけせてねへめれげぜでべぺぇ', 'い'],
        ['おこそとのほもよろをごぞどぼぽぉょ', 'う'],
      ];
      function expandLongVowelMark(hira) {
        let out = '';
        for (const ch of hira) {
          if (ch === 'ー' && out.length) {
            const prev = out[out.length - 1];
            const found = LONG_VOWEL_ROWS.find(([chars]) => chars.includes(prev));
            out += found ? found[1] : 'ー';
          } else {
            out += ch;
          }
        }
        return out;
      }

      function isKanji(ch) {
        if (!ch) return false;
        const code = ch.codePointAt(0);
        return (
          (code >= 0x4e00 && code <= 0x9fff) ||
          (code >= 0x3400 && code <= 0x4dbf) ||
          (code >= 0xf900 && code <= 0xfaff) ||
          (code >= 0x20000 && code <= 0x3ffff) ||
          ITERATION_MARKS.has(ch)
        );
      }

      function isKana(ch) {
        if (!ch) return false;
        const code = ch.codePointAt(0);
        return (code >= 0x3041 && code <= 0x309f) || (code >= 0x30a1 && code <= 0x30ff) || ch === 'ー';
      }

      function isAsciiWordChar(ch) {
        return (ch >= 'a' && ch <= 'z') || (ch >= 'A' && ch <= 'Z') || (ch >= '0' && ch <= '9');
      }

      function kataToHira(text) {
        let out = '';
        for (const ch of String(text || '')) {
          const code = ch.codePointAt(0);
          out += (code >= 0x30a1 && code <= 0x30f6) ? String.fromCodePoint(code - 0x60) : ch;
        }
        return out;
      }

      function romajiToKana(romaji) {
        if (!romaji || !String(romaji).trim()) return '';
        const normalized = String(romaji).normalize('NFC').toLowerCase();
        let text = '';
        for (const ch of normalized) {
          if (MACRON_MAP[ch]) text += MACRON_MAP[ch];
          else if (ch === '(') text += '（';
          else if (ch === ')') text += '）';
          else text += ch;
        }
        let out = '';
        let i = 0;
        const n = text.length;
        const consonants = 'bcdfghjklmpqrstvwxyz';
        const skipChars = ' \t\n\r-–—/.,!?、。！？「」『』【】・〜―…[]"';
        while (i < n) {
          const ch = text[i];
          if (skipChars.includes(ch)) { i++; continue; }
          if (ch === '（' || ch === '）') { out += ch; i++; continue; }
          if (isKana(ch)) { out += kataToHira(ch); i++; continue; }
          if (ch >= '0' && ch <= '9') return '';
          if (ch === 'n' && i + 1 < n && (text[i + 1] === "'" || text[i + 1] === '’')) { out += 'ん'; i += 2; continue; }
          if (ch === "'" || ch === '’') { i++; continue; }
          if (text.startsWith('tch', i)) { out += 'っ'; i++; continue; }
          if (ch === 'm' && i + 1 < n && 'bpm'.includes(text[i + 1])) { out += 'ん'; i++; continue; }
          if (ch !== 'n' && consonants.includes(ch) && i + 1 < n && text[i + 1] === ch) { out += 'っ'; i++; continue; }
          let matched = false;
          for (const len of [3, 2, 1]) {
            if (i + len <= n) {
              const k = ROMAJI_TABLE[text.slice(i, i + len)];
              if (k) { out += k; i += len; matched = true; break; }
            }
          }
          if (matched) continue;
          if (ch === 'n') { out += 'ん'; i++; continue; }
          if (ch >= 'a' && ch <= 'z') return '';
          i++;
        }
        return out;
      }

      function extractVerbatimAsciiTokens(surface) {
        const tokens = new Set();
        const s = String(surface || '');
        let i = 0;
        while (i < s.length) {
          if (isAsciiWordChar(s[i])) {
            let j = i;
            while (j < s.length && (isAsciiWordChar(s[j]) || (s[j] === '-' && j + 1 < s.length && isAsciiWordChar(s[j + 1])))) {
              j++;
            }
            const whole = s.slice(i, j).toLowerCase();
            tokens.add(whole);
            if (whole.includes('-')) {
              for (const part of whole.split('-')) {
                if (part) tokens.add(part);
              }
            }
            i = j;
          } else {
            i++;
          }
        }
        return tokens;
      }

      function stripEdgePunct(surface, reading) {
        const chars = Array.from(surface);
        let start = 0;
        let end = chars.length;
        while (start < end && (EDGE_PUNCT.has(chars[start]) || ((chars[start] === '（' || chars[start] === '(') && !reading.includes('（')))) {
          start++;
        }
        while (end > start && (EDGE_PUNCT.has(chars[end - 1]) || ((chars[end - 1] === '）' || chars[end - 1] === ')') && !reading.includes('）')))) {
          end--;
        }
        return [chars.slice(0, start).join(''), chars.slice(start, end).join(''), chars.slice(end).join('')];
      }

      function mergePlainSegments(segs) {
        const merged = [];
        for (const [text, rt] of segs) {
          if (!text) continue;
          if (rt === null && merged.length && merged[merged.length - 1][1] === null) {
            merged[merged.length - 1] = [merged[merged.length - 1][0] + text, null];
          } else {
            merged.push([text, rt]);
          }
        }
        return merged;
      }

      function segmentFurigana(surface, reading, fromRomaji = true) {
        const s = String(surface || '');
        const r = kataToHira(String(reading || '').trim());
        if (!s) return [];
        if (!r || !Array.from(s).some(isKanji) || kataToHira(s) === r) return [[s, null]];

        const [lead, core, trail] = stripEdgePunct(s, r);
        if (!core || !Array.from(core).some(isKanji)) return [[s, null]];

        const fallback = mergePlainSegments([[lead, null], [core, r], [trail, null]]);
        const keepParens = r.includes('（') && r.includes('）');
        const rLower = r.toLowerCase();
        const verbatim = new Set([...extractVerbatimAsciiTokens(core)].filter(t => rLower.includes(t)));

        const runs = [];
        const chars = Array.from(core);
        let ci = 0;
        while (ci < chars.length) {
          const ch = chars[ci];
          if (SILENT_SEPS.has(ch)) {
            if (runs.length && runs[runs.length - 1][0] === 'silent') runs[runs.length - 1][1] += ch;
            else runs.push(['silent', ch]);
            ci++;
            continue;
          }
          if (isAsciiWordChar(ch)) {
            let cj = ci;
            while (cj < chars.length && (isAsciiWordChar(chars[cj]) || (chars[cj] === '-' && cj + 1 < chars.length && isAsciiWordChar(chars[cj + 1])))) {
              cj++;
            }
            const word = chars.slice(ci, cj).join('');
            const kind = verbatim.has(word.toLowerCase()) ? 'anchor' : 'ruby';
            if (runs.length && runs[runs.length - 1][0] === kind) runs[runs.length - 1][1] += word;
            else runs.push([kind, word]);
            ci = cj;
            continue;
          }
          const kind = (isKana(ch) || (keepParens && (ch === '（' || ch === '）'))) ? 'anchor' : 'ruby';
          if (runs.length && runs[runs.length - 1][0] === kind) runs[runs.length - 1][1] += ch;
          else runs.push([kind, ch]);
          ci++;
        }

        const cands = (txt) => {
          const base = kataToHira(txt);
          const list = [base];
          if (fromRomaji && base.length) {
            if (base.includes('ー')) {
              const exp = expandLongVowelMark(base);
              if (!list.includes(exp)) list.push(exp);
            }
            const last = base[base.length - 1];
            if (PARTICLE_EQUIV[last]) {
              const alt = base.slice(0, -1) + PARTICLE_EQUIV[last];
              if (!list.includes(alt)) list.push(alt);
            }
            const replaced = Array.from(base).map(c => PARTICLE_EQUIV[c] || c).join('');
            if (!list.includes(replaced)) list.push(replaced);
          }
          return list;
        };

        const isAsciiOnly = (str) => /^[\x00-\x7f]+$/.test(str);
        const matchAt = (pos, txt) => {
          for (const c of cands(txt)) {
            if (r.startsWith(c, pos)) return c.length;
            if (isAsciiOnly(c) && rLower.startsWith(c.toLowerCase(), pos)) return c.length;
          }
          return -1;
        };
        const findAnchor = (start, txt, atEnd) => {
          const list = cands(txt);
          if (atEnd) {
            for (const c of list) {
              const idx = r.length - c.length;
              if (idx >= start) {
                if (r.endsWith(c)) return idx;
                if (isAsciiOnly(c) && rLower.endsWith(c.toLowerCase())) return idx;
              }
            }
            return -1;
          }
          for (const c of list) {
            const idx = isAsciiOnly(c) ? rLower.indexOf(c.toLowerCase(), start) : r.indexOf(c, start);
            if (idx !== -1) return idx;
          }
          return -1;
        };

        const nonSilent = [];
        runs.forEach(([k], idx) => { if (k !== 'silent') nonSilent.push(idx); });
        const lastNonSilent = nonSilent.length ? nonSilent[nonSilent.length - 1] : -1;

        const segs = [];
        if (lead) segs.push([lead, null]);
        let pos = 0;

        for (let idx = 0; idx < runs.length; idx++) {
          const [kind, txt] = runs[idx];
          if (kind === 'silent') { segs.push([txt, null]); continue; }
          if (kind === 'anchor') {
            const len = matchAt(pos, txt);
            if (len === -1) return fallback;
            segs.push([txt, null]);
            pos += len;
            continue;
          }
          if (idx === lastNonSilent) {
            if (pos >= r.length) return fallback;
            segs.push([txt, r.slice(pos)]);
            pos = r.length;
            continue;
          }
          let nextIdx = -1;
          for (let j = idx + 1; j < runs.length; j++) {
            if (runs[j][0] !== 'silent') { nextIdx = j; break; }
          }
          if (nextIdx === -1 || runs[nextIdx][0] !== 'anchor') return fallback;
          const nextTxt = runs[nextIdx][1];
          const atEnd = nextIdx === lastNonSilent;
          const minStep = Array.from(txt).length;
          let bound = findAnchor(pos + minStep, nextTxt, atEnd);
          if (bound === -1) bound = findAnchor(pos + 1, nextTxt, atEnd);
          if (bound === -1) return fallback;
          segs.push([txt, r.slice(pos, bound)]);
          pos = bound;
        }
        if (pos !== r.length) return fallback;
        if (trail) segs.push([trail, null]);
        return mergePlainSegments(segs);
      }

      function resolveWordKana(word) {
        if (word && word.kana && String(word.kana).trim()) return kataToHira(String(word.kana).trim());
        const jp = String((word && word.japanese) || '');
        const ro = String((word && word.romaji) || '');
        const verbatim = extractVerbatimAsciiTokens(jp);
        if (verbatim.size > 0 && ro.trim()) {
          const parts = [];
          let matchedVerbatim = false;
          let valid = true;
          for (const rawTok of ro.trim().split(/\s+/)) {
            const cleaned = rawTok.replace(/^[()\[\]"'「」『』【】,.!?]+|[()\[\]"'「」『』【】,.!?]+$/g, '');
            if (cleaned && verbatim.has(cleaned.toLowerCase())) {
              parts.push(cleaned);
              matchedVerbatim = true;
              continue;
            }
            if (cleaned.includes('-')) {
              const sub = cleaned.split('-').filter(Boolean);
              if (sub.some(p => verbatim.has(p.toLowerCase()))) {
                for (const sp of sub) {
                  if (verbatim.has(sp.toLowerCase())) {
                    parts.push(sp);
                    matchedVerbatim = true;
                  } else {
                    const k = romajiToKana(sp);
                    if (!k) { valid = false; break; }
                    parts.push(k);
                  }
                }
                if (!valid) break;
                continue;
              }
            }
            const k = romajiToKana(rawTok);
            if (!k) { valid = false; break; }
            parts.push(k);
          }
          if (valid && matchedVerbatim) return parts.join('');
        }
        return romajiToKana(ro);
      }

      function appendRubyNodes(target, surface, kana) {
        for (const [chunk, rtText] of segmentFurigana(surface, kana, true)) {
          if (rtText) {
            const ruby = document.createElement('ruby');
            ruby.append(document.createTextNode(chunk));
            const rt = document.createElement('rt');
            rt.textContent = rtText;
            ruby.append(rt);
            target.append(ruby);
          } else {
            target.append(document.createTextNode(chunk));
          }
        }
      }

      function safePostUrl(rawUrl) {
        const url = String(rawUrl || '').trim();
        if (!url || url.includes('..')) return '';
        if (url.startsWith('http://') || url.startsWith('https://')) return url;
        if (/^[A-Za-z0-9_-]+\.html$/.test(url)) return url;
        return '';
      }

      function speakJapaneseText(text, btn) {
        if (!('speechSynthesis' in window)) {
          alert('Text-to-speech is not supported in this browser.');
          return;
        }
        window.speechSynthesis.cancel();
        const utterance = new SpeechSynthesisUtterance(text);
        const voices = window.speechSynthesis.getVoices();
        const jaVoice = voices.find(v => v.lang.startsWith('ja'));
        if (jaVoice) utterance.voice = jaVoice;
        utterance.lang = 'ja-JP';
        if (!btn) { window.speechSynthesis.speak(utterance); return; }
        const orig = btn.textContent;
        btn.textContent = '🔊 Speaking...';
        btn.disabled = true;
        const restore = () => { btn.textContent = orig; btn.disabled = false; };
        utterance.onend = restore;
        utterance.onerror = restore;
        window.speechSynthesis.speak(utterance);
      }

      function applyFuriganaPreference(show) {
        document.body.classList.toggle('no-furigana', !show);
        const btn = document.getElementById('furigana-toggle-btn');
        if (btn) {
          btn.classList.toggle('active', show);
          btn.setAttribute('aria-pressed', String(show));
        }
      }

      function initFuriganaToggle() {
        let show = true;
        try {
          const stored = localStorage.getItem('show_furigana');
          if (stored !== null) show = stored !== 'false';
        } catch (_err) { show = true; }
        applyFuriganaPreference(show);
        const btn = document.getElementById('furigana-toggle-btn');
        if (btn) {
          btn.addEventListener('click', () => {
            const next = document.body.classList.contains('no-furigana');
            applyFuriganaPreference(next);
            try { localStorage.setItem('show_furigana', String(next)); } catch (_err) {}
          });
        }
      }

      function hideDictPopup() {
        const popup = document.getElementById('dict-popup');
        if (activeWordSpan) {
          activeWordSpan.classList.remove('active');
          activeWordSpan = null;
        }
        if (!popup) return;
        popup.hidden = true;
        popup.classList.remove('sheet');
        popup.style.left = '';
        popup.style.top = '';
        popup.replaceChildren();
      }

      function positionDictPopup(popup, anchor) {
        if (!popup || popup.hidden) return;
        if (anchor && anchor.isConnected === false) { hideDictPopup(); return; }
        const vw = document.documentElement.clientWidth;
        const vh = window.innerHeight;
        if (!Number.isFinite(vw) || !Number.isFinite(vh) || vw <= 600) {
          popup.classList.add('sheet');
          popup.style.left = '';
          popup.style.top = '';
          return;
        }
        if (!anchor || !anchor.getBoundingClientRect) { hideDictPopup(); return; }
        popup.classList.remove('sheet');
        const rect = anchor.getBoundingClientRect();
        const margin = 8;
        const gap = 8;
        const pw = popup.offsetWidth;
        const ph = popup.offsetHeight;
        const maxLeft = Math.max(margin, vw - pw - margin);
        const left = Math.min(Math.max(rect.left + rect.width / 2 - pw / 2, margin), maxLeft) + window.scrollX;
        const maxTop = Math.max(margin, vh - ph - margin);
        const spaceBelow = vh - rect.bottom - gap - margin;
        const spaceAbove = rect.top - gap - margin;
        const preferBelow = ph <= spaceBelow || spaceBelow >= spaceAbove;
        const rawTop = preferBelow ? rect.bottom + gap : rect.top - gap - ph;
        const top = Math.min(Math.max(rawTop, margin), maxTop) + window.scrollY;
        popup.style.left = `${left}px`;
        popup.style.top = `${top}px`;
      }

      function openDictPopup(word, span) {
        const popup = document.getElementById('dict-popup');
        if (!popup) return;
        if (!popup.hidden && activeWordSpan === span) { hideDictPopup(); return; }
        if (activeWordSpan) activeWordSpan.classList.remove('active');
        activeWordSpan = span;
        activeWordSpan.classList.add('active');

        const jp = String(word.japanese || '');
        const kana = resolveWordKana(word);
        const ro = String(word.romaji || '');
        const en = String(word.meaning || '');

        popup.replaceChildren();

        const head = document.createElement('div');
        head.className = 'dict-head';
        const hw = document.createElement('span');
        hw.className = 'dict-hw';
        appendRubyNodes(hw, jp, kana);
        head.append(hw);
        if (kana && kana !== jp) {
          const kanaEl = document.createElement('span');
          kanaEl.className = 'dict-kana';
          kanaEl.textContent = kana;
          head.append(kanaEl);
        }
        popup.append(head);

        if (ro) {
          const roEl = document.createElement('div');
          roEl.className = 'dict-ro';
          roEl.textContent = ro;
          popup.append(roEl);
        }

        const enEl = document.createElement('div');
        enEl.className = 'dict-en';
        enEl.textContent = en;
        popup.append(enEl);

        const foot = document.createElement('div');
        foot.className = 'dict-foot';

        const listenBtn = document.createElement('button');
        listenBtn.type = 'button';
        listenBtn.className = 'dict-btn';
        listenBtn.textContent = '🔊 Listen';
        listenBtn.addEventListener('click', () => speakJapaneseText(jp, listenBtn));
        foot.append(listenBtn);

        const jisho = document.createElement('a');
        jisho.className = 'dict-btn';
        jisho.href = `https://jisho.org/search/${encodeURIComponent(jp)}`;
        jisho.target = '_blank';
        jisho.rel = 'noopener noreferrer';
        jisho.textContent = 'Jisho ↗';
        foot.append(jisho);

        const closeBtn = document.createElement('button');
        closeBtn.type = 'button';
        closeBtn.className = 'dict-btn';
        closeBtn.textContent = 'Close';
        closeBtn.addEventListener('click', hideDictPopup);
        foot.append(closeBtn);

        popup.append(foot);
        popup.hidden = false;
        positionDictPopup(popup, span);
      }

      function loadSavedWords() {
        initFuriganaToggle();
        try {
          const parsed = JSON.parse(localStorage.getItem('learning_words') || '[]');
          savedWords = Array.isArray(parsed)
            ? parsed.filter(item => item && typeof item === 'object' && typeof item.japanese === 'string')
            : [];
        } catch (_err) {
          savedWords = [];
        }
        renderListView();
        renderFlashcardView();
      }

      function switchView(view) {
        hideDictPopup();
        const listBtn = document.getElementById('list-view-btn');
        const flashBtn = document.getElementById('flash-view-btn');
        const listView = document.getElementById('list-view');
        const flashView = document.getElementById('flash-view');

        if (view === 'list') {
          listBtn.classList.add('active');
          flashBtn.classList.remove('active');
          listView.style.display = 'block';
          flashView.style.display = 'none';
        } else {
          listBtn.classList.remove('active');
          flashBtn.classList.add('active');
          listView.style.display = 'none';
          flashView.style.display = 'block';
          currentCardIndex = 0;
          isRevealed = false;
          renderFlashcardView();
        }
      }

      function deleteWordByJapanese(jp) {
        hideDictPopup();
        savedWords = savedWords.filter(w => w.japanese !== jp);
        try { localStorage.setItem('learning_words', JSON.stringify(savedWords)); } catch (_err) {}
        renderListView();
        if (document.getElementById('flash-view').style.display !== 'none') {
          currentCardIndex = Math.max(0, Math.min(currentCardIndex, savedWords.length - 1));
          isRevealed = false;
          renderFlashcardView();
        }
      }

      function renderListView() {
        const container = document.getElementById('list-view');
        container.replaceChildren();
        if (savedWords.length === 0) {
          const empty = document.createElement('div');
          empty.className = 'empty-state';
          const h3 = document.createElement('h3');
          h3.textContent = 'No words saved yet!';
          const p = document.createElement('p');
          p.textContent = 'Go back to the dashboard and tap any word or click ☆ to save it here.';
          empty.append(h3, p);
          container.append(empty);
          return;
        }

        const table = document.createElement('table');
        table.className = 'vocab-table';
        const thead = document.createElement('thead');
        const headRow = document.createElement('tr');
        for (const [label, style] of [['Word', 'width: 30%;'], ['Meaning', 'width: 35%;'], ['Source Post', 'width: 25%;'], ['Action', 'width: 10%; text-align: right;']]) {
          const th = document.createElement('th');
          th.setAttribute('style', style);
          th.textContent = label;
          headRow.append(th);
        }
        thead.append(headRow);
        table.append(thead);

        const tbody = document.createElement('tbody');
        for (const w of savedWords) {
          const tr = document.createElement('tr');
          const kana = resolveWordKana(w);

          const tdWord = document.createElement('td');
          const jpDiv = document.createElement('div');
          jpDiv.className = 'jp-word';
          const span = document.createElement('span');
          span.className = 'w';
          span.setAttribute('role', 'button');
          span.tabIndex = 0;
          appendRubyNodes(span, w.japanese || '', kana);
          span.addEventListener('click', (event) => {
            event.stopPropagation();
            openDictPopup(w, span);
          });
          span.addEventListener('keydown', (event) => {
            if (event.key === 'Enter' || event.key === ' ') {
              event.preventDefault();
              openDictPopup(w, span);
            }
          });
          jpDiv.append(span);
          const roDiv = document.createElement('div');
          roDiv.className = 'ro-word';
          roDiv.textContent = w.romaji || '';
          tdWord.append(jpDiv, roDiv);

          const tdMeaning = document.createElement('td');
          tdMeaning.textContent = w.meaning || '';

          const tdSource = document.createElement('td');
          const href = safePostUrl(w.post_url);
          if (href) {
            const link = document.createElement('a');
            link.href = href;
            link.className = 'source-link';
            link.title = w.post_title || '';
            link.textContent = `🔗 ${w.post_title || href}`;
            tdSource.append(link);
          } else {
            tdSource.textContent = w.post_title || '';
          }

          const tdAction = document.createElement('td');
          tdAction.style.textAlign = 'right';
          const delBtn = document.createElement('button');
          delBtn.type = 'button';
          delBtn.className = 'delete-btn';
          delBtn.textContent = '🗑️';
          delBtn.title = `Remove ${w.japanese || ''}`;
          delBtn.addEventListener('click', () => deleteWordByJapanese(w.japanese));
          tdAction.append(delBtn);

          tr.append(tdWord, tdMeaning, tdSource, tdAction);
          tbody.append(tr);
        }
        table.append(tbody);
        container.append(table);
      }

      function renderFlashcardView() {
        const container = document.getElementById('flash-view');
        container.replaceChildren();
        if (savedWords.length === 0) {
          const empty = document.createElement('div');
          empty.className = 'empty-state';
          const h3 = document.createElement('h3');
          h3.textContent = 'No flashcards available';
          const p = document.createElement('p');
          p.textContent = 'Add some vocabulary words from the tracker homepage first!';
          empty.append(h3, p);
          container.append(empty);
          return;
        }

        const word = savedWords[currentCardIndex];
        const kana = resolveWordKana(word);
        const widget = document.createElement('div');
        widget.className = 'flashcard-widget';

        const face = document.createElement('div');
        face.className = 'card-face';
        if (isRevealed) {
          appendRubyNodes(face, word.japanese || '', kana);
        } else {
          face.textContent = word.japanese || '';
        }
        widget.append(face);

        const detail = document.createElement('div');
        detail.className = 'card-detail';
        if (isRevealed) {
          if (kana && kana !== word.japanese) {
            const kEl = document.createElement('div');
            kEl.className = 'card-kana';
            kEl.textContent = kana;
            detail.append(kEl);
          }
          const rEl = document.createElement('div');
          rEl.className = 'card-ro';
          rEl.textContent = word.romaji || '';
          const eEl = document.createElement('div');
          eEl.className = 'card-en';
          eEl.textContent = word.meaning || '';
          detail.append(rEl, eEl);
        } else {
          const revealBtn = document.createElement('button');
          revealBtn.type = 'button';
          revealBtn.className = 'reveal-btn';
          revealBtn.textContent = 'Reveal Meaning';
          revealBtn.addEventListener('click', revealCard);
          detail.append(revealBtn);
        }
        widget.append(detail);

        const nav = document.createElement('div');
        nav.className = 'flashcard-nav';
        const prevBtn = document.createElement('button');
        prevBtn.type = 'button';
        prevBtn.className = 'nav-btn';
        prevBtn.textContent = 'Previous';
        prevBtn.disabled = currentCardIndex === 0;
        prevBtn.addEventListener('click', prevCard);

        const counter = document.createElement('span');
        counter.style.alignSelf = 'center';
        counter.style.color = 'var(--text-muted)';
        counter.style.fontSize = '0.9rem';
        counter.textContent = `Card ${currentCardIndex + 1} of ${savedWords.length}`;

        const nextBtn = document.createElement('button');
        nextBtn.type = 'button';
        nextBtn.className = 'nav-btn';
        nextBtn.textContent = 'Next';
        nextBtn.disabled = currentCardIndex === savedWords.length - 1;
        nextBtn.addEventListener('click', nextCard);

        nav.append(prevBtn, counter, nextBtn);
        widget.append(nav);

        const legend = document.createElement('div');
        legend.className = 'keyboard-legend';
        legend.innerHTML = '💡 <strong>Keyboard Shortcuts:</strong> Press <code>Space</code> to Reveal/Next • <code>←</code> / <code>→</code> Arrow keys for Prev/Next';
        widget.append(legend);

        container.append(widget);
      }

      function revealCard() {
        isRevealed = true;
        renderFlashcardView();
      }

      function nextCard() {
        if (currentCardIndex < savedWords.length - 1) {
          currentCardIndex++;
          isRevealed = false;
          renderFlashcardView();
        }
      }

      function prevCard() {
        if (currentCardIndex > 0) {
          currentCardIndex--;
          isRevealed = false;
          renderFlashcardView();
        }
      }

      document.addEventListener('click', (event) => {
        const popup = document.getElementById('dict-popup');
        if (popup && !popup.contains(event.target)) hideDictPopup();
      });

      window.addEventListener('resize', () => {
        const popup = document.getElementById('dict-popup');
        if (popup && !popup.hidden) positionDictPopup(popup, activeWordSpan);
      });

      document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') {
          hideDictPopup();
          return;
        }
        if (e.target && e.target.closest && e.target.closest('button, a, input, textarea, select, [role="button"]')) {
          return;
        }
        const flashView = document.getElementById('flash-view');
        if (!flashView || flashView.style.display === 'none' || savedWords.length === 0) {
          return;
        }

        switch (e.key) {
          case ' ':
            e.preventDefault();
            if (!isRevealed) {
              revealCard();
            } else {
              nextCard();
            }
            break;
          case 'ArrowLeft':
            prevCard();
            break;
          case 'ArrowRight':
            nextCard();
            break;
          case 'Enter':
            if (!isRevealed) {
              revealCard();
            }
            break;
        }
      });

      document.addEventListener('DOMContentLoaded', loadSavedWords);
    </script>
  </body>
</html>"""
