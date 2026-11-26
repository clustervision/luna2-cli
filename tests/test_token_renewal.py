#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# This code is part of the TrinityX software suite
# Copyright (C) 2026  ClusterVision Solutions b.v.

"""
A login without a stored password (TRIX-2460).

luna access login uses the password once and writes none. From then on the token held is
exchanged for a new one; a password is used again only when the daemon cannot renew, and
asked for only when it refuses. Root's controller file keeps logging in with its password.
"""
import logging
import os
import stat
import sys
import time
import types

import pytest
from jwt import encode

import luna.utils.log as luna_log

REFUSED_BY_AN_OLDER_DAEMON = 'Username Is Required'


@pytest.fixture(autouse=True)
def _stub_logger():
    luna_log.Log._Log__logger = logging.getLogger('test')


@pytest.fixture
def home(tmp_path, monkeypatch):
    """
    A home directory of our own, a controller ini we control, and nobody at the keyboard.
    """
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    monkeypatch.delenv('_ARGCOMPLETE', raising=False)
    os.makedirs(tmp_path / 'home' / '.luna', mode=0o700)
    controller_ini = tmp_path / 'controller' / 'luna.ini'
    os.makedirs(controller_ini.parent)
    controller_ini.write_text('[API]\nUSERNAME = luna\nPASSWORD = luna\nENDPOINT = ctrl:7050\n'
                              'PROTOCOL = https\nVERIFY_CERTIFICATE = no\n')
    import luna.utils.rest as rest
    import luna.access as access
    monkeypatch.setattr(rest, 'INI_FILE', str(controller_ini))
    monkeypatch.setattr(rest, 'TOKEN_FILE', str(tmp_path / 'controller' / 'token.txt'))
    monkeypatch.setattr(access, 'INI_FILE', str(controller_ini))
    monkeypatch.setattr(rest, 'getpass', lambda prompt='': pytest.fail(f'asked for a password: {prompt}'), raising=False)
    monkeypatch.setattr(sys, 'stdin', types.SimpleNamespace(isatty=lambda: False))
    return types.SimpleNamespace(controller_ini=controller_ini,
                                 controller_token=tmp_path / 'controller' / 'token.txt',
                                 user_ini=tmp_path / 'home' / '.luna' / 'luna.ini',
                                 user_token=tmp_path / 'home' / '.luna' / 'token')


def _own_login(home, password=None):
    """The person's own file: as login writes it now, or with the password an earlier version left."""
    stored = f'PASSWORD = {password}\n' if password else ''
    home.user_ini.write_text(f'[API]\nUSERNAME = alice\n{stored}ENDPOINT = ctrl:7050\nPROTOCOL = https\n'
                             'VERIFY_CERTIFICATE = no\n\n[DISPLAY]\nSHOW_RBAC = no\n')
    os.chmod(home.user_ini, 0o600)
    home.user_token.write_text(encode({'id': 7, 'exp': int(time.time()) - 10}, 'a-key-the-client-does-not-have', 'HS256'))
    return home.user_token.read_text()


def _rest():
    from luna.utils.rest import Rest
    try:
        return Rest()
    except SystemExit:
        pytest.fail('the credential file was refused')


def _daemon(monkeypatch, renews=True, refusal='This login is too old to be renewed, log in with your password'):
    """
    POST /token of a daemon: a login answers 'by-password'; a renewal answers 'renewed', or
    is refused the way a daemon that renews, or one from before renewal, refuses it.
    """
    import luna.utils.rest as rest
    posted = []

    def post(self, url, **kwargs):
        assert url.endswith('/token'), url
        posted.append(kwargs['json'])
        if 'token' in kwargs['json']:
            body, code = ({'token': 'renewed'}, 201) if renews is True else ({'message': refusal}, 401)
        else:
            body, code = {'token': 'by-password'}, 201
        return types.SimpleNamespace(status_code=code, content=b'{}', json=lambda: body)
    monkeypatch.setattr(rest.Session, 'post', post)
    return posted


# ── logging in ──────────────────────────────────────────────────────────────

def test_login_uses_the_password_once_and_writes_none(home, monkeypatch):
    from luna.access import Access
    import luna.access as access
    posted = _daemon(monkeypatch)
    monkeypatch.setattr(access, 'getpass', lambda prompt='': 'typed')
    monkeypatch.setattr(os, 'geteuid', lambda: 1000)
    Access(args={'action': 'login', 'username': 'alice'})
    assert 'typed' not in home.user_ini.read_text() and 'password' not in home.user_ini.read_text().lower()
    assert posted == [{'username': 'alice', 'password': 'typed'}]
    assert home.user_token.read_text() == 'by-password'
    assert stat.S_IMODE(os.stat(home.user_ini).st_mode) == 0o600


# ── renewing ────────────────────────────────────────────────────────────────

def test_an_expired_token_is_renewed_with_the_token_itself(home, monkeypatch):
    held = _own_login(home, password='left-behind')
    posted = _daemon(monkeypatch)
    assert _rest().get_token() == 'renewed'
    assert posted == [{'token': held}], 'the token is exchanged; no password is sent'
    assert home.user_token.read_text() == 'renewed'


