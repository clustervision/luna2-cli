"""
TRIX-1128: the rack layout arithmetic and drawings behind `luna rack`. One check
decides whether a device fits a rack, for a typed placement and for an imported
file alike, and the elevations follow the Rack View: ascending draws U1 on the top
line, descending on the bottom one. A refusal carries its reason and facts, so the
command can word it as lrack does.
"""
import json
import os

import pytest

from luna.utils import racklayout

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fixtures', 'racks')


def _device(name, position=None, height=1, kind='node'):
    return {'name': name, 'type': kind, 'position': position, 'height': height}


@pytest.fixture
def racks():
    with open(os.path.join(FIXTURES, 'layout.json'), encoding='utf-8') as handle:
        return json.load(handle)['config']['rack']


def _golden(name):
    with open(os.path.join(FIXTURES, f'{name}.txt'), encoding='utf-8') as handle:
        return handle.read()


def test_occupancy_maps_every_u_of_a_placed_device():
    devices = [_device('a', 1), _device('b', 3, 2), _device('unplaced'), _device('c', 9, None)]
    slots = racklayout.occupancy(devices)
    assert {unit: device['name'] for unit, device in slots.items()} == {1: 'a', 3: 'b', 4: 'b', 9: 'c'}
    assert sorted(racklayout.occupancy(devices, ignore={'b'})) == [1, 9]


@pytest.mark.parametrize('taken, height, size, order, start', [
    ([], 1, 4, 'ascending', 1),
    ([1, 2], 1, 4, 'ascending', 3),
    ([1, 3], 2, 4, 'ascending', None),
    ([1, 3], 2, 5, 'ascending', 4),
    ([], 2, 4, 'descending', 3),
    ([4], 2, 4, 'descending', 2),
    ([1, 2, 3, 4], 1, 4, 'ascending', None),
    ([], 5, 4, None, None),
    ([1], 0, 4, 'ascending', 1),
    ([], 0, 4, 'descending', 4),
])
def test_find_free_follows_the_numbering_order(taken, height, size, order, start):
    assert racklayout.find_free(dict.fromkeys(taken, {}), height, size, order) == start


@pytest.mark.parametrize('start, height, force, refusal', [
    (1, 1, False, None),
    (9, 2, False, None),
    (0, 1, False, 'fit'),
    (10, 2, False, 'fit'),
    (10, 2, True, 'fit'),
    (4, 2, False, 'overlap'),
    (4, 2, True, None),
    (5, 0, False, None),
    (11, 0, False, 'fit'),
])
def test_claim_refuses_what_does_not_fit_or_overlaps(start, height, force, refusal):
    slots = {5: _device('placed', 5)}
    device = _device('new', start, height)
    if refusal:
        with pytest.raises(racklayout.Refused) as stop:
            racklayout.claim(slots, device, start, height, 10, force)
        assert (stop.value.reason, stop.value.name, stop.value.start, stop.value.height) == (refusal, 'new', start, height)
        assert list(slots) == [5], 'a refused device must not take a position'
    else:
        racklayout.claim(slots, device, start, height, 10, force)
        assert all(slots[unit] is device for unit in range(start, start + height))


def _inventory(*devices):
    return {device['name']: device for device in devices}


def test_placement_stacks_from_a_position():
    rack = {'size': 10, 'devices': [_device('old', 1)]}
    inventory = _inventory(_device('a', height=2), _device('b'))
    placed = racklayout.plan_placement(rack, ['a', 'b'], inventory, position=4, orientation='back')
    assert placed == [
        {'name': 'a', 'type': 'node', 'position': 4, 'height': 2, 'orientation': 'back'},
        {'name': 'b', 'type': 'node', 'position': 6, 'height': 1, 'orientation': 'back'},
    ]


def test_placement_fills_free_slots_in_the_order_of_the_rack():
    inventory = _inventory(_device('a', height=2), _device('b'))
    ascending = racklayout.plan_placement({'size': 6, 'devices': [_device('old', 2)]}, ['a', 'b'], inventory)
    assert [(d['name'], d['position']) for d in ascending] == [('a', 3), ('b', 1)]
    descending = racklayout.plan_placement({'size': 6, 'order': 'descending', 'devices': []}, ['a', 'b'], inventory)
    assert [(d['name'], d['position']) for d in descending] == [('a', 5), ('b', 4)]


