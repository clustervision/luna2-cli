"""
TRIX-1128: luna control sel list shows one log entry per line. The daemon joins the entries
with ;; and the CLI used to print that text as it came, wrapped at 50 characters, which cut
entries in the middle. A hostlist is sent as one request and reported by the status poller;
-R/--raw prints the log as JSON, a list for one node and an object by node name for a hostlist.
"""
import contextlib
import json
import logging

import pytest
from argparse import ArgumentParser

import luna.utils.log as luna_log

IPMI = ('   1 | 08/28/2026 | 12:15:29 | processor cpu0_status | presence detected | asserted;;'
        '   a | 08/30/2026 | 12:18:59 | power supply ps2_status | power supply ac lost | asserted;;')
REDFISH = ('[/redfish/v1/Managers/1/LogServices/Log1] id=1 created=2018-09-28T11:31:05+00:00 '
           'severity=OK name=Log Entry 1 message=Invalid Username or Password;;'
           '[/redfish/v1/Managers/1/LogServices/Log1] id=3 created=2026-05-06T10:22:35+00:00 '
           'severity=Warning name=Log Entry 3 message=[ Chassis Intru ] General Chassis Intrusion')


@pytest.fixture(autouse=True)
def _stub_logger():
    previous = luna_log.Log._Log__logger  # noqa: SLF001 - name-mangled by design
    luna_log.Log._Log__logger = logging.getLogger('luna2-cli-tests')  # noqa: SLF001
    yield
    luna_log.Log._Log__logger = previous  # noqa: SLF001


class FakeResponse():
    def __init__(self, payload):
        self.status_code = 200
        self.payload = payload
        self.content = json.dumps(payload).encode()

    def json(self):
        return self.payload


@pytest.fixture
def daemon(monkeypatch):
    import luna.control as control
    state = {'answer': None, 'asked': [], 'posted': [], 'tables': [], 'titles': []}

    def get_raw(self, uri, timeout=None):
        # one answer for every node, or one per node name
        state['asked'].append(uri)
        return state['answer'][uri.split('/')[-2]] if isinstance(state['answer'], dict) else state['answer']
    monkeypatch.setattr(control.Rest, 'get_raw', get_raw, raising=False)
    monkeypatch.setattr(control.Rest, 'post_raw',
                        lambda self, uri, payload: state['posted'].append(uri) or FakeResponse({'control': {}}),
                        raising=False)
    monkeypatch.setattr(control.Helper, 'get_hostlist', lambda self, node: node.split(','))
    monkeypatch.setattr(control.Helper, 'control_print', lambda self, *a, **k: 0)
    monkeypatch.setattr(control.Presenter, 'show_table_col',
                        lambda self, title, fields, rows: state['tables'].append((fields, rows)) or True)
    monkeypatch.setattr(control.Presenter, 'show_table',
                        lambda self, title, fields, rows: state['titles'].append(title)
                        or state['tables'].append((fields, rows)) or True)

    class NoProcess():
        def __init__(self, *a, **k):
            pass

        def start(self):
            pass

        def terminate(self):
            pass
    monkeypatch.setattr(control, 'Process', NoProcess)
    return state


def _run(system, action, node, raw=None):
    from luna.control import Control
    instance = Control.__new__(Control)
    instance.logger = luna_log.Log.get_logger()
    instance.args = {'system': system, 'action': action, 'node': node, 'raw': raw}
    instance.route = 'control'
    instance.action_timeout = 30
    return instance.action_status()


def _shown(daemon):
    """Every cell of everything printed, one string per line of a cell."""
    assert len(daemon['tables']) == 1
    _, rows = daemon['tables'][0]
    cells = [cell for row in rows for cell in (row if isinstance(row, list) else [row])]
    return [line for cell in cells for line in str(cell).split('\n')]


