"""Favorites (pin) surface for /resume: /favorites, /pin, /unpin and the ★ in the session table."""

from unittest.mock import MagicMock, patch

import pytest

from cli import HermesCLI
from hermes_cli.session_listing import sort_pinned_first


def _make_cli():
    cli_obj = HermesCLI.__new__(HermesCLI)
    cli_obj.session_id = "current_session"
    cli_obj._resumed = False
    cli_obj._pending_title = None
    cli_obj.conversation_history = []
    cli_obj.agent = None
    cli_obj._session_db = MagicMock()
    cli_obj._pending_resume_sessions = None
    cli_obj.resume_display = "minimal"
    return cli_obj


_ROWS = [
    {"id": "recent_a", "title": "Recent A", "preview": "", "last_active": None, "pinned": 0},
    {"id": "old_pin", "title": "Pinned Old", "preview": "", "last_active": None, "pinned": 1},
    {"id": "recent_b", "title": "Recent B", "preview": "", "last_active": None, "pinned": 0},
    {"id": "new_pin", "title": "Pinned New", "preview": "", "last_active": None, "pinned": 1},
]


def test_sort_pinned_first_is_stable():
    ordered = [row["id"] for row in sort_pinned_first(_ROWS)]
    assert ordered == ["old_pin", "new_pin", "recent_a", "recent_b"]


def test_recent_listing_asks_the_store_for_back_filled_favorites():
    cli_obj = _make_cli()
    cli_obj._session_db.list_sessions_rich.return_value = list(_ROWS)

    cli_obj._list_recent_sessions(limit=10)

    assert cli_obj._session_db.list_sessions_rich.call_args.kwargs["include_pinned"] is True


def test_table_marks_favorites_and_keeps_numbering(capsys):
    cli_obj = _make_cli()
    cli_obj._list_recent_sessions = MagicMock(return_value=_ROWS)

    assert cli_obj._show_recent_sessions(reason="resume") is True
    out = capsys.readouterr().out
    pinned_line = next(line for line in out.splitlines() if "Pinned Old" in line)
    plain_line = next(line for line in out.splitlines() if "Recent A" in line)
    assert "★" in pinned_line
    assert "★" not in plain_line


def test_pin_without_argument_favorites_this_session():
    cli_obj = _make_cli()
    cli_obj._session_db.get_session.return_value = {"id": "current_session", "title": "Current Work"}

    with patch("cli._cprint") as printed:
        cli_obj._handle_pin_command("/pin")

    cli_obj._session_db.set_session_pinned.assert_called_once_with("current_session", True)
    assert "Current Work" in " ".join(str(c) for c in printed.call_args_list)


def test_unpin_rejects_an_unknown_target():
    cli_obj = _make_cli()
    cli_obj._session_db.get_session.return_value = None

    with (
        patch("hermes_cli.main._resolve_session_by_name_or_id", return_value=None),
        patch("cli._cprint") as printed,
    ):
        cli_obj._handle_unpin_command("/unpin nope")

    cli_obj._session_db.set_session_pinned.assert_not_called()
    assert printed.called


def test_pin_by_number_uses_the_last_printed_table():
    cli_obj = _make_cli()
    cli_obj._pending_resume_sessions = _ROWS
    cli_obj._session_db.get_session.return_value = {"id": "recent_b", "title": "Recent B"}

    with patch("cli._cprint"):
        cli_obj._handle_pin_command("/pin 3")

    cli_obj._session_db.set_session_pinned.assert_called_once_with("recent_b", True)


def test_favorites_lists_only_favorites_and_arms_selection(capsys):
    cli_obj = _make_cli()
    cli_obj._list_recent_sessions = MagicMock(return_value=_ROWS)

    cli_obj._handle_favorites_command("/favorites")

    out = capsys.readouterr().out
    assert "Pinned Old" in out and "Pinned New" in out
    assert "Recent A" not in out
    assert [row["id"] for row in cli_obj._pending_resume_sessions] == ["old_pin", "new_pin"]


def test_favorites_empty_state_points_at_pin(capsys):
    cli_obj = _make_cli()
    cli_obj._list_recent_sessions = MagicMock(return_value=[{"id": "a", "title": "A", "pinned": 0}])

    cli_obj._handle_favorites_command("/favorites")

    assert "/pin" in capsys.readouterr().out
    assert cli_obj._pending_resume_sessions is None


