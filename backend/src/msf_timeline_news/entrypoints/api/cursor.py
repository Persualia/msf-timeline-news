"""Opaque pagination cursors: base64url-encoded JSON of the keyset position."""

import base64
import binascii
import json
from datetime import datetime

from msf_timeline_news.application.timeline import NewsCursor


class InvalidCursorError(ValueError):
    pass


def encode_cursor(cursor: NewsCursor) -> str:
    raw = json.dumps({"p": cursor.published_at.isoformat(), "s": cursor.slug})
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def decode_cursor(value: str) -> NewsCursor:
    try:
        raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
        data = json.loads(raw)
        published_at = datetime.fromisoformat(data["p"])
        slug = data["s"]
    except (binascii.Error, UnicodeDecodeError, ValueError, KeyError, TypeError) as exc:
        raise InvalidCursorError(value) from exc
    if not isinstance(slug, str) or published_at.tzinfo is None:
        raise InvalidCursorError(value)
    return NewsCursor(published_at=published_at, slug=slug)
