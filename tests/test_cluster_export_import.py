#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# This code is part of the TrinityX software suite
# Copyright (C) 2026  ClusterVision Solutions b.v.

"""
luna cluster export and luna cluster import move the daemon's own export between
the daemon and a file. The file is the whole cluster, secrets included, and an
import replaces every table, so what is pinned here is what must not go quietly
wrong: who may run it, what reaches the daemon, how the file is written, and that
a failure is a failure to the shell.
"""

import json
import logging
import os
import stat
import types

import pytest
import requests
import urllib3
from urllib3.exceptions import MaxRetryError, NewConnectionError, ReadTimeoutError

import luna.utils.log as luna_log

EXPORT = b'{"cluster": [{"name": "mycluster"}], "node": []}'


@pytest.fixture(autouse=True)
def _stub_logger():
    """
    The real logger opens a root-only log file; the modules only want a logger to exist.
    """
    previous = luna_log.Log._Log__logger  # noqa: SLF001 - name-mangled by design
    luna_log.Log._Log__logger = logging.getLogger('luna2-cli-tests')  # noqa: SLF001
    yield
    luna_log.Log._Log__logger = previous  # noqa: SLF001


def _answer(code, content=b'', body=None):
    content = json.dumps(body).encode() if body is not None else content
    return types.SimpleNamespace(status_code=code, content=content, text=content.decode(),
                                 json=lambda: json.loads(content))


@pytest.fixture
def daemon(monkeypatch):
    """
    A daemon that records every call and answers what the test tells it to.
    """
    import luna.cluster as cluster
    import luna.utils.helper as helper
    fake = types.SimpleNamespace(calls=[], whoami=_answer(200, body={'user': 'luna', 'id': 0}),
                                 exported=_answer(200, EXPORT),
                                 imported=_answer(201, body={'message': 'Successfully imported config'}))

    class Rest():
        def get_raw(self, route=None, uri=None, noexit=False, timeout=None, log_body=True, raise_timeout=False):
            fake.calls.append(('get', route, timeout, log_body))
            return fake.whoami if route == 'whoami' else fake.exported

        def post_raw(self, route=None, payload=None, timeout=None, raise_timeout=False):
            fake.calls.append(('post', route, payload, timeout))
            return fake.imported

    monkeypatch.setattr(cluster, 'Rest', Rest)
    monkeypatch.setattr(helper, 'Rest', Rest)
    fake.run = lambda action, archive=None, force=None: cluster.Cluster(
        args={'action': action, 'archive': archive and str(archive), 'force': force})
    return fake


def _posts(daemon):
    return [call for call in daemon.calls if call[0] == 'post']


# --- who may run it ----------------------------------------------------------

@pytest.mark.parametrize('action', ['export', 'import'])
def test_anyone_but_the_controller_account_is_refused_before_any_other_call(daemon, tmp_path, capsys, action):
    """
    The daemon admits every admin to these routes; the command is for the controller's
    own account, and says how root gets back to it.
    """
    archive = tmp_path / 'cluster.dat'
    archive.write_bytes(EXPORT)
    daemon.whoami = _answer(200, body={'user': 'alice', 'id': 7, 'admin': True})
    with pytest.raises(SystemExit) as stop:
        daemon.run(action, archive, force=True)
    assert stop.value.code == 1
    assert [call[1] for call in daemon.calls] == ['whoami'], 'nothing but the question who we are'
    assert archive.read_bytes() == EXPORT
    assert 'luna access logout' in capsys.readouterr().err


# --- export ------------------------------------------------------------------

def test_an_export_writes_the_daemons_bytes_for_the_owner_only(daemon, tmp_path, capsys):
    archive = tmp_path / 'cluster.dat'
    os.umask(0o022)
    daemon.run('export', archive)
    assert archive.read_bytes() == EXPORT, 'the answer is written as it came, not re-encoded'
    assert stat.S_IMODE(archive.stat().st_mode) == 0o600, 'the export holds the secrets of the cluster'
    assert os.listdir(tmp_path) == ['cluster.dat'], 'no partial file is left beside it'
    assert str(archive) in capsys.readouterr().out


def test_an_export_is_slow_and_secret_and_is_asked_for_that_way(daemon, tmp_path):
    daemon.run('export', tmp_path / 'cluster.dat')
    asked = [call for call in daemon.calls if call[1] == 'config/cluster/export']
    assert asked == [('get', 'config/cluster/export', 600, False)], (
        'a longer wait than a lookup, and a body that stays out of the log')


