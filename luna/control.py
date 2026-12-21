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
Control Class for the CLI
"""
__author__      = "Sumit Sharma"
__copyright__   = "Copyright 2025, Luna2 Project [CLI]"
__license__     = "GPL"
__version__     = "2.2"
__maintainer__  = "Sumit Sharma"
__email__       = "sumit.sharma@clustervision.com"
__status__      = "Development"

import re
import sys
from string import hexdigits
from textwrap import wrap
from base64 import b64encode
from multiprocessing import Process
from argparse import FileType
import hostlist
from luna.utils.helper import Helper
from luna.utils.presenter import Presenter
from luna.utils.rest import Rest
from luna.utils.log import Log
from luna.utils.constant import actions
from luna.utils.message import Message

class Control():
    """
    Control class is a power control area.
    It is responsible to perform all power related operations on the Nodes.
    """

    # a single node's action is answered synchronously and can be several BMC
    # round trips, each bounded by the daemon at up to 30 s. This has to outlast
    # them, or a slow board turns an action that then completes into a reported
    # timeout; on a dead BMC the daemon gives up first, so it costs nothing
    action_timeout = 180

    target_help = 'Give the target after the verb: a node, a hostlist, -g GROUP, -r RACK or --all-nodes'

    action_help = {
        'status': 'Collect and list the Power status of Node(s)',
        'on': 'Power On Node(s), equal to the power button',
        'off': 'Power Off Node(s), equal to the power button',
        'reset': 'Power Reset Node(s), equal to off and on',
        'cycle': 'Hard Power Cycle Node(s), equal to pulling the power cord',
        'identify': 'Switch On the identification LED of Node(s)',
        'noidentify': 'Switch Off the identification LED of Node(s)',
    }

    nextboot_help = {
        'bios': 'Reset Node(s) into the BIOS setup, once',
        'status': 'Show the next boot override of Node(s)',
        'clear': 'Clear the next boot override of Node(s), without a reset',
    }

    redfish_help = {
        'upload': 'Send content to a Redfish resource on Node(s)',
        'setting': 'Change properties of a Redfish resource on Node(s)',
    }

    redfish_entry = re.compile(r'\[(?P<log>[^\]]*)\] id=(?P<id>\S+)(?: created=(?P<created>\S+))?'
                               r'(?: severity=(?P<severity>\S+))?(?: name=(?P<name>.*?))?'
                               r'(?: message=(?P<message>.*))?')

    def __init__(self, args=None, parser=None, subparsers=None):
        self.logger = Log.get_logger()
        self.args = args
        self.route = "control"
        self.system = actions(self.route)
        if self.args:
            if self.args["system"]:
                if self.args["action"]:
                    self.logger.debug(f'Arguments Supplied => {self.args}')
                    self.action_status()
                else:
                    self.show_usage(subparsers)
                    Message().show_warning(f'Kindly choose from {actions(self.args["system"])}')
            else:
                self.show_usage(subparsers)
                Message().show_warning(f'Kindly choose from {self.system}.')
        else:
            self.get_arguments(parser, subparsers)


    def show_usage(self, subparsers):
        """
        The usage of luna control, or of the system that was given without an action.
        """
        if not subparsers:
            return
        menu = subparsers.choices[self.route]
        if self.args['system']:
            menu = menu.systems.choices[self.args['system']]
        menu.print_usage()


    def get_arguments(self, parser, subparsers):
        """
        Method will provide all the arguments related to the Control Process class.
        """
        control_menu = Helper().get_help_message(subparsers, self.route)
        control_args = control_menu.add_subparsers(dest='system', title='commands', description='Available control operations')
        control_menu.systems = control_args
        power_parser = control_args.add_parser('power', help='Power Operations', description=f'Power Operations on a Node, a Node Hostlist, every Node of Groups or Racks, or every Node of the cluster. {self.target_help}', epilog='Example: luna control power status -g compute-group')
        power_menu = power_parser.add_subparsers(dest='action')
        for action in actions('power'):
            action_parser = power_menu.add_parser(action, help=self.action_help[action], description=self.action_help[action], usage='%(prog)s [-h] [-v] [-g GROUP] [-r RACK] [-a] [node|hostlist]')
            action_parser.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
            self.target_arguments(action_parser)
        sel_parser = control_args.add_parser('sel', help='System Event Log (SEL) Operations')
        sel_menu = sel_parser.add_subparsers(dest='action')
        sel_help = {
            'list': ('List All SEL Entries of One or More Nodes', 'node|hostlist',
                     'Node Name or Node Hostlist, e.g. node[001-004] or node001,node002'),
            'clear': ('Clear All SEL Entries of One or More Nodes', 'node|hostlist',
                      'Node Name or Node Hostlist, e.g. node[001-004] or node001,node002')
        }
        for action in actions('sel'):
            action_help, target, target_help = sel_help.get(
                action, (f'Node(s) {action.capitalize()}', '[node|hostlist]', 'Node Name or Node Hostlist'))
            flags = '[-h] [-R] [-v]' if action == 'list' else '[-h] [-v]'
            action_parser = sel_menu.add_parser(action, help=action_help, description=f'{action_help}.', usage=f'%(prog)s {flags} {target}')
            if action == 'list':
                action_parser.add_argument('-R', '--raw', action='store_true', default=None, help='JSON output: a list of SEL entries for a single node, an object by node name for a hostlist. An empty log is [], a failing node goes to stderr with exit code 1')
            action_parser.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
            action_parser.add_argument('node', help=target_help).completer = Helper().name_completer("node")
        chassis_parser = control_args.add_parser('chassis', help='Chassis Operations', description=f'Chassis Operations on a Node, a Node Hostlist, every Node of Groups or Racks, or every Node of the cluster. {self.target_help}', epilog='Example: luna control chassis identify -g compute-group')
        chassis_menu = chassis_parser.add_subparsers(dest='action')
        for action in actions('chassis'):
            action_parser = chassis_menu.add_parser(action, help=self.action_help[action], description=self.action_help[action], usage='%(prog)s [-h] [-v] [-g GROUP] [-r RACK] [-a] [node|hostlist]')
            action_parser.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
            self.target_arguments(action_parser)
        nextboot_parser = control_args.add_parser('nextboot', help='Next Boot Operations')
        nextboot_menu = nextboot_parser.add_subparsers(dest='action')
        for action in actions('nextboot'):
            action_parser = nextboot_menu.add_parser(action, help=self.nextboot_help[action], description=self.nextboot_help[action], usage='%(prog)s [-h] [-v] [node|hostlist]')
            action_parser.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
            action_parser.add_argument('node', help='Node Name or Node Hostlist').completer = Helper().name_completer("node")
        redfish_parser = control_args.add_parser('redfish', help='RedFish Operations')
        redfish_menu = redfish_parser.add_subparsers(dest='action')
        for action in actions('redfish'):
            action_parser = redfish_menu.add_parser(action, help=self.redfish_help[action], description=self.redfish_help[action], usage='%(prog)s [-h] [-v] [node|hostlist]')
            action_parser.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
            action_parser.add_argument('node', help='Node Name or Node Hostlist').completer = Helper().name_completer("node")
            action_parser.add_argument('-U', '--uri', help='Redfish resource, e.g. /redfish/v1/Systems/1/Bios')
            action_parser.add_argument('-f', '--file', type=FileType('r'), help='File Path')
        return parser


    def target_arguments(self, action_parser):
        """
        The targets of a power or chassis action: a node or hostlist, and every
        node of a group, of a rack or of the cluster.
        """
        action_parser.add_argument('node', nargs='?', help='Node Name or Node Hostlist: nodex, nodex,nodey or node[x-y]').completer = Helper().name_completer("node")
        action_parser.add_argument('-g', '--group', help='Perform the action on every Node of these Groups, comma separated').completer = Helper().name_completer("group")
        action_parser.add_argument('-r', '--rack', help='Perform the action on every Node inside these Racks, comma separated').completer = Helper().name_completer("rack")
        action_parser.add_argument('-a', '--all-nodes', action='store_true', default=None, help='Perform the action on every Node of the cluster')


    def lookup(self, kind, table, name=None, uri=None):
        """
        One record of the daemon for a target. An answer other than the record
        stops the command: nothing is sent for the targets that did resolve.
        """
        answer = Rest().get_data(table, uri or name)
        try:
            return answer.content['config'][table][name] if name else answer.content['config'][table]
        except (AttributeError, KeyError, TypeError):
            reason = Helper().answer_message(answer)
            if not isinstance(reason, str):
                # an unknown rack is answered with an empty record instead of a message
                reason = 'not available'
            return Message().error_exit(f'{kind} failed: {reason}', getattr(answer, 'status_code', None))


    def resolve_targets(self):
        """
        Fold the node, group, rack and whole cluster targets of a power or chassis
        action into the one hostlist the action is sent for.
        """
        groups = self.args['group'].split(',') if self.args.get('group') else []
        racks = self.args['rack'].split(',') if self.args.get('rack') else []
        everything = self.args.get('all_nodes')
        if not (groups or racks or everything):
            if not self.args['node']:
                Message().error_exit('Give a node, a hostlist, -g <group>, -r <rack> or --all-nodes', 400)
            return
        if everything and (self.args['node'] or groups or racks):
            Message().error_exit('Give --all-nodes on its own, without a node, a group or a rack', 400)
        nodes = Helper().get_hostlist(self.args['node']) if self.args['node'] else []
        if self.args['node'] and not nodes:
            Message().error_exit(f"{self.args['node']} is not a node name or a hostlist", 400)
        for group in groups:
            nodes += self.lookup(f'Group {group}', 'group', group, f'{group}/_member')['members']
        for rack in racks:
            devices = self.lookup(f'Rack {rack}', 'rack', rack)['devices']
            members = [device['name'] for device in devices if device['type'] == 'node']
            if not members:
                Message().error_exit(f'Rack {rack} has no member node', 404)
            nodes += members
        if everything:
            nodes = list(self.lookup('All nodes', 'node'))
        if not nodes:
            Message().error_exit('No node is available', 404)
        self.args['node'] = hostlist.collect_hostlist(nodes)
        label = 'host list' if len(set(nodes)) > 1 else 'host'
        shown = self.args['node'] if len(self.args['node']) <= 75 else f"{self.args['node'][:75]}..."
        Message().show_error(f'Proceeding with {label}: {shown}')


    def action_status(self):
        """
        This method provide the status of one or more nodes.
        """
        message = ''
        response = False
        if self.args['system'] == 'redfish':
            return self.redfish_action()
        if self.args['system'] in ('power', 'chassis'):
            self.resolve_targets()
        hostlist = Helper().get_hostlist(self.args['node'])
        sel_list = self.args['system'] == 'sel' and self.args['action'] == 'list'
        if sel_list and self.args.get('raw') and len(hostlist) > 1:
            return self.sel_raw_hostlist(hostlist)
        if len(hostlist) == 1:
            message = self.node_action(self.args['node'])
            events = None
            if sel_list:
                entries, events, is_log = self.sel_log(message)
                message = '\n'.join(entries)
                if self.args.get('raw'):
                    if not is_log:
                        Message().error_exit(message, 1)
                    return Presenter().show_json(entries if events else [])
            elif len(message) >= 50:
                message = '\n'.join(wrap(message, width=50))

            title = f"<< Control {self.args['system']} Node {self.args['action']} >>".title()
            if events:
                title = f"<< Control Sel Node {self.args['node']} List >>"
                return Presenter().show_table(title, *events)
            fields = ["Node Name", "Status"]
            rows = [self.args['node'], message]
            response = Presenter().show_table_col(title, fields, rows)

        elif len(hostlist) > 1:
            control_process = Process(target=Helper().loader, args=("Fetching Nodes Status...",))
            control_process.start()
            try:
                request_id = None
                uri = f'{self.route}/action/{self.args["system"]}/_{self.args["action"]}'
                payload = {
                    'control':{
                        self.args['system']:{
                            self.args['action']:{
                                'hostlist':self.args['node']
                            }
                        }
                    }
                }
                response = Rest().post_raw(uri, payload)
                self.logger.debug(f'HTTP STATUS => {response.status_code}')
                self.logger.debug(f'HTTP Response => {response.content}')
                if response.status_code == 200:
                    content = response.json()
                    if 'control' in content:
                        request_id = content['request_id'] if 'request_id' in content else None
                        count = Helper().control_print(self.args['system'], content ,1)
                        if request_id:
                            Helper().dig_status(request_id, count, self.args['system'])
                else:
                    # the whole request was refused, a 403 for a node outside the
                    # caller's scope for instance: say so, do not sit on the spinner
                    Message().error_exit(Helper().answer_message(response), response.status_code)
            finally:
                control_process.terminate()
        return response


    def node_action(self, node):
        """
        This method sends the action for one node and returns what the daemon said.
        """
        uri = f'{self.route}/action/{self.args["system"]}'
        uri = f'{uri}/{node}/_{self.args["action"]}'
        self.logger.debug(f'URI => {uri}')
        response = Rest().get_raw(uri, timeout=self.action_timeout)
        self.logger.debug(f'HTTP STATUS => {response.status_code}')
        self.logger.debug(f'HTTP Response => {response.content}')
        # status = True if response.status_code == [200, 204] else False
        if response.content:
            content = response.json()
            if 'control' in content.keys():
                message = content['control'][self.args['system']]
            elif 'message' in content.keys():
                message = content['message']
            else:
                message = 'NO message received'
        else:
            message = self.args['action']
        if message is None:
            # a daemon that got nothing back from the BMC answers null here
            message = 'NO message received'
        return message


    def sel_log(self, message):
        """
        This method splits the answer to sel list into its entries and their fields,
        and says whether the answer is a log at all: an empty log is one, a failure is not.
        """
        # the daemon joins the log entries with ;;
        entries = [entry.strip() for entry in message.split(';;') if entry.strip()]
        events = self.sel_events(entries) or self.redfish_events(entries)
        empty = entries == ['elist'] or (entries and all(entry.endswith('] no log entries') for entry in entries))
        return entries, events, bool(events or empty)


    def sel_raw_hostlist(self, nodes):
        """
        This method prints the SEL of every node as one JSON object by node name.
        The hostlist request does not return the entries, so each node is asked on
        its own. A node without a log goes to stderr and makes the exit code 1.
        """
        logs, failed = {}, False
        for node in nodes:
            entries, events, is_log = self.sel_log(self.node_action(node))
            if is_log:
                logs[node] = entries if events else []
            else:
                failed = True
                Message().show_error(f"{node}: {' '.join(entries)}")
        Presenter().show_json(logs)
        if failed:
            sys.exit(1)
        return True


    def sel_events(self, entries):
        """
        This method splits the entries of an IPMI log into their fields. A log in
        any other form gives nothing.
        """
        events = []
        if not entries:
            return None
        for entry in entries:
            event = [field.strip() for field in entry.split('|')]
            # six fields, and a seventh when the entry carries a sensor reading
            if not 2 <= len(event) <= 7 or not event[0] or not set(event[0]) <= set(hexdigits):
                return None
            if len(event) < 6:
                # an OEM record is a number and a text
                event = [event[0], '', '', '', ' | '.join(event[1:]), '']
            event[5:] = [' | '.join(event[5:])]
            events.append(event)
        return ['ID', 'Date', 'Time', 'Sensor', 'Event', 'State'], events


    def redfish_events(self, entries):
        """
        This method splits the entries of a Redfish log into their fields, as
        the daemon writes them. A log in any other form gives nothing.
        """
        events = [self.redfish_entry.fullmatch(entry) for entry in entries]
        if not entries or not all(events):
            return None
        columns = {'Log': 'log', 'ID': 'id', 'Created': 'created', 'Severity': 'severity',
                   'Name': 'name', 'Message': 'message'}
        # a column that says the same on every row, or repeats the ID, is left out
        if len({event['log'] for event in events}) == 1:
            del columns['Log']
        if all(event['name'] in (None, f"Log Entry {event['id']}") for event in events):
            del columns['Name']
        return list(columns), [[event[key] or '' for key in columns.values()] for event in events]


    def redfish_action(self):
        """
        This method sends a Redfish interaction and reports it per node.

        Redfish always takes the hostlist form, including for a single node. The
        action carries a body and the single-node control route is a GET, so this
        is the only path that can carry one - and it leaves power, sel and chassis
        on the route they have always used.
        """
        if not self.args['uri']:
            return Message().show_error(
                f"Redfish {self.args['action']} needs a resource to work on: -U/--uri")
        if not self.args['file']:
            return Message().show_error(
                f"Redfish {self.args['action']} needs content to send: -f/--file")
        # the content travels base64: the daemon strips quotes out of every string in
        # a request body, so raw JSON would arrive mangled. It is the same convention
        # the script fields already use.
        content = b64encode(self.args['file'].read().encode()).decode()
        uri = f'{self.route}/action/{self.args["system"]}/_{self.args["action"]}'
        payload = {
            'control': {
                self.args['system']: {
                    self.args['action']: {
                        'hostlist': self.args['node'],
                        'uri': self.args['uri'],
                        'content': content
                    }
                }
            }
        }
        control_process = Process(target=Helper().loader, args=("Talking to the BMCs...",))
        control_process.start()
        try:
            response = Rest().post_raw(uri, payload)
            self.logger.debug(f'HTTP STATUS => {response.status_code}')
            self.logger.debug(f'HTTP Response => {response.content}')
            if response.status_code != 200:
                content = response.json() if response.content else {}
                return Message().error_exit(content.get('message', response.content),
                                            response.status_code)
            content = response.json()
            request_id = content['request_id'] if 'request_id' in content else None
            count = Helper().control_print(self.args['system'], content, 1)
            if request_id:
                Helper().dig_status(request_id, count, self.args['system'])
        finally:
            control_process.terminate()
        return response
