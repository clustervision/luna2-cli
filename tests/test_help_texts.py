#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# This code is part of the TrinityX software suite
# Copyright (C) 2026  ClusterVision Solutions b.v.

"""
TRIX-2568: the CLI reference is generated from the help of every command, so whatever a
parser declares is printed there as it is. What is pinned is the shape of the declarations,
read from the source, that every control action says what it does, and what --clear takes.
"""

import argparse
import ast
import logging
import os

import pytest

import luna.utils.log as luna_log
from luna.utils.arguments import Arguments
from luna.utils.constant import actions

MODULES = os.path.join(os.path.dirname(__file__), '..', 'luna')
CONTROL_ACTIONS = [(system, action) for system in actions('control') for action in actions(system)]
COLLECTIONS = (ast.List, ast.Set, ast.Dict)


@pytest.fixture(autouse=True)
def _stub_logger():
    previous = luna_log.Log._Log__logger  # noqa: SLF001 - name-mangled by design
    luna_log.Log._Log__logger = logging.getLogger('luna2-cli-tests')  # noqa: SLF001
    yield
    luna_log.Log._Log__logger = previous  # noqa: SLF001


@pytest.fixture(autouse=True)
def _plain_help(monkeypatch):
    # argparse colours its help from Python 3.14 on, which hides where a block starts
    monkeypatch.setenv('PYTHON_COLORS', '0')


def _modules():
    """
    Every module of the CLI, as (path below luna/, syntax tree).
    """
    for folder, _, files in os.walk(MODULES):
        for name in sorted(files):
            if name.endswith('.py'):
                path = os.path.join(folder, name)
                with open(path, 'r', encoding='utf-8') as handle:
                    yield os.path.relpath(path, MODULES), ast.parse(handle.read())


def _declared_options():
    """
    Every add_argument call of the CLI, as (where, option strings, keywords).
    """
    for path, tree in _modules():
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr == 'add_argument'):
                flags = [a.value for a in node.args
                         if isinstance(a, ast.Constant) and isinstance(a.value, str)]
                yield f'{path}:{node.lineno}', flags, node.keywords


def _collection_names():
    """
    The names a module binds to a list, set or dict, such as BOOL_CHOICES.
    """
    return {target.id for _, tree in _modules() for node in tree.body
            if isinstance(node, ast.Assign) and isinstance(node.value, COLLECTIONS)
            for target in node.targets if isinstance(target, ast.Name)}


def test_a_metavar_is_text_and_never_a_list():
    names = _collection_names()
    lists = [where for where, _, keywords in _declared_options() for keyword in keywords
             if keyword.arg == 'metavar' and (
                 isinstance(keyword.value, COLLECTIONS)
                 or getattr(keyword.value, 'id', getattr(keyword.value, 'attr', None)) in names)]
    assert not lists, f'the help prints these metavars as a Python literal: {lists}'


def test_the_short_form_of_an_option_is_declared_first():
    long_first = [where for where, flags, _ in _declared_options()
                  if flags and flags[0].startswith('--')
                  and any(not flag.startswith('--') for flag in flags[1:])]
    assert not long_first, f'these options list their long form first: {long_first}'


def _control_help(capsys, *words):
    """
    The help of `luna control <words>`, in the blocks argparse separates by an empty line.
    """
    from luna.control import Control
    parser = argparse.ArgumentParser(prog='luna')
    subparsers = parser.add_subparsers(dest='command')
    Control(parser=parser, subparsers=subparsers)
    with pytest.raises(SystemExit):
        parser.parse_args(['control', *words, '--help'])
    return capsys.readouterr().out.split('\n\n')


@pytest.mark.parametrize('system,action', CONTROL_ACTIONS)
def test_every_control_action_says_what_it_does(capsys, system, action):
    listing = ' '.join(' '.join(_control_help(capsys, system)).split())
    assert f'Node(s) {action.capitalize()}' not in listing
    described = _control_help(capsys, system, action)[1]
    assert not described.startswith(('positional arguments:', 'options:'))


@pytest.fixture
def network_change():
    parser = argparse.ArgumentParser()
    Arguments().common_network_args(parser)
    return parser


@pytest.mark.parametrize('family', ['ipv4', 'ipv6'])
def test_clear_takes_an_address_family(network_change, family):
    assert network_change.parse_args(['-cl', family]).clear == family


@pytest.mark.parametrize('value', ['IPv4', 'ipv5', 'all', ''])
def test_clear_refuses_anything_else_before_it_reaches_the_daemon(network_change, value):
    with pytest.raises(SystemExit):
        network_change.parse_args(['-cl', value])
