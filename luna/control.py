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
        sel_parser = control_args.add_parser('sel', help='Sel Operations')
        sel_menu = sel_parser.add_subparsers(dest='action')
        for action in actions('sel'):
            action_parser = sel_menu.add_parser(action, help=f'Node(s) {action.capitalize()}', usage='%(prog)s [-h] [-v] [node|hostlist]')
            action_parser.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
            action_parser.add_argument('node', help='Node Name or Node Hostlist').completer = Helper().name_completer("node")
        chassis_parser = control_args.add_parser('chassis', help='Chassis Operations', description=f'Chassis Operations on a Node, a Node Hostlist, every Node of Groups or Racks, or every Node of the cluster. {self.target_help}', epilog='Example: luna control chassis identify -g compute-group')
        chassis_menu = chassis_parser.add_subparsers(dest='action')
        for action in actions('chassis'):
            action_parser = chassis_menu.add_parser(action, help=self.action_help[action], description=self.action_help[action], usage='%(prog)s [-h] [-v] [-g GROUP] [-r RACK] [-a] [node|hostlist]')
            action_parser.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
            self.target_arguments(action_parser)
        nextboot_parser = control_args.add_parser('nextboot', help='Next Boot Operations')
        nextboot_menu = nextboot_parser.add_subparsers(dest='action')
        for action in actions('nextboot'):
            action_parser = nextboot_menu.add_parser(action, help=f'Node(s) {action.capitalize()}', usage='%(prog)s [-h] [-v] [node|hostlist]')
            action_parser.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
            action_parser.add_argument('node', help='Node Name or Node Hostlist').completer = Helper().name_completer("node")
        redfish_parser = control_args.add_parser('redfish', help='RedFish Operations')
        redfish_menu = redfish_parser.add_subparsers(dest='action')
        for action in actions('redfish'):
            action_parser = redfish_menu.add_parser(action, help=f'Node(s) {action.capitalize()}', usage='%(prog)s [-h] [-v] [node|hostlist]')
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
        if len(hostlist) == 1:
            uri = f'{self.route}/action/{self.args["system"]}'
            uri = f'{uri}/{self.args["node"]}/_{self.args["action"]}'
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
            if len(message) >= 50:
                message = '\n'.join(wrap(message, width=50))

            title = f"<< Control {self.args['system']} Node {self.args['action']} >>".title()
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
