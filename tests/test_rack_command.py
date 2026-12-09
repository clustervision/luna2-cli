"""
TRIX-1128: `luna rack`, the rack command that lrack was. What reaches the daemon
is what lrack sends: the same routes and the same bodies, one request for a whole
hostlist, and nothing at all when a placement is refused. What is printed is what
lrack prints, line for line, with the same exit codes, except where lrack carried on
past a rack that is missing, already there or unreadable, or a bound below 0 or 1.
"""
import contextlib
import json
import logging
import types
from argparse import ArgumentParser

import pytest

import luna.utils.log as luna_log
from luna.utils.constant import actions, parser_doc

RACK = {'size': 10, 'order': 'ascending', 'room': None, 'site': None, 'name': 'rack01',
        'devices': [{'name': 'node001', 'type': 'node', 'vendor': None, 'orientation': 'front',
                     'height': 1, 'position': 1}]}
INVENTORY = [{'name': 'node001', 'type': 'node', 'vendor': None, 'height': 1, 'orientation': 'front'},
             {'name': 'node002', 'type': 'node', 'vendor': None, 'height': 2, 'orientation': 'front'},
             {'name': 'node003', 'type': 'node', 'vendor': None, 'height': 1, 'orientation': 'front'},
             {'name': 'pdu01', 'type': 'otherdevices', 'vendor': None, 'height': 1, 'orientation': 'front'}]


@pytest.fixture(autouse=True)
def _stub_logger():
    previous = luna_log.Log._Log__logger  # noqa: SLF001 - name-mangled by design
    luna_log.Log._Log__logger = logging.getLogger('luna2-cli-tests')  # noqa: SLF001
    yield
    luna_log.Log._Log__logger = previous  # noqa: SLF001


def _answer(status_code, content=b''):
    return types.SimpleNamespace(status_code=status_code, content=content)


@pytest.fixture
def daemon(monkeypatch):
    """
    A daemon holding rack01 and four devices. It answers a write as the real one
    does, with 204 and no body, and records every request it gets.
    """
    import luna.rack
    import luna.utils.helper
    state = {'racks': {'rack01': json.loads(json.dumps(RACK))}, 'requests': [], 'refuse': None, 'unreadable': None}

    class FakeRest():
        def get_data(self, table=None, name=None, data=None):
            if state['unreadable']:
                return _answer(*state['unreadable'])
            if name and name.startswith('inventory'):
                return _answer(200, {'config': {'rack': {'inventory': INVENTORY}}})
            racks = {key: value for key, value in state['racks'].items() if name in (None, key)}
            return _answer(200 if racks else 404, {'config': {'rack': racks}})

        def post_data(self, table=None, name=None, data=None):
            state['requests'].append(('POST', name, data))
            return self._written(name)

        def get_delete(self, table=None, name=None):
            state['requests'].append(('DELETE', name))
            return self._written(name)

        def _written(self, name):
            if state['refuse'] and state['refuse'] in name:
                return _answer(403, 'not permitted')
            return _answer(204)

    monkeypatch.setattr(luna.rack, 'Rest', FakeRest)
    monkeypatch.setattr(luna.utils.helper, 'Rest', FakeRest)
    return state


def _parser():
    from luna.rack import Rack
    parser = ArgumentParser(prog='luna')
    Rack(parser=parser, subparsers=parser.add_subparsers(dest='command'))
    return parser


def _luna_rack(*words):
    from luna.rack import Rack
    parser = _parser()
    return Rack(vars(parser.parse_args(['rack', *words])), parser, parser._subparsers._group_actions[0])  # noqa: SLF001


def _refused(capsys, *words):
    """The one line an error prints, after the command stopped with exit code 1."""
    capsys.readouterr()
    with pytest.raises(SystemExit) as stop:
        _luna_rack(*words)
    assert stop.value.code == 1
    return capsys.readouterr().err


def _body(data):
    return {'config': {'rack': data}}