def test_an_ipmi_log_is_one_row_per_entry_with_a_column_per_field(daemon):
    daemon['answer'] = FakeResponse({'control': {'sel': IPMI}})
    _run('sel', 'list', 'node002')
    assert not any(';;' in line for line in _shown(daemon))
    fields, rows = daemon['tables'][0]
    assert 'node002' in daemon['titles'][0]
    assert rows == [
        ['1', '08/28/2026', '12:15:29', 'processor cpu0_status', 'presence detected', 'asserted'],
        ['a', '08/30/2026', '12:18:59', 'power supply ps2_status', 'power supply ac lost', 'asserted'],
    ]
    assert fields == ['ID', 'Date', 'Time', 'Sensor', 'Event', 'State']


def test_a_threshold_reading_stays_with_its_entry(daemon):
    entry = '   4 | 08/28/2026 | 12:15:37 | temperature cpu_temp | upper critical going high | asserted | reading 96 > threshold 95 degrees c'
    daemon['answer'] = FakeResponse({'control': {'sel': entry}})
    _run('sel', 'list', 'node002')
    _, rows = daemon['tables'][0]
    assert len(rows) == 1
    assert rows[0][-1] == 'asserted | reading 96 > threshold 95 degrees c'


def test_an_oem_record_keeps_its_text_and_the_log_keeps_its_columns(daemon):
    daemon['answer'] = FakeResponse({'control': {'sel': IPMI + ' 17e | linux kernel panic: system is d;;'}})
    _run('sel', 'list', 'node002')
    fields, rows = daemon['tables'][0]
    assert len(rows) == 3 and len(fields) == 6
    assert rows[2] == ['17e', '', '', '', 'linux kernel panic: system is d', '']


def test_a_log_that_arrives_as_one_run_of_text_is_not_forced_into_columns(daemon):
    run = IPMI.replace(';;', '')
    daemon['answer'] = FakeResponse({'control': {'sel': run}})
    _run('sel', 'list', 'node002')
    assert _shown(daemon) == ['node002', run.strip()]


def test_an_empty_log_shows_what_the_daemon_said(daemon):
    daemon['answer'] = FakeResponse({'control': {'sel': 'elist'}})
    _run('sel', 'list', 'node001')
    assert _shown(daemon) == ['node001', 'elist']


def test_a_redfish_log_is_one_row_per_entry_without_what_every_row_repeats(daemon):
    daemon['answer'] = FakeResponse({'control': {'sel': REDFISH}})
    _run('sel', 'list', 'node003')
    assert not any(';;' in line for line in _shown(daemon))
    fields, rows = daemon['tables'][0]
    assert rows == [
        ['1', '2018-09-28T11:31:05+00:00', 'OK', 'Invalid Username or Password'],
        ['3', '2026-05-06T10:22:35+00:00', 'Warning', '[ Chassis Intru ] General Chassis Intrusion'],
    ]
    assert fields == ['ID', 'Created', 'Severity', 'Message']
    assert 'node003' in daemon['titles'][0]


def test_a_second_log_service_or_a_name_of_its_own_gets_its_column(daemon):
    log = ('[/redfish/v1/Managers/1/LogServices/Log1] id=1 severity=OK name=Log Entry 1 message=one;;'
           '[/redfish/v1/Systems/1/LogServices/Sel] id=1 created=2026-05-06T10:22:35+00:00 name=Fan 2 failed')
    daemon['answer'] = FakeResponse({'control': {'sel': log}})
    _run('sel', 'list', 'node003')
    _, rows = daemon['tables'][0]
    assert not any(';;' in line for line in _shown(daemon))
    assert rows == [
        ['/redfish/v1/Managers/1/LogServices/Log1', '1', '', 'OK', 'Log Entry 1', 'one'],
        ['/redfish/v1/Systems/1/LogServices/Sel', '1', '2026-05-06T10:22:35+00:00', '', 'Fan 2 failed', ''],
    ]


