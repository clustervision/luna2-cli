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
Rack Class for the CLI
"""
__author__      = "ClusterVision Solutions b.v."
__copyright__   = "Copyright 2026, Luna2 Project [CLI]"
__license__     = "GPL"

import os
import sys
import json
from operator import methodcaller
from luna.utils import racklayout
from luna.utils.helper import Helper
from luna.utils.presenter import Presenter
from luna.utils.rest import Rest
from luna.utils.log import Log
from luna.utils.constant import actions
from luna.utils.message import Message

class Rack():
    """
    Rack Class responsible to list, show, add, change, rename and remove
    racks, to place devices in them and to export and import the rack layout.
    """

    PLACE_REFUSALS = {
        'unknown': '{name} is not a known device in the inventory',
        'full': 'no free {height}U slot for {name} in rack {rack} (size {size}U)',
        'fit': '{name} ({height}U at U{start}) does not fit rack {rack} (size {size}U); placement declined',
        'overlap': '{name} at U{start} overlaps {clash}; use --force to override',
    }
    IMPORT_REFUSALS = {
        'fit': '{rack}: {name} ({height}U at U{start}) does not fit rack (size {size}U); import declined',
        'overlap': '{rack}: {name} overlaps {clash}; use --force to override',
    }
    MINIMUM = {'size': 1, 'position': 1, 'height': 0}
    ACCESS_KEYS = ('owners', 'usergroups', 'access')

    def __init__(self, args=None, parser=None, subparsers=None):
        self.logger = Log.get_logger()
        self.args = args
        self.table = "rack"
        self.actions = actions(self.table)
        if self.args:
            self.logger.debug(f'Arguments Supplied => {self.args}')
            if self.args["action"] in self.actions:
                self.check_minimum()
                call = methodcaller(f'{self.args["action"]}_rack')
                try:
                    call(self)
                except KeyboardInterrupt:
                    sys.stderr.write('\nKeyboard Interrupted.\n')
                    sys.exit(130)
            else:
                subparsers.choices[self.table].print_usage()
                Message().show_warning(f'Kindly choose from {self.actions}.')
        else:
            self.get_arguments(parser, subparsers)


    def get_arguments(self, parser, subparsers):
        """
        Method will provide all the arguments
        related to the Rack class.
        """
        rack_menu = Helper().get_help_message(subparsers, self.table)
        rack_args = rack_menu.add_subparsers(dest='action', title='commands', description='Available rack operations')
        rack_list = rack_args.add_parser('list', help='List all Racks',
                                         description='List all Racks with their utilisation.')
        Helper().common_list_args(rack_list)
        rack_show = rack_args.add_parser('show', help='Show Racks and their Devices',
                                         description='Show Racks, scaling detail to the number of Racks and terminal width.')
        rack_show.add_argument('rack', nargs='*', help='Rack Name(s); all Racks when omitted').completer = Helper().name_completer(self.table)
        rack_view = rack_show.add_mutually_exclusive_group()
        rack_view.add_argument('-F', '--full', action='store_true', help='Force full elevations')
        rack_view.add_argument('-s', '--summary', action='store_true', help='Force fill-gauge summary')
        rack_view.add_argument('-M', '--map', action='store_true', help='Force per-U heatmap')
        rack_show.add_argument('-c', '--columns', type=int, help='Racks per row (columns/map modes)')
        rack_show.add_argument('-w', '--width', type=int, help='Assume this terminal width')
        Helper().common_list_args(rack_show)
        rack_add = rack_args.add_parser('add', help='Create a Rack', description='Create a Rack.')
        rack_add.add_argument('name', help='Rack Name')
        rack_add.add_argument('-s', '--size', type=int, help=f'Rack size in U (default {racklayout.DEFAULT_SIZE})')
        rack_add.add_argument('-d', '--order', choices=['ascending', 'descending'],
                              help='Numbering order: ascending lists U1 at the top, descending at the bottom')
        rack_add.add_argument('-m', '--room', help='Room')
        rack_add.add_argument('-t', '--site', help='Site')
        Helper().common_list_args(rack_add)
        rack_change = rack_args.add_parser('change', help='Change Rack properties', description='Change Rack properties.')
        rack_change.add_argument('name', help='Rack Name').completer = Helper().name_completer(self.table)
        rack_change.add_argument('-s', '--size', type=int, help=f'Rack size in U (default {racklayout.DEFAULT_SIZE})')
        rack_change.add_argument('-d', '--order', choices=['ascending', 'descending'],
                                 help='Numbering order: ascending lists U1 at the top, descending at the bottom')
        rack_change.add_argument('-m', '--room', help='Room')
        rack_change.add_argument('-t', '--site', help='Site')
        Helper().common_list_args(rack_change)
        rack_rename = rack_args.add_parser('rename', help='Rename a Rack', description='Rename a Rack.')
        rack_rename.add_argument('name', help='Current Rack Name').completer = Helper().name_completer(self.table)
        rack_rename.add_argument('newname', help='New Rack Name')
        Helper().common_list_args(rack_rename)
        rack_remove = rack_args.add_parser('remove', help='Delete a Rack',
                                           description='Delete a Rack; its Devices return to the pool.')
        rack_remove.add_argument('name', help='Rack Name').completer = Helper().name_completer(self.table)
        Helper().common_list_args(rack_remove)
        rack_place = rack_args.add_parser(
            'place', help='Place Device(s) into a Rack',
            description='Place Device(s) into a Rack; stack from --position, or auto-fill free slots.')
        rack_place.add_argument('devices', help='Device Name or Hostlist (node[001-010])').completer = self.device_completer
        rack_place.add_argument('-r', '--rack', required=True, help='Target Rack').completer = Helper().name_completer(self.table)
        rack_place.add_argument('-p', '--position', type=int, help='Starting U position (auto-stack into free slots when omitted)')
        rack_place.add_argument('-o', '--orientation', choices=['front', 'back'], help='Device orientation')
        rack_place.add_argument('-H', '--height', type=int, help='Override Device height in U')
        rack_place.add_argument('--force', action='store_true', help='Override overlap warnings')
        Helper().common_list_args(rack_place)
        rack_unplace = rack_args.add_parser('unplace', help='Remove Device(s) from their Rack',
                                            description='Remove Devices from their Rack, returning them to the pool.')
        rack_unplace.add_argument('devices', help='Device Name or Hostlist').completer = self.device_completer
        Helper().common_list_args(rack_unplace)
        rack_resize = rack_args.add_parser('resize', help='Set Device height in U',
                                           description='Set the height (in U) of a Device in the inventory.')
        rack_resize.add_argument('devices', help='Device Name or Hostlist').completer = self.device_completer
        rack_resize.add_argument('-H', '--height', type=int, required=True, help='Height in U')
        Helper().common_list_args(rack_resize)
        rack_orient = rack_args.add_parser('orient', help='Set Device orientation',
                                           description='Set the orientation (front/back) of a Device in the inventory.')
        rack_orient.add_argument('devices', help='Device Name or Hostlist').completer = self.device_completer
        rack_orient.add_argument('-o', '--orientation', choices=['front', 'back'], required=True, help='Orientation')
        Helper().common_list_args(rack_orient)
        rack_inventory = rack_args.add_parser(
            'inventory', help='List the Device inventory',
            description='List the Device inventory, optionally a configured/unconfigured subset.')
        rack_inventory.add_argument('subset', nargs='?', choices=['configured', 'unconfigured'], help='Limit to a subset')
        Helper().common_list_args(rack_inventory)
        rack_pool = rack_args.add_parser('pool', help='List unconfigured Devices (placeable pool)',
                                         description='List unconfigured Devices available for placement.')
        Helper().common_list_args(rack_pool)
        rack_export = rack_args.add_parser(
            'export', help='Export Rack layout as JSON to FILE (STDOUT if omitted)',
            description='Export Rack layout (and inventory) as JSON to a file, or STDOUT. The file holds the '
                        'Racks, the Devices placed in them and the height and orientation of every Device, '
                        'and nothing else of the cluster.')
        rack_export.add_argument('file', nargs='?', help='File Path (STDOUT if omitted)')
        rack_export.add_argument('-r', '--rack', help='Limit export to a single Rack').completer = Helper().name_completer(self.table)
        rack_export.add_argument('--force', action='store_true', help='Overwrite existing export file')
        Helper().common_list_args(rack_export)
        rack_import = rack_args.add_parser(
            'import', help='Import Rack layout from a JSON FILE',
            description='Import Rack layout (and inventory) from a JSON file and apply it. The file is the one '
                        'rack export writes; nothing else of the cluster changes.')
        rack_import.add_argument('file', help='File Path')
        rack_import.add_argument('--force', action='store_true', help='Allow overlap on import')
        Helper().common_list_args(rack_import)
        return parser


    def device_completer(self, prefix, parsed_args, **kwargs):
        """
        Completer for the names of the devices in the inventory.
        """
        return [device['name'] for device in self.get_inventory() if device['name'].startswith(prefix)]


    def info(self, message):
        """
        Print an informational message.
        """
        return Message().show_success(racklayout.colour('INFO', 'green', ['bold']) + f' :: {message}')


    def warn(self, message):
        """
        Print a warning to stderr.
        """
        return Message().show_error(racklayout.colour('WARNING', 'yellow', ['bold']) + f' :: {message}')


    def error_exit(self, message):
        """
        Print an error to stderr and stop.
        """
        Message().show_error(racklayout.colour('ERROR', 'red', ['bold']) + f' :: {message}')
        sys.exit(1)


    def check_minimum(self):
        """
        Refuse a size, position or height below what a rack can hold.
        """
        for key, least in self.MINIMUM.items():
            if self.args.get(key) is not None and self.args[key] < least:
                self.error_exit(f'--{key} must be at least {least}')


    def get_racks(self, name=None):
        """
        The rack data of the daemon, by name; empty when it gives none.
        """
        response = Rest().get_data(self.table, name)
        if response.status_code == 200:
            return response.content['config'][self.table]
        if response.status_code != 404:
            self.written(response)
        return {}


    def get_inventory(self, subset=None):
        """
        The devices that can be placed in a rack, all or a subset of them.
        """
        return self.get_racks(f'inventory/{subset}' if subset else 'inventory').get('inventory', [])


    def get_hostlist(self):
        """
        The names of the devices given on the command line.
        """
        names = Helper().get_hostlist(self.args['devices'])
        if not names:
            self.error_exit(f'{self.args["devices"]} is not a valid host/device list')
        return names


    def device_type(self, inventory, name):
        """
        The type of a device, which has to be in the inventory.
        """
        if name not in inventory:
            self.error_exit(self.PLACE_REFUSALS['unknown'].format(name=name))
        return inventory[name]['type']


    def written(self, response, prefix=''):
        """
        The message of the daemon; a refusal ends the command.
        """
        self.logger.debug(f'Response => {response}')
        message = response.content
        if isinstance(message, bytes):
            message = message.decode(errors='replace')
        if response.status_code not in [200, 201, 204]:
            self.error_exit(f'{prefix}{message}')
        return message


    def post(self, name, data, prefix=''):
        """
        Send rack data to the daemon.
        """
        return self.written(Rest().post_data(self.table, name, {'config': {self.table: data}}), prefix)


    def show_raw(self, data):
        """
        The rack data as the daemon gives it.
        """
        return Message().show_success(json.dumps({'config': {self.table: data}}, indent=4))


    def show_rows(self, fields, rows):
        """
        A left aligned table.
        """
        presenter = Presenter()
        presenter.table.align = 'l'
        return presenter.table_only_rows(fields, rows)


    def list_rack(self):
        """
        This method list all racks.
        """
        racks = self.get_racks()
        if self.args['raw']:
            return self.show_raw(racks)
        if not racks:
            return self.info('no racks defined')
        rows = []
        for name, rack in racks.items():
            size, used = racklayout.rack_size(rack), racklayout.used(rack)
            rows.append([name, rack.get('site') or '-', rack.get('room') or '-',
                         size, used, size - used, len(rack.get('devices', []))])
        fields = ['name', 'site', 'room', 'size (U)', 'used (U)', 'free (U)', 'devices']
        return self.show_rows(fields, rows)


    def show_rack(self):
        """
        This method show racks and the devices in them.
        """
        racks, names = self.get_racks(), self.args['rack']
        if names:
            found = {name: racks[name] for name in names if name in racks}
            for name in names:
                if name not in found:
                    if not found:
                        self.error_exit(f'rack {name} not found')
                    self.warn(f'rack {name} not found')
            racks = found
        if self.args['raw']:
            return self.show_raw(racks)
        if not racks:
            return self.info('no racks defined')
        mode = racklayout.show_mode(len(racks), bool(names), self.args['full'], self.args['summary'], self.args['map'])
        if mode == 'summary':
            view = racklayout.render_summary(racks)
        elif mode == 'map':
            view = racklayout.render_map(racks, self.args['width'], self.args['columns'])
        elif mode == 'full':
            view = racklayout.render_rack(*next(iter(racks.items())))
        else:
            view = racklayout.render_columns(racks, self.args['width'], self.args['columns'])
        return Message().show_success(view)


    def rack_properties(self):
        """
        The rack properties given on the command line.
        """
        return {key: self.args[key] for key in ['size', 'order', 'room', 'site'] if self.args[key] is not None}


    def add_rack(self):
        """
        This method add a rack.
        """
        name = self.args['name']
        if name in self.get_racks(name):
            self.error_exit(f'rack {name} already exists; change it with: luna rack change {name} ...')
        return self.info(self.post(name, {name: self.rack_properties()}) or f'rack {name} created')


    def change_rack(self):
        """
        This method update a rack.
        """
        name, rack = self.args['name'], self.rack_properties()
        if not rack:
            self.error_exit('nothing to change; supply at least one of --size/--order/--room/--site')
        if name not in self.get_racks(name):
            self.error_exit(f'rack {name} not found; create it first with: luna rack add {name}')
        return self.info(self.post(name, {name: rack}) or f'rack {name} updated')


    def rename_rack(self):
        """
        This method rename a rack.
        """
        name, newname = self.args['name'], self.args['newname']
        return self.info(self.post(name, {name: {'newrackname': newname}}) or f'rack {name} renamed to {newname}')


    def remove_rack(self):
        """
        This method remove a rack.
        """
        name = self.args['name']
        return self.info(self.written(Rest().get_delete(self.table, name)) or f'rack {name} removed')


    def place_rack(self):
        """
        This method place devices in a rack.
        """
        names, name = self.get_hostlist(), self.args['rack']
        rack = self.get_racks(name).get(name)
        if not rack:
            self.error_exit(f'rack {name} not found; create it first with: luna rack add {name}')
        inventory = {device['name']: device for device in self.get_inventory()}
        try:
            placed = racklayout.plan_placement(rack, names, inventory, self.args['position'], self.args['height'],
                                               self.args['orientation'], self.args['force'])
        except racklayout.Refused as refusal:
            self.error_exit(self.PLACE_REFUSALS[refusal.reason].format(
                rack=name, size=racklayout.rack_size(rack), **vars(refusal)))
        self.post(name, {name: {'devices': placed}})
        for device in placed:
            self.info(f'placed {device["name"]} at U{device["position"]} ({device["height"]}U) in {name}')
        return True


    def unplace_rack(self):
        """
        This method remove devices from their rack.
        """
        inventory = {device['name']: device for device in self.get_inventory()}
        for name in self.get_hostlist():
            device_type = self.device_type(inventory, name)
            self.written(Rest().get_delete(self.table, f'inventory/{name}/type/{device_type}'))
            self.info(f'{name} returned to the pool')
        return True


    def resize_rack(self):
        """
        This method set the height of devices.
        """
        inventory = {device['name']: device for device in self.get_inventory()}
        height, devices = self.args['height'], []
        for name in self.get_hostlist():
            device_type = self.device_type(inventory, name)
            if height == 0 and device_type != 'otherdevices':
                self.error_exit(f'{name} ({device_type}) is not allowed to have 0 height')
            devices.append({'name': name, 'type': device_type, 'height': height})
        self.post('inventory', {'inventory': devices})
        for device in devices:
            self.info(f'{device["name"]} height set to {height}U')
        return True


    def orient_rack(self):
        """
        This method set the orientation of devices.
        """
        inventory = {device['name']: device for device in self.get_inventory()}
        orientation = self.args['orientation']
        devices = [{'name': name, 'type': self.device_type(inventory, name), 'orientation': orientation}
                   for name in self.get_hostlist()]
        self.post('inventory', {'inventory': devices})
        for device in devices:
            self.info(f'{device["name"]} orientation set to {orientation}')
        return True


    def inventory_rack(self):
        """
        This method list the devices that can be placed in a rack.
        """
        devices = self.get_inventory(self.args.get('subset'))
        if self.args['raw']:
            return self.show_raw({'inventory': devices})
        if not devices:
            return self.info('inventory is empty')
        rows = [[device['name'], device['type'], device.get('vendor') or '-',
                 racklayout.device_height(device), device.get('orientation') or 'front']
                for device in devices]
        return self.show_rows(['name', 'type', 'vendor', 'height (U)', 'orientation'], rows)


    def pool_rack(self):
        """
        This method list the devices not placed in a rack.
        """
        self.args['subset'] = 'unconfigured'
        return self.inventory_rack()


    def export_rack(self):
        """
        This method export the rack layout as JSON.
        """
        scope, target = self.args['rack'], self.args['file']
        layout = {name: {key: value for key, value in rack.items() if key not in self.ACCESS_KEYS}
                  for name, rack in self.get_racks(scope).items()}
        if scope and not layout:
            self.error_exit(f'rack {scope} not found')
        if not scope:
            inventory = self.get_inventory()
            if inventory:
                layout['inventory'] = inventory
        text = json.dumps({'config': {self.table: layout}}, indent=4)
        if target in [None, '-']:
            return Message().show_success(text)
        if os.path.exists(target) and not self.args['force']:
            self.error_exit(f'{target} already exists; use --force to overwrite')
        with open(target, 'w', encoding='utf-8') as handle:
            handle.write(text + '\n')
        return self.info(f'exported to {target}')


    def import_rack(self):
        """
        This method import a rack layout from a JSON file.
        """
        path = self.args['file']
        if not os.path.exists(path):
            self.error_exit(f'{path} does not exist')
        try:
            with open(path, encoding='utf-8') as handle:
                layout = json.load(handle)
        except json.JSONDecodeError as problem:
            self.error_exit(f'{path} is not valid JSON: {problem}')
        layout = layout.get('config', {}).get(self.table) if isinstance(layout, dict) else None
        if not layout:
            self.error_exit(f'no rack data found in {path}')
        inventory = layout.pop('inventory', None)
        for name, rack in layout.items():
            try:
                racklayout.check_layout(rack, self.args['force'])
            except racklayout.Refused as refusal:
                self.error_exit(self.IMPORT_REFUSALS[refusal.reason].format(
                    rack=name, size=racklayout.rack_size(rack), **vars(refusal)))
        if inventory:
            self.post('inventory', {'inventory': inventory})
            self.info(f'imported inventory ({len(inventory)} devices)')
        for name, rack in layout.items():
            self.post(name, {name: rack}, f'{name}: ')
            self.info(f'imported rack {name}')
        return True
