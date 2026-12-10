#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# This code is part of the TrinityX software suite
# Copyright (C) 2026  ClusterVision Solutions b.v.

"""
TRIX-1128: `luna control power` and `luna control chassis` take groups, racks and
the whole cluster as targets. What is pinned is the request that leaves the CLI:
the nodes a selector stands for, and that nothing leaves when one does not resolve.
"""

import logging
import os
import re
import types
from argparse import ArgumentParser

import hostlist
import pytest

import luna.utils.log as luna_log
from luna.utils.constant import actions

COMPLETION = os.path.join(os.path.dirname(__file__), '..', 'luna', 'addons', 'bash_completion.sh')
VERBS = [(system, action) for system in ('power', 'chassis') for action in actions(system)]
SELECTORS = ('-g', '--group', '-r', '--rack', '-a', '--all-nodes')

WHAT_IT_DOES = {
    'status': 'Collect and list the Power status of Node(s)',
    'on': 'Power On Node(s), equal to the power button',
    'off': 'Power Off Node(s), equal to the power button',
    'reset': 'Power Reset Node(s), equal to off and on',
    'cycle': 'Hard Power Cycle Node(s), equal to pulling the power cord',
    'identify': 'Switch On the identification LED of Node(s)',
    'noidentify': 'Switch Off the identification LED of Node(s)',
}

GROUPS = {'compute': ['node001', 'node002'], 'gpu': ['gpu01', 'gpu02'], 'single': ['node009']}
RACKS = {
    'rack01': [{'name': 'node003', 'type': 'node'}, {'name': 'switch01', 'type': 'switch'},
               {'name': 'pdu01', 'type': 'otherdevices'}],
    'empty01': [{'name': 'switch02', 'type': 'switch'}],
}
NODES = ['node001', 'node002', 'node003', 'gpu01', 'gpu02', 'node009']


@pytest.fixture(autouse=True)
def _stub_logger():
    previous = luna_log.Log._Log__logger  # noqa: SLF001 - name-mangled by design
    luna_log.Log._Log__logger = logging.getLogger('luna2-cli-tests')  # noqa: SLF001
    yield
    luna_log.Log._Log__logger = previous  # noqa: SLF001


def _answer(status_code, content):
    return types.SimpleNamespace(status_code=status_code, content=content)


class FakeResponse():
    status_code = 200
    content = b'accepted'

    def json(self):
        return {'control': {'power': 'on', 'chassis': 'on', 'failed': {}}}


@pytest.fixture
def daemon(monkeypatch):
    """
    A daemon that knows GROUPS, RACKS and NODES, and records every action it is sent.
    """
    import luna.control as control
    sent = {'posted': [], 'got': []}

    def get_data(self, table=None, name=None, data=None):
        if table == 'node' and not name:
            return _answer(200, {'config': {'node': {node: {} for node in NODES}}})
        if table == 'group' and name.endswith('/_member') and name[:-8] in GROUPS:
            group = name[:-8]
            return _answer(200, {'config': {'group': {group: {'members': GROUPS[group]}}}})
        if table == 'rack' and name in RACKS:
            return _answer(200, {'config': {'rack': {name: {'devices': RACKS[name]}}}})
        return _answer(404, f'{table} {name} is not available')

    def post_raw(self, uri, payload):
        sent['posted'].append({'uri': uri, 'payload': payload})
        return FakeResponse()

    def get_raw(self, uri, timeout=None):
        sent['got'].append(uri)
        return FakeResponse()

    class NoProcess():
        def __init__(self, *a, **k):
            pass

        def start(self):
            pass

        def terminate(self):
            pass

    monkeypatch.setattr(control.Rest, '__init__', lambda self: None)
    monkeypatch.setattr(control.Rest, 'get_data', get_data)
    monkeypatch.setattr(control.Rest, 'post_raw', post_raw)
    monkeypatch.setattr(control.Rest, 'get_raw', get_raw)
    monkeypatch.setattr(control.Helper, 'control_print', lambda self, *a, **k: 0)
    monkeypatch.setattr(control.Presenter, 'show_table_col', lambda self, *a, **k: True)
    monkeypatch.setattr(control, 'Process', NoProcess)
    return sent


def _luna_control(*words):
    """
    Run `luna control <words>` through the real parser. Returns the exit code, None
    when the command ran to its end.
    """
    from luna.control import Control
    parser = ArgumentParser(prog='luna')
    subparsers = parser.add_subparsers(dest='command')
    Control(parser=parser, subparsers=subparsers)
    try:
        Control(vars(parser.parse_args(['control', *words])), parser, subparsers)
    except SystemExit as stop:
        return stop.code
    return None


