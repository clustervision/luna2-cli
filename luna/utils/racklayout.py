#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# This code is part of the TrinityX software suite
# Copyright (C) 2025  ClusterVision Solutions b.v.
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>

"""
Rack layout arithmetic and drawings for ``luna rack``: which U positions the
devices of a rack occupy, where a device fits, and the views of ``show``.

Nothing here reaches the daemon or exits. A placement that cannot be made
raises ``Refused`` with the reason and the facts, and every placement, whether
typed or imported from a file, goes through the one check in ``claim``.
"""
from __future__ import annotations

import shutil
import sys

from termcolor import colored

__author__ = "ClusterVision Solutions b.v."
__copyright__ = "Copyright 2026, Luna2 Project [CLI]"
__license__ = "GPL"

DEFAULT_SIZE = 42
DEFAULT_HEIGHT = 1
TYPE_COLORS = {'node': 'green', 'switch': 'cyan', 'otherdevices': 'magenta', 'controller': 'blue'}


class Refused(ValueError):
    """Why a device cannot be placed: 'unknown', 'full', 'fit' or 'overlap', with the facts."""

    def __init__(self, reason: str, name: str, start: int | None = None, height: int | None = None,
                 clash: list | None = None) -> None:
        super().__init__(f'{name}: {reason}')
        self.reason, self.name, self.start, self.height, self.clash = reason, name, start, height, clash


def rack_size(rack: dict) -> int:
    """Size of a rack in U."""
    return int(rack.get('size') or DEFAULT_SIZE)


def device_height(device: dict) -> int:
    """Height of a device in U; 0 is a height (a 0U PDU), only a missing one defaults."""
    height = device.get('height')
    return DEFAULT_HEIGHT if height is None else int(height)


def used(rack: dict) -> int:
    """Total U taken by the devices placed in a rack."""
    return sum(device_height(device) for device in rack.get('devices', []))


def occupancy(devices: list, ignore: tuple | list | set = ()) -> dict:
    """Map every occupied U position to the device sitting there."""
    slots = {}
    for device in devices:
        if device['name'] in ignore or not device.get('position'):
            continue
        start = int(device['position'])
        for unit in range(start, start + device_height(device)):
            slots[unit] = device
    return slots


def find_free(slots: dict, height: int, size: int, order: str | None) -> int | None:
    """First free run of `height` U, following the numbering order of the rack."""
    span = max(height, 1)  # a 0U device still sits at a U inside the rack
    starts = range(1, size - span + 2)
    if order == 'descending':
        starts = range(size - span + 1, 0, -1)
    for start in starts:
        if all((start + offset) not in slots for offset in range(height)):
            return start
    return None


def claim(slots: dict, device: dict, start: int, height: int, size: int, force: bool = False) -> None:
    """Book the U positions of a device in `slots`, or refuse it."""
    units = range(start, start + height)
    if start < 1 or start + max(height, 1) - 1 > size:
        raise Refused('fit', device['name'], start, height)
    clash = sorted({slots[unit]['name'] for unit in units if unit in slots})
    if clash and not force:
        raise Refused('overlap', device['name'], start, height, clash)
    slots.update(dict.fromkeys(units, device))


def check_layout(rack: dict, force: bool = False) -> None:
    """Refuse a rack whose placed devices exceed its size or overlap."""
    slots = {}
    for device in rack.get('devices', []):
        if device.get('position'):
            claim(slots, device, int(device['position']), device_height(device), rack_size(rack), force)


def plan_placement(rack: dict, names: list, inventory: dict, position: int | None = None,
                   height: int | None = None, orientation: str | None = None, force: bool = False) -> list:
    """
    The placements that put the devices `names` into `rack`: stacked from `position`,
    or each in the first free slot. `inventory` holds the record of every known
    device by name. A device already in the rack moves.
    """
    size = rack_size(rack)
    slots = occupancy(rack.get('devices', []), ignore=names)
    placed, cursor = [], position
    for name in names:
        if name not in inventory:
            raise Refused('unknown', name)
        units = device_height(inventory[name]) if height is None else height
        start = cursor if position is not None else find_free(slots, units, size, rack.get('order'))
        if start is None:
            raise Refused('full', name, height=units)
        placement = {'name': name, 'type': inventory[name]['type'], 'position': start, 'height': units}
        if orientation:
            placement['orientation'] = orientation
        claim(slots, placement, start, units, size, force)
        placed.append(placement)
        cursor = start + units
    return placed