def test_the_parser_builds_without_a_daemon_and_offers_every_action(monkeypatch):
    import luna.rack
    import luna.utils.helper

    def unreachable(*args, **kwargs):
        raise AssertionError('building the parser must not reach the daemon')
    monkeypatch.setattr(luna.rack, 'Rest', unreachable)
    monkeypatch.setattr(luna.utils.helper, 'Rest', unreachable)
    try:
        parser = _parser()
    except Exception as problem:  # pylint: disable=broad-except
        pytest.fail(f'building the rack parser raised {type(problem).__name__}: {problem}')
    rack = parser._subparsers._group_actions[0].choices['rack']  # noqa: SLF001
    verbs = set(rack._subparsers._group_actions[0].choices)  # noqa: SLF001
    assert verbs == set(actions('rack'))
    assert parser_doc('rack').help


def test_every_option_has_a_help_text_and_every_verb_a_description():
    rack = _parser()._subparsers._group_actions[0].choices['rack']  # noqa: SLF001
    for verb, parser in rack._subparsers._group_actions[0].choices.items():  # noqa: SLF001
        assert parser.description, f'{verb} has no description'
        missing = [action.dest for action in parser._actions if not action.help]  # noqa: SLF001
        assert not missing, f'{verb}: {missing} have no help text'


def test_force_and_tmp_are_long_only():
    rack = _parser()._subparsers._group_actions[0].choices['rack']  # noqa: SLF001
    for verb, parser in rack._subparsers._group_actions[0].choices.items():  # noqa: SLF001
        for action in parser._actions:  # noqa: SLF001
            if action.dest in ('force', 'tmp'):
                assert action.option_strings == [f'--{action.dest}'], verb


def test_without_a_verb_the_usage_and_the_choices_are_shown(daemon, capsys):
    _luna_rack()
    out = capsys.readouterr().out
    assert out.startswith('usage: luna rack [-h]')
    assert f'Kindly choose from {actions("rack")}.' in out


def test_add_sends_the_rack_and_takes_the_answer_without_a_body(daemon, capsys):
    _luna_rack('add', 'rack02', '-s', '20', '-m', 'hall-1')
    assert daemon['requests'] == [('POST', 'rack02', _body({'rack02': {'size': 20, 'room': 'hall-1'}}))]
    assert capsys.readouterr().out == 'INFO :: rack rack02 created\n'


def test_add_refuses_an_existing_rack_and_change_a_missing_one(daemon, capsys):
    assert _refused(capsys, 'add', 'rack01', '-t', 'ams') == (
        'ERROR :: rack rack01 already exists; change it with: luna rack change rack01 ...\n')
    assert _refused(capsys, 'change', 'rack02', '-m', 'hall-1') == (
        'ERROR :: rack rack02 not found; create it first with: luna rack add rack02\n')
    assert daemon['requests'] == []


def test_a_refused_write_shows_the_answer_and_fails(daemon, capsys):
    daemon['refuse'] = 'rack02'
    assert _refused(capsys, 'add', 'rack02') == 'ERROR :: not permitted\n'
    assert _refused(capsys, 'remove', 'rack02') == 'ERROR :: not permitted\n'


def test_change_sends_only_what_was_given(daemon, capsys):
    _luna_rack('change', 'rack01', '-s', '12', '-d', 'descending')
    assert daemon['requests'] == [('POST', 'rack01', _body({'rack01': {'size': 12, 'order': 'descending'}}))]
    assert capsys.readouterr().out == 'INFO :: rack rack01 updated\n'


def test_change_without_an_option_is_an_error(daemon, capsys):
    assert _refused(capsys, 'change', 'rack01') == (
        'ERROR :: nothing to change; supply at least one of --size/--order/--room/--site\n')
    assert daemon['requests'] == []


def test_rename_and_remove(daemon, capsys):
    _luna_rack('rename', 'rack01', 'rack09')
    _luna_rack('remove', 'rack01')
    assert daemon['requests'] == [
        ('POST', 'rack01', _body({'rack01': {'newrackname': 'rack09'}})),
        ('DELETE', 'rack01')]
    assert capsys.readouterr().out == 'INFO :: rack rack01 renamed to rack09\nINFO :: rack rack01 removed\n'


def test_place_sends_one_request_for_a_hostlist(daemon, capsys):
    _luna_rack('place', 'node[002-003]', '-r', 'rack01')
    assert daemon['requests'] == [('POST', 'rack01', _body({'rack01': {'devices': [
        {'name': 'node002', 'type': 'node', 'position': 2, 'height': 2},
        {'name': 'node003', 'type': 'node', 'position': 4, 'height': 1}]}}))]
    assert capsys.readouterr().out == ('INFO :: placed node002 at U2 (2U) in rack01\n'
                                       'INFO :: placed node003 at U4 (1U) in rack01\n')