def test_a_login_file_without_a_password_renews(home, monkeypatch):
    held = _own_login(home)
    posted = _daemon(monkeypatch)
    assert _rest().get_token() == 'renewed' and posted == [{'token': held}]


def test_a_token_the_daemon_refuses_mid_command_is_renewed_and_the_call_resent(home, monkeypatch):
    _own_login(home, password='left-behind')
    held = encode({'id': 7, 'exp': int(time.time()) + 600}, 'a-key-the-client-does-not-have', 'HS256')
    home.user_token.write_text(held)
    posted = _daemon(monkeypatch)
    rest = _rest()
    sent = []

    def get(url, **kwargs):
        sent.append(kwargs['headers']['x-access-tokens'])
        return types.SimpleNamespace(status_code=401 if len(sent) == 1 else 200, content=b'{}', json=lambda: {})
    monkeypatch.setattr(rest.session, 'get', get)
    assert rest.send('get', 'https://ctrl:7050/config/node').status_code == 200
    assert sent == [held, 'renewed'] and posted == [{'token': held}]


def test_a_password_left_by_an_earlier_version_is_removed_at_the_first_renewal(home, monkeypatch):
    _own_login(home, password='left-behind')
    _daemon(monkeypatch)
    _rest().get_token()
    text = home.user_ini.read_text().lower()
    assert 'password' not in text and 'left-behind' not in text
    assert 'username = alice' in text and 'endpoint = ctrl:7050' in text and 'verify_certificate = no' in text
    assert '[display]' in text and 'show_rbac = no' in text, 'the other sections are kept'
    assert stat.S_IMODE(os.stat(home.user_ini).st_mode) == 0o600
    assert sorted(os.listdir(home.user_ini.parent)) == ['luna.ini', 'token'], 'nothing is left beside it'


# ── when the daemon does not renew ──────────────────────────────────────────

def test_a_daemon_from_before_renewal_gets_the_stored_password(home, monkeypatch):
    held = _own_login(home, password='left-behind')
    posted = _daemon(monkeypatch, renews=False, refusal=REFUSED_BY_AN_OLDER_DAEMON)
    assert _rest().get_token() == 'by-password'
    assert posted == [{'token': held}, {'username': 'alice', 'password': 'left-behind'}]
    assert 'password = left-behind' in home.user_ini.read_text().lower(), 'still needed while that daemon runs'


def test_a_refused_renewal_does_not_fall_back_to_a_stored_password(home, monkeypatch, capsys):
    held = _own_login(home, password='left-behind')
    posted = _daemon(monkeypatch, renews=False)
    with pytest.raises(SystemExit):
        _rest().get_token()
    assert posted == [{'token': held}]
    err = capsys.readouterr().err
    assert 'too old to be renewed' in err and 'run luna access login' in err


@pytest.mark.parametrize('refusal', ['The user of this token does not exist any more', REFUSED_BY_AN_OLDER_DAEMON])
def test_without_a_password_and_nobody_to_ask_the_person_is_sent_to_log_in(home, monkeypatch, capsys, refusal):
    held = _own_login(home)
    posted = _daemon(monkeypatch, renews=False, refusal=refusal)
    rest = _rest()
    with pytest.raises(SystemExit):
        rest.get_token()
    assert posted == [{'token': held}]
    err = capsys.readouterr().err
    assert 'run luna access login' in err and REFUSED_BY_AN_OLDER_DAEMON not in err, err
    assert home.user_token.read_text() == held


def test_at_a_terminal_the_password_is_asked_for_and_not_written(home, monkeypatch):
    import luna.utils.rest as rest
    held = _own_login(home)
    posted = _daemon(monkeypatch, renews=False)
    asked = []
    monkeypatch.setattr(sys, 'stdin', types.SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr(rest, 'getpass', lambda prompt='': asked.append(prompt) or 'typed', raising=False)
    assert _rest().get_token() == 'by-password'
    assert posted == [{'token': held}, {'username': 'alice', 'password': 'typed'}]
    assert len(asked) == 1 and 'too old to be renewed' in asked[0] and 'alice' in asked[0]
    assert 'password' not in home.user_ini.read_text().lower()


def test_a_completion_never_asks_for_a_password(home, monkeypatch):
    held = _own_login(home)
    posted = _daemon(monkeypatch, renews=False)
    monkeypatch.setattr(sys, 'stdin', types.SimpleNamespace(isatty=lambda: True))
    monkeypatch.setenv('_ARGCOMPLETE', '1')
    rest = _rest()
    with pytest.raises(SystemExit):
        rest.get_token()
    assert posted == [{'token': held}]


# ── root on the controller ──────────────────────────────────────────────────

def test_the_controller_account_logs_in_with_its_password_as_before(home, monkeypatch):
    """Not a renewal: the controller file holds the account the daemon itself is configured with."""
    before = home.controller_ini.read_text()
    home.controller_token.write_text(encode({'id': 0, 'exp': int(time.time()) - 10}, 'k', 'HS256'))
    posted = _daemon(monkeypatch)
    rest = _rest()
    assert rest.ini_file == str(home.controller_ini)
    assert rest.get_token() == 'by-password'
    assert posted == [{'username': 'luna', 'password': 'luna'}]
    assert home.controller_ini.read_text() == before and home.controller_token.read_text() == 'by-password'