def show_mode(count: int, named: bool, full: bool = False, summary: bool = False, per_unit: bool = False) -> str:
    """The view `show` uses for `count` racks: full, columns, summary or map."""
    if summary:
        return 'summary'
    if per_unit:
        return 'map'
    if count == 1:
        return 'full'
    if full or named or count <= 5:
        return 'columns'
    return 'summary'


def colour(text: str, color: str | None = None, attrs: list | None = None) -> str:
    """Colour only when writing to a terminal, so pipes stay clean."""
    if sys.stdout.isatty():
        return colored(text, color, attrs=attrs)
    return text


def _term_width() -> int:
    return shutil.get_terminal_size((100, 24)).columns


def _units(rack: dict) -> range:
    """The U positions of a rack from the top line of a drawing to the bottom."""
    size = rack_size(rack)
    return range(1, size + 1) if rack.get('order') == 'descending' else range(size, 0, -1)


def _body(device: dict | None, unit: int, width: int, fields: str) -> str:
    """One U of an elevation: empty, the labelled first U of a device, or its continuation."""
    if device is None:
        return '░' * width
    body = '██' + ' ' * (width - 2)
    if int(device.get('position')) == unit:
        body = '██ ' + fields[:width - 3]
    return colour(body, 'yellow' if device.get('orientation') == 'back' else 'green')


def render_rack(name: str, rack: dict) -> str:
    """One rack as a full elevation, in the style of the Rack View."""
    size = rack_size(rack)
    order = rack.get('order') or 'ascending'
    occupies = occupancy(rack.get('devices', []))
    name_w, type_w, vendor_w, size_w = 15, 13, 13, 4
    width = name_w + type_w + vendor_w + size_w + 3
    header = (f"{name}   ·  site {rack.get('site') or '-'}  ·  "
              f"room {rack.get('room') or '-'}  ·  {size}U  ·  {order}")
    lines = ['', colour(header, 'cyan', ['bold']), '     ┌' + '─' * width + '┐']
    for unit in _units(rack):
        device = occupies.get(unit)
        fields, tag = '', ''
        if device is not None and int(device.get('position')) == unit:
            fields = (device['name'][:name_w].ljust(name_w) +
                      device['type'][:type_w].ljust(type_w) +
                      (device.get('vendor') or '-')[:vendor_w].ljust(vendor_w) +
                      f'{device_height(device)}U'.ljust(size_w))
            tag = '  ◀ back' if device.get('orientation') == 'back' else '  ▶ front'
        lines.append(f'  {unit:>2} │{_body(device, unit, width, fields)}│{tag}')
    lines.append('     └' + '─' * width + '┘')
    taken = used(rack)
    lines.append(f"     used {taken}U  ·  free {size - taken}U  ·  {len(rack.get('devices', []))} devices")
    return '\n'.join(lines)


def render_panel(name: str, rack: dict) -> tuple:
    """One rack as a compact fixed-width elevation: its lines and its width."""
    occupies = occupancy(rack.get('devices', []))
    name_w, type_w, size_w = 12, 8, 4
    width = name_w + type_w + size_w + 3
    panel_w = width + 4
    title = f'{name}  {used(rack)}/{rack_size(rack)}U'
    lines = [colour(title[:panel_w].ljust(panel_w), 'cyan', ['bold']), '  ┌' + '─' * width + '┐']
    for unit in _units(rack):
        device = occupies.get(unit)
        fields = ''
        if device is not None and int(device.get('position')) == unit:
            fields = (device['name'][:name_w].ljust(name_w) +
                      device['type'][:type_w].ljust(type_w) +
                      f'{device_height(device)}U'.ljust(size_w))
        lines.append(f'{unit:>2}│{_body(device, unit, width, fields)}│')
    lines.append('  └' + '─' * width + '┘')
    return lines, panel_w