def test_place_with_a_position_height_and_orientation(daemon):
    _luna_rack('place', 'pdu01', '-r', 'rack01', '-p', '9', '-H', '2', '-o', 'back')
    assert daemon['requests'][0][2] == _body({'rack01': {'devices': [
        {'name': 'pdu01', 'type': 'otherdevices', 'position': 9, 'height': 2, 'orientation': 'back'}]}})


@pytest.mark.parametrize('words, line', [
    (('place', 'node002', '-r', 'rack01', '-p', '1'),
     "node002 at U1 overlaps ['node001']; use --force to override"),
    (('place', 'node002', '-r', 'rack01', '-p', '10'),
     'node002 (2U at U10) does not fit rack rack01 (size 10U); placement declined'),
    (('place', 'node002', '-r', 'rack01', '-H', '11'), 'no free 11U slot for node002 in rack rack01 (size 10U)'),
    (('place', 'node[', '-r', 'rack01'), 'node[ is not a valid host/device list'),
    (('place', 'node009', '-r', 'rack01'), 'node009 is not a known device in the inventory'),
    (('place', 'node002', '-r', 'rack02'), 'rack rack02 not found; create it first with: luna rack add rack02'),
    (('resize', 'node[002-003]', '-H', '0'), 'node002 (node) is not allowed to have 0 height'),
    (('resize', 'node002,node009', '-H', '2'), 'node009 is not a known device in the inventory'),
    (('orient', 'node009', '-o', 'back'), 'node009 is not a known device in the inventory'),
    (('unplace', 'node009'), 'node009 is not a known device in the inventory'),
    (('place', 'pdu01', '-r', 'rack01', '-p', '11', '-H', '0'),
     'pdu01 (0U at U11) does not fit rack rack01 (size 10U); placement declined'),
    (('place', 'node002', '-r', 'rack01', '-H', '-1'), '--height must be at least 0'),
    (('place', 'node002', '-r', 'rack01', '-p', '0'), '--position must be at least 1'),
    (('resize', 'pdu01', '-H', '-1'), '--height must be at least 0'),
    (('add', 'rack02', '-s', '0'), '--size must be at least 1'),
    (('change', 'rack01', '-s', '-4'), '--size must be at least 1'),
])
def test_nothing_is_sent_when_a_placement_is_refused(daemon, capsys, words, line):
    assert _refused(capsys, *words) == f'ERROR :: {line}\n'
    assert daemon['requests'] == []


def test_a_0u_device_keeps_its_height(daemon, monkeypatch, capsys):
    monkeypatch.setitem(INVENTORY[3], 'height', 0)
    _luna_rack('place', 'pdu01', '-r', 'rack01', '-p', '5')
    assert daemon['requests'] == [('POST', 'rack01', _body({'rack01': {'devices': [
        {'name': 'pdu01', 'type': 'otherdevices', 'position': 5, 'height': 0}]}}))]
    assert capsys.readouterr().out == 'INFO :: placed pdu01 at U5 (0U) in rack01\n'
    _luna_rack('inventory')
    assert '| pdu01   | otherdevices | -      | 0          | front       |' in capsys.readouterr().out


def test_a_0u_device_is_placed_inside_a_descending_rack(daemon):
    daemon['racks']['rack01']['order'] = 'descending'
    _luna_rack('place', 'pdu01', '-r', 'rack01', '-H', '0')
    assert daemon['requests'][0][2]['config']['rack']['rack01']['devices'][0]['position'] == 10


def test_a_layout_with_a_0u_device_imports_again(daemon, tmp_path, capsys):
    pdu = {'name': 'pdu01', 'type': 'otherdevices', 'vendor': None, 'orientation': 'front', 'height': 0, 'position': 1}
    daemon['racks']['rack01']['devices'].append(pdu)
    target = tmp_path / 'layout.json'
    _luna_rack('export', str(target), '-r', 'rack01')
    capsys.readouterr()
    with contextlib.suppress(SystemExit):
        _luna_rack('import', str(target))
    assert capsys.readouterr().err == ''
    assert daemon['requests'] == [('POST', 'rack01', _body({'rack01': daemon['racks']['rack01']}))]