def _posted_nodes(sent):
    """
    The nodes of the one hostlist that was posted, and the route it went to.
    """
    assert len(sent['posted']) == 1, f"expected one posted action, got {sent['posted']}"
    request = sent['posted'][0]
    (system, by_action), = request['payload']['control'].items()
    (action, body), = by_action.items()
    assert request['uri'] == f'control/action/{system}/_{action}'
    return sorted(hostlist.expand_hostlist(body['hostlist']))


@pytest.mark.parametrize('system,action', VERBS)
@pytest.mark.parametrize('target', [('-g', 'compute'), ('-r', 'rack01,rack01', '-g', 'gpu'), ('--all-nodes',), ('-a',)])
def test_every_power_and_chassis_verb_takes_a_selector_without_a_node(daemon, system, action, target):
    assert _luna_control(system, action, *target) is None
    assert daemon['posted'] and daemon['posted'][0]['uri'] == f'control/action/{system}/_{action}'


def test_a_group_is_sent_as_its_members(daemon):
    assert _luna_control('power', 'status', '-g', 'compute') is None
    assert _posted_nodes(daemon) == ['node001', 'node002']


def test_a_rack_is_sent_as_its_nodes_only(daemon):
    assert _luna_control('power', 'status', '-r', 'rack01', '-g', 'compute') is None
    assert _posted_nodes(daemon) == ['node001', 'node002', 'node003']


def test_a_hostlist_groups_and_racks_add_up(daemon):
    assert _luna_control('power', 'off', 'node[001-002],node010', '-g', 'compute,gpu', '-r', 'rack01') is None
    assert _posted_nodes(daemon) == ['gpu01', 'gpu02', 'node001', 'node002', 'node003', 'node010']


@pytest.mark.parametrize('everything', ['--all-nodes', '-a'])
def test_the_whole_cluster_is_every_node_the_daemon_lists(daemon, everything):
    assert _luna_control('power', 'status', everything) is None
    assert _posted_nodes(daemon) == sorted(NODES)


def test_a_group_named_all_is_a_group_like_any_other(daemon, monkeypatch):
    monkeypatch.setitem(GROUPS, 'all', ['node001', 'gpu01'])
    assert _luna_control('power', 'status', '-g', 'all') is None
    assert _posted_nodes(daemon) == ['gpu01', 'node001']


@pytest.mark.parametrize('everything', ['--all-nodes', '-a'])
@pytest.mark.parametrize('beside', [('node001',), ('-g', 'compute'), ('-r', 'rack01')])
def test_all_nodes_beside_another_target_is_refused_before_anything_is_sent(daemon, capsys, beside, everything):
    assert _luna_control('power', 'off', everything, *beside) == 1
    assert 'Give --all-nodes on its own, without a node, a group or a rack' in capsys.readouterr().err
    assert daemon['posted'] == [] and daemon['got'] == []


@pytest.mark.parametrize('target,said', [
    (('-g', 'compute,nosuch'), 'Group nosuch failed: group nosuch/_member is not available'),
    (('node001', '-r', 'nosuch'), 'Rack nosuch failed: rack nosuch is not available'),
    (('-g', 'compute', '-r', 'empty01'), 'Rack empty01 has no member node'),
    (('-g', 'All'), 'Group All failed: group All/_member is not available'),
])
def test_a_selector_that_does_not_resolve_stops_before_anything_is_sent(daemon, capsys, target, said):
    assert _luna_control('power', 'off', *target) == 1
    assert said in capsys.readouterr().err
    assert daemon['posted'] == [] and daemon['got'] == []


def test_a_hostlist_that_cannot_expand_is_not_dropped_beside_a_selector(daemon, capsys):
    assert _luna_control('power', 'off', 'node[05-04]', '-g', 'compute') == 1
    assert 'node[05-04] is not a node name or a hostlist' in capsys.readouterr().err
    assert daemon['posted'] == [] and daemon['got'] == []


def test_an_unknown_rack_answered_without_a_message_is_still_named(daemon, capsys, monkeypatch):
    import luna.control as control
    monkeypatch.setattr(control.Rest, 'get_data',
                        lambda self, table=None, name=None, data=None: _answer(404, {'config': {'rack': {}}}))
    assert _luna_control('power', 'status', '-r', 'nosuch') == 1
    assert 'Rack nosuch failed: not available' in capsys.readouterr().err
    assert daemon['posted'] == [] and daemon['got'] == []


@pytest.mark.parametrize('system,action', VERBS)
def test_no_target_at_all_is_refused_with_what_to_give(daemon, capsys, system, action):
    assert _luna_control(system, action) == 1
    assert 'Give a node, a hostlist, -g <group>, -r <rack> or --all-nodes' in capsys.readouterr().err
    assert daemon['posted'] == [] and daemon['got'] == []