def render_columns(racks: dict, width: int | None = None, per_row: int | None = None) -> str:
    """Racks as side-by-side elevations, wrapped to the terminal width."""
    width = width or _term_width()
    gutter = 2
    panels, panel_w = [], 0
    for name, rack in racks.items():
        lines, panel_w = render_panel(name, rack)
        panels.append(lines)
    per_band = per_row or max(1, (width + gutter) // (panel_w + gutter))
    out = []
    for start in range(0, len(panels), per_band):
        band = panels[start:start + per_band]
        height = max(len(panel) for panel in band)
        padded = [[' ' * panel_w] * (height - len(panel)) + panel for panel in band]
        for row in range(height):
            out.append((' ' * gutter).join(panel[row] for panel in padded))
        out.append('')
    return '\n'.join(out).rstrip()


def _gauge_color(pct: float) -> str:
    if pct >= 0.9:
        return 'red'
    if pct >= 0.7:
        return 'yellow'
    return 'green'


def render_summary(racks: dict) -> str:
    """One fill gauge per rack and a line of totals, for many racks."""
    gauge_w = 24
    name_w = min(max(max((len(name) for name in racks), default=6), 6), 20)
    out, total_used, total_size = [], 0, 0
    for name, rack in racks.items():
        size, taken = rack_size(rack), used(rack)
        total_used += taken
        total_size += size
        pct = taken / size if size else 0
        filled = round(pct * gauge_w)
        gauge = colour('█' * filled, _gauge_color(pct)) + '░' * (gauge_w - filled)
        loc = f"{rack.get('site') or '-'}/{rack.get('room') or '-'}"
        out.append(f"  {name[:name_w].ljust(name_w)}  {loc:<12} {size:>3}U  "
                   f"[{gauge}] {pct * 100:>3.0f}%  {len(rack.get('devices', [])):>3} dev")
    pct = total_used / total_size if total_size else 0
    out.append(f"  {'─' * name_w}  {len(racks)} racks · {total_used}U used / "
               f"{total_size}U total · {pct * 100:.0f}%")
    return '\n'.join(out)


def render_map(racks: dict, width: int | None = None, per_row: int | None = None) -> str:
    """One two-character column per rack and one line per U, coloured by device type."""
    width = width or _term_width()
    labels = list(racks)
    sizes = [rack_size(rack) for rack in racks.values()]
    occ = [occupancy(rack.get('devices', [])) for rack in racks.values()]
    max_size = max(sizes, default=DEFAULT_SIZE)
    col_w, gutter, rail = 2, 1, 3
    per_band = per_row or max(1, (width - rail) // (col_w + gutter))
    out = []
    for start in range(0, len(labels), per_band):
        index = range(start, min(start + per_band, len(labels)))
        out.append(' ' * rail + ' '.join(f'{labels[i][-col_w:]:>{col_w}}' for i in index))
        for unit in range(max_size, 0, -1):
            cells = []
            for i in index:
                if unit > sizes[i]:
                    cells.append('  ')
                elif unit in occ[i]:
                    cells.append(colour('██', TYPE_COLORS.get(occ[i][unit]['type'], 'white')))
                else:
                    cells.append('··')
            label = f'{unit:>2} ' if (unit % 6 == 0 or unit == 1 or unit == max_size) else '   '
            out.append(label + ' '.join(cells))
        out.append(' ' * rail + ' '.join(f'{round(len(occ[i]) / sizes[i] * 100):>2}' for i in index))
        out.append('')
    legend = [f'{label[-col_w:]}={label}' for label in labels if len(label) > col_w]
    if legend:
        out.append('  ' + '  '.join(legend))
    return '\n'.join(out).rstrip()