@pytest.mark.parametrize('status', [401, 403, 500])
def test_an_unreadable_rack_is_an_error_not_an_absence(daemon, capsys, status):
    daemon['unreadable'] = (status, 'not permitted')
    for words in [('list',), ('show',), ('show', 'rack01'), ('inventory',), ('pool',), ('export',),
                  ('export', '-r', 'rack01'), ('place', 'node002', '-r', 'rack01'),
                  ('add', 'rack02'), ('change', 'rack01', '-s', '12')]:
        assert _refused(capsys, *words) == 'ERROR :: not permitted\n', words
    assert daemon['requests'] == []


def test_place_over_another_device_when_forced(daemon):
    _luna_rack('place', 'node002', '-r', 'rack01', '-p', '1', '--force')
    assert len(daemon['requests']) == 1


def test_unplace_asks_per_device_and_stops_at_the_first_failure(daemon, capsys):
    _luna_rack('unplace', 'node[001-002]')
    assert daemon['requests'] == [('DELETE', 'inventory/node001/type/node'), ('DELETE', 'inventory/node002/type/node')]
    assert capsys.readouterr().out == 'INFO :: node001 returned to the pool\nINFO :: node002 returned to the pool\n'
    daemon['requests'].clear()
    daemon['refuse'] = 'node002'
    with pytest.raises(SystemExit):
        _luna_rack('unplace', 'node[001-003]')
    assert [request[1] for request in daemon['requests']] == ['inventory/node001/type/node', 'inventory/node002/type/node']
    shown = capsys.readouterr()
    assert shown.out == 'INFO :: node001 returned to the pool\n' and shown.err == 'ERROR :: not permitted\n'
    daemon['requests'].clear()
    daemon['refuse'] = None
    with pytest.raises(SystemExit):
        _luna_rack('unplace', 'node001,node009,node002')
    assert daemon['requests'] == [('DELETE', 'inventory/node001/type/node')]


def test_resize_and_orient_send_the_inventory_in_one_request(daemon, capsys):
    _luna_rack('resize', 'node[002-003]', '-H', '3')
    _luna_rack('resize', 'pdu01', '-H', '0')
    _luna_rack('orient', 'node002', '-o', 'back')
    assert daemon['requests'] == [
        ('POST', 'inventory', _body({'inventory': [{'name': 'node002', 'type': 'node', 'height': 3},
                                                   {'name': 'node003', 'type': 'node', 'height': 3}]})),
        ('POST', 'inventory', _body({'inventory': [{'name': 'pdu01', 'type': 'otherdevices', 'height': 0}]})),
        ('POST', 'inventory', _body({'inventory': [{'name': 'node002', 'type': 'node', 'orientation': 'back'}]}))]
    assert capsys.readouterr().out == ('INFO :: node002 height set to 3U\nINFO :: node003 height set to 3U\n'
                                       'INFO :: pdu01 height set to 0U\nINFO :: node002 orientation set to back\n')


def test_list_and_inventory_print_the_tables_of_lrack(daemon, capsys):
    _luna_rack('list')
    _luna_rack('pool')
    out = capsys.readouterr().out
    assert '| name   | site | room | size (U) | used (U) | free (U) | devices |' in out
    assert '| rack01 | -    | -    | 10       | 1        | 9        | 1       |' in out
    assert '| pdu01   | otherdevices | -      | 1          | front       |' in out
    _luna_rack('list', '-R')
    assert json.loads(capsys.readouterr().out) == _body({'rack01': RACK})
    daemon['racks'].clear()
    _luna_rack('list')
    _luna_rack('show')
    assert capsys.readouterr().out == 'INFO :: no racks defined\nINFO :: no racks defined\n'


def test_show_warns_about_a_rack_that_does_not_exist_and_carries_on(daemon, capsys):
    _luna_rack('show', 'rack02', 'rack01')
    shown = capsys.readouterr()
    assert 'rack01' in shown.out and shown.err == 'WARNING :: rack rack02 not found\n'
    assert _refused(capsys, 'show', 'rack02') == 'ERROR :: rack rack02 not found\n'