def test_an_export_without_a_file_goes_to_the_screen(daemon, tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    daemon.run('export')
    assert capsys.readouterr().out == EXPORT.decode() + '\n'
    assert os.listdir(tmp_path) == []


def test_an_existing_file_is_kept_unless_force_is_given(daemon, tmp_path, capsys):
    archive = tmp_path / 'cluster.dat'
    archive.write_text('the previous export')
    with pytest.raises(SystemExit) as stop:
        daemon.run('export', archive)
    assert stop.value.code == 1
    assert archive.read_text() == 'the previous export'
    assert 'already exists' in capsys.readouterr().err
    daemon.run('export', archive, force=True)
    assert archive.read_bytes() == EXPORT


def test_a_refused_export_fails_and_leaves_an_existing_file_alone(daemon, tmp_path, capsys):
    archive = tmp_path / 'cluster.dat'
    archive.write_text('the previous export')
    daemon.exported = _answer(404, body={'message': 'Internal error: table node could not be exported'})
    with pytest.raises(SystemExit) as stop:
        daemon.run('export', archive, force=True)
    assert stop.value.code == 1
    assert archive.read_text() == 'the previous export'
    assert os.listdir(tmp_path) == ['cluster.dat']
    assert 'table node could not be exported' in capsys.readouterr().err


@pytest.mark.parametrize('place', ['missing/cluster.dat', 'taken'])
def test_a_file_that_cannot_be_written_is_one_line_and_leaves_nothing_behind(daemon, tmp_path, capsys, place):
    (tmp_path / 'taken').mkdir()
    (tmp_path / 'taken' / 'kept').write_text('kept')
    with pytest.raises(SystemExit) as stop:
        daemon.run('export', tmp_path / place, force=True)
    assert stop.value.code == 1
    assert sorted(os.listdir(tmp_path)) == ['taken'] and os.listdir(tmp_path / 'taken') == ['kept']
    assert len(capsys.readouterr().err.strip().splitlines()) == 1


# --- import ------------------------------------------------------------------

def test_an_import_sends_the_file_and_nothing_else(daemon, tmp_path, capsys):
    """
    Every key of the body is a table name to the daemon, so nothing of the command
    line may travel with it.
    """
    archive = tmp_path / 'cluster.dat'
    archive.write_bytes(EXPORT)
    daemon.run('import', archive)
    assert _posts(daemon) == [('post', 'config/cluster/import', json.loads(EXPORT), 600)]
    assert 'imported' in capsys.readouterr().out


@pytest.mark.parametrize('code, message', [(404, 'Error importing table node. Rolling back config import'),
                                           (400, 'Invalid request: Columns are incorrect'),
                                           (200, 'an answer that is not the one an import gives')])
def test_an_import_the_daemon_does_not_confirm_fails_with_its_message(daemon, tmp_path, capsys, code, message):
    archive = tmp_path / 'cluster.dat'
    archive.write_bytes(EXPORT)
    daemon.imported = _answer(code, body={'message': message})
    with pytest.raises(SystemExit) as stop:
        daemon.run('import', archive)
    assert stop.value.code == 1
    assert message in capsys.readouterr().err


@pytest.mark.parametrize('content', [b'', b'{"cluster": [', b'\xff\xfe not text', None])
def test_a_file_that_is_not_an_export_is_refused_in_one_line_and_nothing_is_sent(daemon, tmp_path, capsys, content):
    archive = tmp_path / 'cluster.dat'
    if content is not None:
        archive.write_bytes(content)
    with pytest.raises(SystemExit) as stop:
        daemon.run('import', archive)
    assert stop.value.code == 1
    assert _posts(daemon) == []
    error = capsys.readouterr().err
    assert str(archive) in error and len(error.strip().splitlines()) == 1


# --- a daemon that does not answer in time, through the real Rest -------------

@pytest.fixture
def silent_daemon(monkeypatch, request):
    """
    The real Rest with the adapters it mounts; only the connection is replaced, by
    one that takes the request and never answers.
    """
    import luna.cluster as cluster
    import luna.utils.rest as rest
    daemon_url = f'{request.param}://controller:7050'
    monkeypatch.setattr(rest.Rest, 'get_ini_info', lambda self: ('luna', 'secret', daemon_url, 'key', 'no'))
    monkeypatch.setattr(rest.Rest, 'get_token', lambda self: 'token')
    monkeypatch.setattr(rest.DaemonLog, 'capture', lambda *given, **named: None)
    monkeypatch.setattr(cluster.Helper, 'require_rootus', lambda self: None)
    asked = []

    def never_answers(pool, conn, method, url, **named):
        asked.append((method, url))
        raise ReadTimeoutError(pool, url, 'Read timed out.')

    monkeypatch.setattr(urllib3.connectionpool.HTTPConnectionPool, '_make_request', never_answers)
    return types.SimpleNamespace(asked=asked, url=daemon_url, run=lambda action, archive: cluster.Cluster(
        args={'action': action, 'archive': str(archive), 'force': None}))


@pytest.mark.parametrize('silent_daemon', ['https', 'http'], indirect=True)
def test_an_import_that_outlasts_the_wait_fails_and_says_it_may_still_run(silent_daemon, tmp_path, capsys):
    archive = tmp_path / 'cluster.dat'
    archive.write_bytes(EXPORT)
    with pytest.raises(SystemExit) as stop:
        silent_daemon.run('import', archive)
    assert silent_daemon.asked == [('POST', '/config/cluster/import')], 'asked once and not again'
    assert 'may still be running' in capsys.readouterr().err
    assert stop.value.code == 1


@pytest.mark.parametrize('silent_daemon', ['https', 'http'], indirect=True)
def test_an_export_that_outlasts_the_wait_fails_and_writes_nothing(silent_daemon, tmp_path, capsys):
    with pytest.raises(SystemExit) as stop:
        silent_daemon.run('export', tmp_path / 'cluster.dat')
    assert silent_daemon.asked == [('GET', '/config/cluster/export')]
    assert 'Nothing is exported' in capsys.readouterr().err
    assert stop.value.code == 1 and os.listdir(tmp_path) == []


@pytest.mark.parametrize('silent_daemon', ['https'], indirect=True)
def test_a_caller_that_did_not_ask_for_the_timeout_is_answered_as_before(silent_daemon, capsys):
    from luna.utils.rest import Rest
    for call in (lambda: Rest().get_raw('config/cluster'), lambda: Rest().post_raw('config/cluster', payload={})):
        with pytest.raises(SystemExit) as stop:
            call()
        assert stop.value.code == 1
        assert f'Request Timeout while {silent_daemon.url}/config/cluster' in capsys.readouterr().err


def test_a_connection_that_failed_is_not_a_read_timeout():
    from luna.utils.rest import Rest
    refused = MaxRetryError(None, '/config/cluster/import', NewConnectionError(None, 'Connection refused'))
    assert Rest.read_timeout(requests.exceptions.ConnectionError(refused), True) is None


# --- the Rest keywords the two verbs rely on ---------------------------------

def test_the_raw_calls_take_the_callers_timeout_and_keep_a_secret_body_out_of_the_log(monkeypatch, caplog):
    from luna.utils.rest import Rest
    sent = []
    rest = Rest.__new__(Rest)
    rest.logger = logging.getLogger('luna2-cli-tests')
    rest.daemon, rest.request_timeout, rest.security = 'https://ctrl:7050', 20, False

    def send(method, url, **kwargs):
        sent.append((method, kwargs['timeout']))
        return _answer(200, b'the-secret-body')

    monkeypatch.setattr(rest, 'send', send)
    with caplog.at_level(logging.DEBUG, logger='luna2-cli-tests'):
        rest.post_raw('config/cluster/import', payload={}, timeout=600)
        rest.post_raw('config/cluster/import', payload={})
        rest.get_raw('config/cluster/export', timeout=600, log_body=False)
        assert 'the-secret-body' in caplog.text, 'the other calls log the body as before'
        caplog.clear()
        rest.get_raw('config/cluster/export', timeout=600, log_body=False)
    assert sent == [('post', 600), ('post', 20), ('get', 600), ('get', 600)]
    assert 'the-secret-body' not in caplog.text


# --- the help says what the old tool said -------------------------------------

def test_the_help_of_both_verbs_says_who_runs_it_and_what_the_file_is():
    import luna.cluster as cluster
    for text in (cluster.EXPORT_DESCRIPTION, cluster.IMPORT_DESCRIPTION):
        assert 'as root on the controller' in text and 'luna access logout' in text
        assert 'luna osimage' in text, 'the files of the images are a separate step'
    assert '--force' in cluster.EXPORT_DESCRIPTION and 'JSON' in cluster.EXPORT_DESCRIPTION


# --- the options of the verbs match their siblings and the old tool ----------

def _parsed(monkeypatch, *words):
    from argparse import ArgumentParser
    import luna.cluster as cluster
    monkeypatch.setattr(cluster.Helper, 'get_controllers', lambda self: [])
    parser = ArgumentParser(prog='luna')
    subparsers = parser.add_subparsers(dest='command')
    cluster.Cluster(parser=parser, subparsers=subparsers)
    return vars(parser.parse_args(['cluster', *words]))


def test_both_verbs_take_verbose_after_the_verb(monkeypatch):
    assert _parsed(monkeypatch, 'export', '-v')['verbose'] is True
    assert _parsed(monkeypatch, 'import', '--verbose', 'cluster.dat')['verbose'] is True
    assert _parsed(monkeypatch, 'export')['verbose'] is None


def test_export_takes_force_in_its_long_form_only(monkeypatch, capsys):
    assert _parsed(monkeypatch, 'export', '--force', 'cluster.dat')['force'] is True
    with pytest.raises(SystemExit) as stop:
        _parsed(monkeypatch, 'export', '-f', 'cluster.dat')
    assert stop.value.code == 2
    assert 'unrecognized arguments: -f' in capsys.readouterr().err