def test_a_redfish_log_with_an_entry_of_another_shape_is_one_whole_entry_per_line(daemon):
    log = REDFISH + ';;[/redfish/v1/Systems/1/LogServices/Sel] no log entries'
    daemon['answer'] = FakeResponse({'control': {'sel': log}})
    _run('sel', 'list', 'node003')
    assert _shown(daemon) == ['node003'] + log.split(';;')


def test_a_failure_message_is_shown_whole(daemon):
    failure = 'Command execution failed with exit code 1: Error: Unable to establish IPMI v2 / RMCP+ session'
    daemon['answer'] = FakeResponse({'control': {'sel': failure}})
    _run('sel', 'list', 'node004')
    assert _shown(daemon) == ['node004', failure]


def test_a_hostlist_is_sent_as_one_request_and_polled(daemon, monkeypatch):
    import luna.control as control
    sent, polled = [], []
    monkeypatch.setattr(control.Rest, 'post_raw', lambda self, uri, payload: sent.append((uri, payload))
                        or FakeResponse({'control': {}, 'request_id': 'r1'}), raising=False)
    monkeypatch.setattr(control.Helper, 'dig_status',
                        lambda self, request_id, count, system: polled.append((request_id, system)))
    with contextlib.suppress(SystemExit):
        _run('sel', 'list', 'node001,node002')
    assert sent == [('control/action/sel/_list', {'control': {'sel': {'list': {'hostlist': 'node001,node002'}}}})]
    assert polled == [('r1', 'sel')] and daemon['tables'] == []


def _entries(log):
    return [entry.strip() for entry in log.split(';;') if entry.strip()]


def test_raw_with_a_hostlist_prints_one_object_by_node_name(daemon, capsys):
    """
    The hostlist request answers OK per node and no entries, so each node is asked on its own.
    """
    daemon['answer'] = {'node001': FakeResponse({'control': {'sel': IPMI}}),
                        'node002': FakeResponse({'control': {'sel': 'elist'}}),
                        'node003': FakeResponse({'control': {'sel': REDFISH}})}
    done = None
    with contextlib.suppress(SystemExit):
        done = _run('sel', 'list', 'node001,node002,node003', raw=True)
    captured = capsys.readouterr()
    assert json.loads(captured.out or 'null') == {'node001': _entries(IPMI), 'node002': [], 'node003': _entries(REDFISH)}
    assert done is True and captured.err == '' and daemon['tables'] == [] and daemon['posted'] == []
    assert daemon['asked'] == [f'control/action/sel/{node}/_list' for node in ('node001', 'node002', 'node003')]


def test_raw_with_a_hostlist_leaves_a_failing_node_out_and_exits_1(daemon, capsys):
    failure = 'Command execution failed with exit code -9:'
    daemon['answer'] = {'node001': FakeResponse({'control': {'sel': failure}}),
                        'node002': FakeResponse({'control': {'sel': REDFISH}}),
                        'node003': FakeResponse({'message': 'Node node003 not found'})}
    with pytest.raises(SystemExit) as stop:
        _run('sel', 'list', 'node001,node002,node003', raw=True)
    captured = capsys.readouterr()
    assert json.loads(captured.out or 'null') == {'node002': _entries(REDFISH)}, 'the nodes that answered, as valid JSON'
    assert captured.err.splitlines() == [f'node001: {failure}', 'node003: Node node003 not found']
    assert stop.value.code == 1 and daemon['posted'] == []


def test_clearing_a_hostlist_is_still_sent(daemon):
    _run('sel', 'clear', 'node001,node002')
    assert daemon['posted'] == ['control/action/sel/_clear']


def _sel_usage(capsys, action):
    from luna.control import Control
    parser = ArgumentParser(prog='luna')
    subparsers = parser.add_subparsers(dest='command')
    Control(parser=parser, subparsers=subparsers)
    with pytest.raises(SystemExit):
        parser.parse_args(['control', 'sel', action, '-h'])
    return capsys.readouterr().out.split('\n')[0]


