"""A launch draft is not a conversation: the CLI's launch session stays out of every listing until
the first turn is admitted, and nothing is left behind when the launch is unused.

The classic CLI opens a gateway session at startup only so its banner can name the id and inventory.
Before drafts, every such launch left an empty "Untitled" row behind ("local-<hash>"), which then sat
in /resume, the Desktop sidebar and the web session list for ever.
"""
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.usefixtures("authority_cwd_in_tmp")  # symbolic profile ids are relative homes


async def _authority(tmp_path, monkeypatch):
    from gateway import run
    from gateway.config import GatewayConfig
    from gateway.session import SessionStore
    from gateway.session_authority import initialize_session_authority

    monkeypatch.setattr(run, '_load_gateway_config',
                        lambda *_path: {'platform_toolsets': {'cli': []}, 'model': {'default': 'fixture'}})
    store = SessionStore(tmp_path / 'sessions', GatewayConfig())
    runner = SimpleNamespace(session_store=store, _session_db=store._db, adapters={}, _draining=False,
                             _cached_agent_for=lambda route: None)
    runner._adapter_for_source = lambda source: runner.adapters.get(source.platform)
    return await initialize_session_authority(runner, profile_id='fixture', instance_id='owner')


@pytest.mark.asyncio
async def test_a_launch_draft_is_hidden_until_its_first_turn(tmp_path, monkeypatch):
    from gateway.session_controls import AuthorityConnection

    authority = await _authority(tmp_path, monkeypatch)
    store = authority.persistence
    connection = AuthorityConnection(authority, object(), {'user_id': 'human', 'profile_id': 'fixture'})
    try:
        reply = await connection.dispatch({'id': 1, 'method': 'session.create', 'params': {
            'request_id': 'launch', 'source': 'cli', 'cwd': str(tmp_path), 'draft': True}})
        assert 'result' in reply, reply
        sid = reply['result']['stored_session_id']
        assert store.sessions.get(sid).hidden is True

        listed = await connection.dispatch({'id': 2, 'method': 'session.list', 'params': {'limit': 20}})
        assert [row['id'] for row in listed['result']['sessions']] == []

        await connection.dispatch({'id': 3, 'method': 'session.resume', 'params': {'session_id': sid}})
        authority._schedule_admitted = lambda *a, **k: None
        await authority.submit(connection.actor, connection.submission(
            SimpleNamespace(session_id=sid, profile_id='fixture'),
            {'text': 'hello', 'submission_id': 'first-turn'}))

        assert store.sessions.get(sid).hidden is False
        listed = await connection.dispatch({'id': 4, 'method': 'session.list', 'params': {'limit': 20}})
        assert [row['id'] for row in listed['result']['sessions']] == [sid]
    finally:
        store.close()


@pytest.mark.asyncio
async def test_a_create_without_the_flag_is_born_visible(tmp_path, monkeypatch):
    """Bot Chats, cron runs and every other client keep main's behaviour: no draft, no hiding."""
    from gateway.session_controls import AuthorityConnection

    authority = await _authority(tmp_path, monkeypatch)
    store = authority.persistence
    connection = AuthorityConnection(authority, object(), {'user_id': 'human', 'profile_id': 'fixture'})
    try:
        reply = await connection.dispatch({'id': 1, 'method': 'session.create', 'params': {
            'request_id': 'plain', 'source': 'cli', 'cwd': str(tmp_path)}})
        assert 'result' in reply, reply
        assert store.sessions.get(reply['result']['stored_session_id']).hidden is False
    finally:
        store.close()