def test_favorites_number_resumes_that_favorite():
    cli_obj = _make_cli()
    cli_obj._list_recent_sessions = MagicMock(return_value=_ROWS)
    cli_obj._session_db.get_session.return_value = {"id": "new_pin", "title": "Pinned New"}
    cli_obj._session_db.get_resume_conversations.return_value = (
        [{"role": "user", "content": "hi"}], [{"role": "user", "content": "hi"}])
    cli_obj._session_db.resolve_resume_session_id.return_value = "new_pin"
    resumed = MagicMock()
    cli_obj._handle_resume_command = resumed

    with patch("cli._cprint"):
        cli_obj._handle_favorites_command("/favorites 2")

    resumed.assert_called_once_with("/resume new_pin")


def test_slash_dispatch_finds_the_new_handlers():
    assert HermesCLI._slash_handler("pin") == ("_handle_pin_command", True)
    assert HermesCLI._slash_handler("unpin") == ("_handle_unpin_command", True)
    assert HermesCLI._slash_handler("favorites") == ("_handle_favorites_command", True)


@pytest.mark.parametrize("alias", ["fav", "favs", "favorite"])
def test_every_favorite_alias_reaches_the_handler(alias):
    from hermes_cli.commands import resolve_command

    command = resolve_command(alias)
    assert command.name == "favorites"
    assert HermesCLI._slash_handler(command.name) == ("_handle_favorites_command", True)


def test_favorites_include_this_chat():
    cli_obj = _make_cli()
    cli_obj._list_recent_sessions = MagicMock(return_value=_ROWS)

    cli_obj._favorite_sessions()

    assert cli_obj._list_recent_sessions.call_args.kwargs["include_current"] is True


def test_recent_listing_still_hides_the_current_session():
    cli_obj = _make_cli()

    with patch("hermes_cli.session_listing.query_session_listing", return_value=[]) as listing:
        cli_obj._list_recent_sessions(limit=10)

    assert listing.call_args.kwargs["current_session_id"] == "current_session"


def test_pin_falls_back_to_the_on_disk_store_when_the_gateway_refuses(tmp_path, monkeypatch):
    from hermes_cli.cli_commands_mixin import CLICommandsMixin
    from persistence.conversation.sessions import NewSession
    from persistence_assembly import open_persistence, profile_scope

    home = tmp_path / "hermes_home"
    home.mkdir()
    monkeypatch.setenv("HERMES_HOME", str(home))
    with open_persistence(profile_scope(home=home)) as store:
        store.sessions.create(NewSession(session_id="current_session", source="cli"))

    cli_obj = _make_cli()
    cli_obj._session_db.get_session.return_value = {"id": "current_session", "title": "Current"}
    cli_obj._session_db.set_session_pinned.side_effect = RuntimeError("not on the gateway session yet")

    with patch("cli._cprint"):
        cli_obj._handle_pin_command("/pin")
    with open_persistence(profile_scope(home=home)) as store:
        assert store.sessions.get("current_session").pinned is True

    with patch("cli._cprint"):
        cli_obj._handle_unpin_command("/unpin")
    with open_persistence(profile_scope(home=home)) as store:
        assert store.sessions.get("current_session").pinned is False
    assert callable(CLICommandsMixin._write_pin)


def test_pin_number_follows_the_last_printed_table(capsys):
    cli_obj = _make_cli()
    cli_obj._list_recent_sessions = MagicMock(return_value=_ROWS)  # what /resume would show
    favorites = [{"id": "old_pin", "title": "Pinned Old", "pinned": 1}]
    cli_obj._print_session_table(favorites)  # what /fav just showed
    cli_obj._session_db.get_session.return_value = {"id": "old_pin", "title": "Pinned Old"}

    with patch("cli._cprint"):
        cli_obj._handle_unpin_command("/unpin 1")

    # Number 1 means the favorite the user was looking at, not row 1 of the recent list.
    cli_obj._session_db.set_session_pinned.assert_called_once_with("old_pin", False)


def test_browse_picker_p_key_toggles_favorite_in_place():
    from hermes_cli.sessions_cmd_browse import _CursesBrowser

    class _StubCurses:
        KEY_UP, KEY_DOWN, KEY_ENTER, KEY_BACKSPACE, A_NORMAL, A_BOLD, A_DIM = 1, 2, 3, 4, 5, 6, 7
        error = RuntimeError

    rows = [{"id": "a", "title": "A", "pinned": 0}, {"id": "b", "title": "B", "pinned": 0}]
    toggled = []
    browser = _CursesBrowser(_StubCurses, rows, None, pin_fn=lambda sid: toggled.append(sid) or True)

    browser._handle_key(ord("p"))

    assert toggled == ["a"]
    assert rows[0]["pinned"] == 1
    assert browser.cursor == 0
