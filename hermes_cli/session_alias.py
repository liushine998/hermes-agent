"""Session aliases: the timestamp handle a person can actually read.

A local session's durable id is ``local-<64 hex>`` — unreadable, unsortable, impossible to retype.
Its alias is the wall-clock time the session was FIRST created plus the first six hex characters of
its own id: ``20261112_220950_84c034``.

The alias is display only. The id in the store never changes, every RPC keeps taking the id, and
nothing about creation, receipts or routing moves. ``/resume``, ``/sessions <alias>`` and
``--resume <alias>`` resolve an alias back to that id (``resolve_session_alias``).

The six characters carry the disambiguation: two sessions created in the same second (a second
window, a concurrent launch, two profiles on one clock) share the timestamp and never the suffix.
"""
from __future__ import annotations

import re
from datetime import datetime

STAMP_FORMAT = '%Y%m%d_%H%M%S'
_SUFFIX_WIDTH = 6
_ALIAS = re.compile(r'^(\d{8})_(\d{6})(?:_([0-9a-f]{6}))?$')
_LEGACY_ID = re.compile(r'^\d{8}_\d{6}_[0-9a-f]{6}$')


def alias_suffix(session_id: str) -> str:
    """The id's own six characters: after a ``local-`` prefix, else the id's first six hex digits."""
    body = session_id[6:] if str(session_id).startswith('local-') else str(session_id)
    digits = re.sub(r'[^0-9a-f]', '', body.lower())[:_SUFFIX_WIDTH]
    return digits.ljust(_SUFFIX_WIDTH, '0')


def session_alias(session_id: str, started_at: float | None) -> str:
    """``<first-created stamp>_<six>``. An id already in that shape is its own alias; an id with no
    recorded start is shown as it is rather than dated by guesswork."""
    if not session_id:
        return ''
    session_id = str(session_id)
    if _LEGACY_ID.match(session_id):
        return session_id
    try:
        stamp = datetime.fromtimestamp(float(started_at)).strftime(STAMP_FORMAT)
    except (TypeError, ValueError, OverflowError, OSError):
        return session_id
    return f'{stamp}_{alias_suffix(session_id)}'


def parse_session_alias(text: str):
    """``(start_epoch, end_epoch, suffix or None)`` for an alias-shaped argument; None otherwise.

    The stamp is read as this host's local time, exactly as ``session_alias`` wrote it, so a round
    trip is stable across a restart. One second wide: the alias names the second, not an instant.
    """
    match = _ALIAS.match(str(text or '').strip())
    if not match:
        return None
    day, clock, suffix = match.groups()
    try:
        start = datetime.strptime(f'{day}_{clock}', STAMP_FORMAT).timestamp()
    except ValueError:
        return None
    return start, start + 1.0, suffix


def resolve_session_alias(db, text: str) -> list[str]:
    """The ids *text* names, oldest first. Empty means "not an alias" — a title or an id handle."""
    window = parse_session_alias(text)
    if window is None:
        return []
    start, end, suffix = window
    from persistence.sqlite.conversation._store.local import _unwrap_holder
    holder = _unwrap_holder(db)
    with holder._read_ctx() as conn:
        rows = conn.execute(
            'SELECT id, started_at FROM sessions WHERE started_at >= ? AND started_at < ? '
            'ORDER BY started_at, id', (start, end)).fetchall()
    ids = [str(row[0]) for row in rows]
    if suffix is None:
        return ids
    return [sid for sid in ids if alias_suffix(sid) == suffix]