def test_a_device_that_moves_does_not_clash_with_itself():
    rack = {'size': 4, 'devices': [_device('a', 1, 2)]}
    placed = racklayout.plan_placement(rack, ['a'], _inventory(_device('a', height=2)), position=2)
    assert placed[0]['position'] == 2


@pytest.mark.parametrize('names, options, reason, facts', [
    (['a'], {'position': 1}, 'overlap', {'name': 'a', 'start': 1, 'clash': ['old']}),
    (['b'], {'position': 4, 'height': 2}, 'fit', {'name': 'b', 'start': 4, 'height': 2}),
    (['c'], {}, 'full', {'name': 'c', 'height': 3}),
    (['b', 'nosuch'], {}, 'unknown', {'name': 'nosuch'}),
    (['c', 'nosuch'], {}, 'full', {'name': 'c'}),
])
def test_placement_refusals_carry_the_first_reason_and_its_facts(names, options, reason, facts):
    rack = {'size': 4, 'devices': [_device('old', 2)]}
    inventory = _inventory(_device('a', height=2), _device('b'), _device('c', height=3))
    with pytest.raises(racklayout.Refused) as stop:
        racklayout.plan_placement(rack, names, inventory, **options)
    assert stop.value.reason == reason
    assert {key: getattr(stop.value, key) for key in facts} == facts


def test_a_forced_placement_may_overlap():
    rack = {'size': 4, 'devices': [_device('old', 2)]}
    assert racklayout.plan_placement(rack, ['a'], _inventory(_device('a', height=2)), position=1, force=True)


def test_a_layout_is_checked_device_by_device():
    racklayout.check_layout({'size': 4, 'devices': [_device('a', 1, 2), _device('b', 3), _device('pool')]})
    with pytest.raises(racklayout.Refused) as stop:
        racklayout.check_layout({'size': 4, 'devices': [_device('a', 1, 2), _device('b', 2)]})
    assert (stop.value.reason, stop.value.name, stop.value.clash) == ('overlap', 'b', ['a'])
    racklayout.check_layout({'size': 4, 'devices': [_device('a', 1, 2), _device('b', 2)]}, force=True)
    with pytest.raises(racklayout.Refused) as stop:
        racklayout.check_layout({'devices': [_device('a', 42, 2)]})
    assert (stop.value.reason, stop.value.start, stop.value.height) == ('fit', 42, 2)


@pytest.mark.parametrize('count, named, flags, mode', [
    (1, False, {}, 'full'),
    (1, True, {'full': True}, 'full'),
    (3, False, {}, 'columns'),
    (6, False, {}, 'summary'),
    (6, True, {}, 'columns'),
    (6, False, {'full': True}, 'columns'),
    (1, True, {'summary': True}, 'summary'),
    (1, True, {'per_unit': True}, 'map'),
])
def test_show_picks_the_view_by_the_number_of_racks(count, named, flags, mode):
    assert racklayout.show_mode(count, named, **flags) == mode


@pytest.mark.parametrize('order, top, bottom', [('ascending', 1, 4), (None, 1, 4), ('descending', 4, 1)])
def test_ascending_draws_u1_on_the_top_line_as_the_rack_view_does(order, top, bottom):
    rack = {'size': 4, 'order': order, 'devices': []}
    full = [int(line.split('│')[0]) for line in racklayout.render_rack('r', rack).splitlines() if '│' in line]
    panel = [int(line.split('│')[0]) for line in racklayout.render_panel('r', rack)[0] if '│' in line]
    assert (full[0], full[-1]) == (top, bottom)
    assert (panel[0], panel[-1]) == (top, bottom)


def test_the_views_match_their_goldens(racks):
    assert racklayout.render_rack('rack01', racks['rack01']) + '\n' == _golden('full')
    assert racklayout.render_rack('rack02', racks['rack02']) + '\n' == _golden('full-descending')
    assert racklayout.render_columns(racks, width=100) + '\n' == _golden('columns')
    assert racklayout.render_columns(racks, width=60) + '\n' == _golden('columns-narrow')
    assert racklayout.render_summary(racks) + '\n' == _golden('summary')
    assert racklayout.render_map(racks, width=100) + '\n' == _golden('map')
    assert racklayout.render_map(racks, per_row=1) + '\n' == _golden('map-one-per-row')