def test_the_usage_of_clear_shows_its_node_as_required(capsys):
    assert _sel_usage(capsys, 'clear') == 'usage: luna control sel clear [-h] [-v] node|hostlist'
    assert _sel_usage(capsys, 'list') == 'usage: luna control sel list [-h] [-R] [-v] node|hostlist'


def test_another_system_still_wraps_a_long_message(daemon):
    daemon['answer'] = FakeResponse({'control': {'power': 'x' * 30 + ' ' + 'y' * 30}})
    _run('power', 'status', 'node001')
    assert _shown(daemon) == ['node001', 'x' * 30, 'y' * 30]


@pytest.mark.parametrize('log, count', [(IPMI, 2), (REDFISH, 2)])
def test_raw_prints_the_entries_as_a_json_list_and_no_table(daemon, capsys, log, count):
    daemon['answer'] = FakeResponse({'control': {'sel': log}})
    _run('sel', 'list', 'node002', raw=True)
    entries = [entry.strip() for entry in log.split(';;') if entry.strip()]
    assert capsys.readouterr().out == json.dumps(entries, indent=2) + '\n'
    assert daemon['tables'] == [] and len(entries) == count


def test_raw_prints_an_empty_list_for_an_empty_log(daemon, capsys):
    daemon['answer'] = FakeResponse({'control': {'sel': 'elist'}})
    assert _run('sel', 'list', 'node001', raw=True) is True
    captured = capsys.readouterr()
    assert captured.out == '[]\n' and captured.err == '' and daemon['tables'] == []


def test_raw_prints_an_empty_list_for_a_redfish_log_without_entries(daemon, capsys):
    daemon['answer'] = FakeResponse({'control': {'sel': '[/redfish/v1/Managers/1/LogServices/Log1] no log entries'}})
    assert _run('sel', 'list', 'node003', raw=True) is True
    captured = capsys.readouterr()
    assert captured.out == '[]\n' and captured.err == '' and daemon['tables'] == []


@pytest.mark.parametrize('failure', ['Command execution failed with exit code -9:',
                                     'Command execution failed with exit code 1: Error: Unable to establish IPMI v2 / RMCP+ session'])
def test_raw_sends_a_failure_to_stderr_and_exits_1(daemon, capsys, failure):
    daemon['answer'] = FakeResponse({'control': {'sel': failure}})
    with pytest.raises(SystemExit) as stop:
        _run('sel', 'list', 'node004', raw=True)
    captured = capsys.readouterr()
    assert stop.value.code == 1
    assert captured.out == '' and failure in captured.err and daemon['tables'] == []


def test_raw_sends_a_request_error_to_stderr_and_exits_1(daemon, capsys):
    daemon['answer'] = FakeResponse({'message': 'Node node004 not found'})
    with pytest.raises(SystemExit) as stop:
        _run('sel', 'list', 'node004', raw=True)
    captured = capsys.readouterr()
    assert stop.value.code == 1 and captured.out == '' and 'Node node004 not found' in captured.err


def test_without_raw_an_empty_log_and_a_failure_still_show_the_table(daemon, capsys):
    failure = 'Command execution failed with exit code -9:'
    for text in ('elist', failure):
        daemon['tables'].clear()
        daemon['answer'] = FakeResponse({'control': {'sel': text}})
        _run('sel', 'list', 'node001')
        assert _shown(daemon) == ['node001', text]
    assert capsys.readouterr().err == ''


def test_raw_is_an_option_of_list_only(capsys):
    from luna.control import Control
    parser = ArgumentParser(prog='luna')
    Control(parser=parser, subparsers=parser.add_subparsers(dest='command'))
    assert parser.parse_args(['control', 'sel', 'list', '-R', 'node001']).raw is True
    assert parser.parse_args(['control', 'sel', 'list', '--raw', 'node001']).raw is True
    assert parser.parse_args(['control', 'sel', 'list', 'node001']).raw is None
    with pytest.raises(SystemExit):
        parser.parse_args(['control', 'sel', 'clear', '-R', 'node001'])
    assert 'unrecognized arguments' in capsys.readouterr().err
