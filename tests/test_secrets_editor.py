#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# This code is part of the TrinityX software suite
# Copyright (C) 2026  ClusterVision Solutions b.v.
"""
`luna secrets change` and `clone` with -c open the editor on the content the secret has.
"""
import argparse
import logging
import types
from base64 import b64decode, b64encode

import pytest

import luna.secrets as secrets_module
import luna.utils.helper as helper_module
from luna.utils import log as luna_log


@pytest.fixture(autouse=True)
def _stub_logger():
    previous = luna_log.Log._Log__logger  # noqa: SLF001 - name-mangled by design
    luna_log.Log._Log__logger = logging.getLogger('luna2-cli-tests')  # noqa: SLF001
    yield
    luna_log.Log._Log__logger = previous  # noqa: SLF001


@pytest.mark.parametrize('entity', [['node', 'node001'], ['group', 'compute'], ['cluster']], ids=lambda entity: entity[0])
@pytest.mark.parametrize('action, extra', [('change', []), ('clone', ['copy'])])
def test_the_editor_opens_on_the_content_of_the_secret(monkeypatch, entity, action, extra):
    """
    The daemon knows the secret at one address only, and only the content is edited.
    """
    where = '/'.join(entity)
    held = [{'name': 'krb5', 'content': b64encode(b'old').decode(), 'path': '/etc/krb5', 'owner': 'root', 'mode': '600'}]
    section = {entity[0]: held if len(entity) == 1 else {entity[1]: held}}
    shown, sent = [], []

    class Rest:
        def get_data(self, table=None, name=None, data=None):
            address = '/'.join(part for part in (table, name) if part)
            known = address == f'secrets/{where}/krb5'
            return types.SimpleNamespace(status_code=200 if known else 404,
                                         content={'config': {'secrets': section}} if known else 'not found')

        def post_data(self, table=None, name=None, data=None):
            sent.append((f'{table}/{name}', data))
            return types.SimpleNamespace(status_code=204, content='')

        def post_clone(self, table=None, name=None, data=None):
            sent.append((f'{table}/{name}', data))
            return types.SimpleNamespace(status_code=201, content='cloned')

    def editor(args):
        with open(args[1], 'r+', encoding='utf-8') as handle:
            shown.append(handle.read())
            handle.seek(0)
            handle.write('new content')
        return 0

    for module in (secrets_module, helper_module):
        monkeypatch.setattr(module, 'Rest', Rest)
    monkeypatch.setattr(helper_module.subprocess, 'call', editor)
    command = secrets_module.Secrets.__new__(secrets_module.Secrets)
    command.route, command.logger = 'secrets', logging.getLogger('luna2-cli-tests')
    parser = argparse.ArgumentParser(prog='luna')
    command.get_arguments(parser, parser.add_subparsers(dest='command'))
    command.args = vars(parser.parse_args(['secrets', action, *entity, 'krb5', *extra, '-c']))
    getattr(command, f'{action}_secrets')()

    assert shown == ['old']
    [(address, body)] = sent
    assert address == f'secrets/{where}/krb5'
    saved = body['config']['secrets'][entity[0]]
    [saved] = saved if len(entity) == 1 else saved[entity[1]]
    assert (saved['name'], b64decode(saved['content']).strip()) == ('krb5', b'new content')
    assert saved.get('newsecretname') == (extra[0] if extra else None)