def test_a_selector_that_is_one_node_takes_the_single_node_route(daemon, capsys):
    assert _luna_control('chassis', 'identify', '-g', 'single') is None
    assert daemon['got'] == ['control/action/chassis/node009/_identify']
    assert daemon['posted'] == []
    assert 'Proceeding with host: node009' in capsys.readouterr().err


def test_the_resolved_hostlist_is_shown_before_it_is_sent(daemon, capsys):
    assert _luna_control('power', 'status', '-g', 'compute') is None
    assert 'Proceeding with host list: node[001-002]' in capsys.readouterr().err


def test_a_long_resolved_hostlist_is_cut_as_lpower_cuts_it(daemon, capsys, monkeypatch):
    names = [f'{prefix}{number:02d}' for prefix in 'abcdefghijklmnop' for number in (1, 3, 5)]
    monkeypatch.setitem(GROUPS, 'wide', names)
    assert _luna_control('power', 'status', '-g', 'wide') is None
    folded = hostlist.collect_hostlist(names)
    assert len(folded) > 75
    assert f'Proceeding with host list: {folded[:75]}...\n' in capsys.readouterr().err
    assert _posted_nodes(daemon) == sorted(names)


def test_without_a_selector_the_node_is_sent_as_it_was_typed(daemon, capsys):
    assert _luna_control('power', 'status', 'node002,node001,node002') is None
    assert daemon['posted'][0]['payload'] == {'control': {'power': {'status': {'hostlist': 'node002,node001,node002'}}}}
    assert 'Proceeding' not in capsys.readouterr().err


@pytest.mark.parametrize('system,action', [(s, a) for s in ('sel', 'nextboot', 'redfish') for a in actions(s)])
def test_the_other_control_systems_keep_their_required_node(daemon, system, action):
    assert _luna_control(system, action) == 2
    assert _luna_control(system, action, '-g', 'compute') == 2


@pytest.mark.parametrize('words,usage', [
    ((), 'usage: luna control [-h]'),
    (('power',), 'usage: luna control power [-h]'),
    (('chassis',), 'usage: luna control chassis [-h]'),
    (('sel',), 'usage: luna control sel [-h]'),
])
def test_a_command_without_its_verb_shows_the_usage_before_the_choices(daemon, capsys, words, usage):
    assert _luna_control(*words) is None
    out = capsys.readouterr().out
    assert 'Kindly choose from' in out
    assert out.startswith(usage) and out.index(usage) < out.index('Kindly choose from')


def _help_of(capsys, *words):
    assert _luna_control(*words, '--help') == 0
    return ' '.join(capsys.readouterr().out.split())


@pytest.mark.parametrize('system,action', VERBS)
def test_every_power_and_chassis_verb_says_what_it_does(daemon, capsys, system, action):
    said = WHAT_IT_DOES[action]
    assert said in _help_of(capsys, system, action)
    assert f'{action} {said}' in _help_of(capsys, system)


def test_the_help_of_a_verb_names_the_hostlist_forms_and_the_selectors(daemon, capsys):
    text = _help_of(capsys, 'power', 'status')
    for said in ('nodex, nodex,nodey or node[x-y]',
                 'Perform the action on every Node of these Groups, comma separated',
                 'Perform the action on every Node inside these Racks, comma separated',
                 'Perform the action on every Node of the cluster'):
        assert said in text


@pytest.mark.parametrize('system', ('power', 'chassis'))
def test_the_help_of_power_and_chassis_names_the_targets_and_where_they_go(daemon, capsys, system):
    text = _help_of(capsys, system)
    verb = 'status' if system == 'power' else 'identify'
    assert f'luna control {system} {verb} -g compute-group' in text
    for said in ('a node, a hostlist, -g GROUP, -r RACK or --all-nodes', 'after the verb'):
        assert said in text


def test_the_help_of_a_verb_leaves_the_whole_cluster_to_all_nodes(daemon, capsys):
    assert 'all stands for' not in _help_of(capsys, 'power', 'status')


def test_the_help_of_control_says_it_replaces_lpower(daemon, capsys):
    assert 'It replaces the separate lpower tool' in _help_of(capsys)


@pytest.mark.parametrize('system,action', VERBS)
def test_completion_offers_the_selectors_on_every_power_and_chassis_verb(system, action):
    with open(COMPLETION, 'r', encoding='utf-8') as handle:
        script = handle.read()
    offered = re.search(rf"^_shtab_luna_control_{system}_{action}_option_strings=\((.*)\)$", script, re.M)
    assert offered, f'no completion entry for control {system} {action}'
    assert set(SELECTORS) <= set(re.findall(r"'([^']+)'", offered.group(1)))
    for flag in ('__a', '___all_nodes'):
        assert f'_shtab_luna_control_{system}_{action}{flag}_nargs=0\n' in script