def test_ctrl_c_ends_a_verb_as_it_ends_lrack(daemon, monkeypatch, capsys):
    import luna.rack

    def interrupted(self):
        raise KeyboardInterrupt
    monkeypatch.setattr(luna.rack.Rack, 'list_rack', interrupted)
    with pytest.raises(SystemExit) as stop:
        _luna_rack('list')
    assert stop.value.code == 130
    assert capsys.readouterr().err == '\nKeyboard Interrupted.\n'


def test_export_writes_the_file_lrack_writes(daemon, tmp_path, capsys):
    target = tmp_path / 'layout.json'
    _luna_rack('export', str(target))
    layout = _body({'rack01': RACK, 'inventory': INVENTORY})
    assert target.read_text(encoding='utf-8') == json.dumps(layout, indent=4) + '\n'
    assert capsys.readouterr().out == f'INFO :: exported to {target}\n'
    assert _refused(capsys, 'export', str(target)) == f'ERROR :: {target} already exists; use --force to overwrite\n'
    _luna_rack('export', str(target), '--force', '-r', 'rack01')
    assert json.loads(target.read_text(encoding='utf-8')) == _body({'rack01': RACK})
    capsys.readouterr()
    _luna_rack('export')
    assert capsys.readouterr().out == json.dumps(layout, indent=4) + '\n'
    assert _refused(capsys, 'export', '-r', 'rack02') == 'ERROR :: rack rack02 not found\n'


def test_import_sends_back_what_export_wrote(daemon, tmp_path, capsys):
    daemon['racks']['rack01'].update(owners='root', usergroups='ops', access='rwxr-x---')
    target = tmp_path / 'layout.json'
    _luna_rack('export', str(target))
    exported = json.loads(target.read_text(encoding='utf-8'))['config']['rack']['rack01']
    assert not {'owners', 'usergroups', 'access'} & set(exported)
    assert exported == RACK
    capsys.readouterr()
    _luna_rack('import', str(target))
    assert daemon['requests'] == [('POST', 'inventory', _body({'inventory': INVENTORY})),
                                  ('POST', 'rack01', _body({'rack01': RACK}))]
    assert capsys.readouterr().out == 'INFO :: imported inventory (4 devices)\nINFO :: imported rack rack01\n'
    daemon['refuse'] = 'rack01'
    assert _refused(capsys, 'import', str(target)) == 'ERROR :: rack01: not permitted\n'


def test_import_refuses_a_layout_before_anything_is_sent(daemon, tmp_path, capsys):
    clash = dict(RACK, devices=RACK['devices'] + [{'name': 'node002', 'type': 'node', 'height': 2, 'position': 1}])
    tall = dict(RACK, devices=[{'name': 'node003', 'type': 'node', 'height': 2, 'position': 10}])
    target = tmp_path / 'layout.json'
    target.write_text(json.dumps(_body({'rack00': RACK, 'rack01': clash, 'inventory': INVENTORY})), encoding='utf-8')
    assert _refused(capsys, 'import', str(target)) == (
        "ERROR :: rack01: node002 overlaps ['node001']; use --force to override\n")
    assert daemon['requests'] == []
    _luna_rack('import', str(target), '--force')
    assert [request[1] for request in daemon['requests']] == ['inventory', 'rack00', 'rack01']
    daemon['requests'].clear()
    target.write_text(json.dumps(_body({'rack00': tall})), encoding='utf-8')
    assert _refused(capsys, 'import', str(target), '--force') == (
        'ERROR :: rack00: node003 (2U at U10) does not fit rack (size 10U); import declined\n')
    assert daemon['requests'] == []


def test_import_refuses_a_file_without_a_layout(daemon, tmp_path, capsys):
    target = tmp_path / 'layout.json'
    missing = tmp_path / 'missing.json'
    assert _refused(capsys, 'import', str(missing)) == f'ERROR :: {missing} does not exist\n'
    target.write_text('not json', encoding='utf-8')
    assert _refused(capsys, 'import', str(target)).startswith(f'ERROR :: {target} is not valid JSON: ')
    for content in ['[]', '{}', '{"config": {"rack": {}}}']:
        target.write_text(content, encoding='utf-8')
        assert _refused(capsys, 'import', str(target)) == f'ERROR :: no rack data found in {target}\n'
    assert daemon['requests'] == []
