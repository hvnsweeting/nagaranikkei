import os
import email.utils
from datetime import datetime, timezone, timedelta
from typing import Optional
from models import DEFAULT_SOURCE_ID, PODCAST_SITE_URL, Episode


def read_from_env_file(key: str) -> Optional[str]:
    """Reads a key from a local .env file if it exists."""
    try:
        with open(".env", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith(key + "="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
    except FileNotFoundError:
        pass
    except Exception:
        pass
    return None


def get_api_key() -> Optional[str]:
    """Retrieves the Gemini API key from environment variables or .env file."""
    return (
        os.environ.get("GEMINI_API_KEY")
        or os.environ.get("GEMINI_API_TOKEN")
        or read_from_env_file("GEMINI_API_KEY")
        or read_from_env_file("GEMINI_API_TOKEN")
    )


def clean_json_text(text: str) -> str:
    """Pure function that strips markdown code fence wrappers from a JSON string if present.

    Uses fast O(N) string slicing to completely eliminate ReDoS risks.
    """
    stripped = text.strip()
    if stripped.startswith("```"):
        newline_idx = stripped.find("\n")
        if newline_idx != -1:
            stripped = stripped[newline_idx + 1 :]
        else:
            stripped = stripped[3:]
    if stripped.endswith("```"):
        stripped = stripped[:-3]
    return stripped.strip()


def is_http_url(url: Optional[str]) -> bool:
    """Return True iff url is non-empty and starts with http:// or https:// (case-insensitive)."""
    if not url:
        return False
    return url.strip().lower().startswith(("http://", "https://"))


def sanitize_audio_url(url: Optional[str], fallback_url: str = PODCAST_SITE_URL) -> str:
    """Pure function that ensures the URL strictly uses http:// or https:// to prevent XSS."""
    safe_fallback = (
        fallback_url.strip() if is_http_url(fallback_url) else PODCAST_SITE_URL
    )
    if url and is_http_url(url):
        return url.strip()
    return safe_fallback


def is_safe_slug(slug: str) -> bool:
    """Return True iff slug is non-empty and contains only ASCII alphanumeric, '-', or '_'."""
    return bool(slug) and all(
        ch.isascii() and (ch.isalnum() or ch in ("-", "_")) for ch in slug
    )


def _is_iso_date(value: str) -> bool:
    """Return True iff value is an exact YYYY-MM-DD ASCII date string."""
    if len(value) != 10 or value[4] != "-" or value[7] != "-":
        return False
    year, month, day = value[:4], value[5:7], value[8:10]
    return all(part.isascii() and part.isdigit() for part in (year, month, day))


def episode_page_slug(ep: Episode) -> str:
    """Return the safe HTML page slug (without .html) for an episode, or '' if invalid."""
    date_formatted = ep.published_at[:10]
    if not _is_iso_date(date_formatted):
        return ""
    if ep.source == DEFAULT_SOURCE_ID:
        return date_formatted
    return f"{ep.source.value}-{date_formatted}"


def parse_date(pub_date_str: str) -> str:
    """Pure function that converts RFC 2822 date string into standard ISO format in JST (UTC+9)."""
    tz_jst = timezone(timedelta(hours=9))
    try:
        dt = email.utils.parsedate_to_datetime(pub_date_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        dt_jst = dt.astimezone(tz_jst)
        return dt_jst.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return datetime.now(tz_jst).strftime("%Y-%m-%d %H:%M:%S")
