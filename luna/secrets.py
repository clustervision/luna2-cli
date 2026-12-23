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
Secrets Class for the CLI
"""
__author__      = "Sumit Sharma"
__copyright__   = "Copyright 2025, Luna2 Project [CLI]"
__license__     = "GPL"
__version__     = "2.2"
__maintainer__  = "Sumit Sharma"
__email__       = "sumit.sharma@clustervision.com"
__status__      = "Development"

from operator import methodcaller
from luna.utils.helper import Helper
from luna.utils.presenter import Presenter
from luna.utils.rest import Rest
from luna.utils.log import Log
from luna.utils.message import Message

class Secrets():
    """
    Secrets Class responsible to show, list,
    and update information for all Secrets
    """

    def __init__(self, args=None, parser=None, subparsers=None):
        self.logger = Log.get_logger()
        self.args = args
        self.route = "secrets"
        if self.args:
            self.logger.debug(f'Arguments Supplied => {self.args}')
            actions = ["list", "show", "add", "change", "clone", "remove"]
            if self.args["action"] in actions:
                call = methodcaller(f'{self.args["action"]}_secrets')
                call(self)
            else:
                Message().show_warning(f'Kindly choose from {actions}.')
        else:
            self.get_arguments(parser, subparsers)


    def get_arguments(self, parser, subparsers):
        """
        Method will provide all the arguments related to the Secrets class.
        """
        secrets_menu = Helper().get_help_message(subparsers, self.route)
        secrets_args = secrets_menu.add_subparsers(dest='action', title='commands', description='Available secrets operations')
        ## >>>>>>> Secrets Command >>>>>>> list
        list_secrets = secrets_args.add_parser('list', help='List Secrets')
        list_secrets.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        list_secrets.add_argument('-R', '--raw', action='store_true', default=None, help='Raw JSON output')
        list_parser = list_secrets.add_subparsers(dest='entity')
        list_node = list_parser.add_parser('node', help='List Node Secrets')
        list_node.add_argument('name', help='Name of the Node').completer = Helper().name_completer("node")
        list_node.add_argument('-s', '--secret', help='Name of the Secret').completer = Helper().secret_name_completer(self.route, "node")
        list_node.add_argument('-R', '--raw', action='store_true', default=None, help='Raw JSON output')
        list_node.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        list_cluster = list_parser.add_parser('cluster', help='List Cluster Secrets')
        list_cluster.add_argument('-s', '--secret', help='Name of the Secret').completer = Helper().secret_name_completer(self.route, "cluster")
        list_cluster.add_argument('-R', '--raw', action='store_true', default=None, help='Raw JSON output')
        list_cluster.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        list_group = list_parser.add_parser('group', help='List Group Secrets')
        list_group.add_argument('name', help='Name of the Group').completer = Helper().name_completer("group")
        list_group.add_argument('-s', '--secret', help='Name of the Secret').completer = Helper().secret_name_completer(self.route, "group")
        list_group.add_argument('-R', '--raw', action='store_true', default=None, help='Raw JSON output')
        list_group.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        ## >>>>>>> Secrets Command >>>>>>> show
        show_secrets = secrets_args.add_parser('show', help='Show Secrets')
        show_parser = show_secrets.add_subparsers(dest='entity')
        show_node = show_parser.add_parser('node', help='Show Node Secrets')
        show_node.add_argument('name', help='Name of the Node').completer = Helper().name_completer("node")
        show_node.add_argument('secret_positional', nargs='?', metavar='secret', help='Name of the Secret').completer = Helper().secret_name_completer(self.route, "node")
        show_node.add_argument('-s', '--secret', help='Name of the Secret').completer = Helper().secret_name_completer(self.route, "node")
        show_node.add_argument('-R', '--raw', action='store_true', default=None, help='Raw JSON output')
        show_node.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        show_cluster = show_parser.add_parser('cluster', help='Show Cluster Secrets')
        show_cluster.add_argument('secret_positional', nargs='?', metavar='secret', help='Name of the Secret').completer = Helper().secret_name_completer(self.route, "cluster")
        show_cluster.add_argument('-s', '--secret', help='Name of the Secret').completer = Helper().secret_name_completer(self.route, "cluster")
        show_cluster.add_argument('-R', '--raw', action='store_true', default=None, help='Raw JSON output')
        show_cluster.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        show_group = show_parser.add_parser('group', help='Show Group Secrets')
        show_group.add_argument('name', help='Name of the Group').completer = Helper().name_completer("group")
        show_group.add_argument('secret_positional', nargs='?', metavar='secret', help='Name of the Secret').completer = Helper().secret_name_completer(self.route, "group")
        show_group.add_argument('-s', '--secret', help='Name of the Secret').completer = Helper().secret_name_completer(self.route, "group")
        show_group.add_argument('-R', '--raw', action='store_true', default=None, help='Raw JSON output')
        show_group.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        ## >>>>>>> Secrets Command >>>>>>> add
        change_secrets = secrets_args.add_parser('add', help='Add A New Secret')
        change_parser = change_secrets.add_subparsers(dest='entity')
        change_node = change_parser.add_parser('node', help='Add A Node Secrets')
        change_node.add_argument('name', help='Name of the Node').completer = Helper().name_completer("node")
        change_node.add_argument('secret', help='Name of the Secret')
        change_node.add_argument('-c', '--content', action='store_true',
                                 help='Content of the Secret')
        change_node.add_argument('-qc', '--quick-content', dest='content',
                                metavar="File-Path OR In-Line", help='Content File-Path OR In-Line')
        change_node.add_argument('-p', '--path', help='Path of the Secret')
        change_node.add_argument('-o', '--owner', help='Owner of the Secret file: user or user:group, names or numeric ids')
        change_node.add_argument('-m', '--mode', help='Permissions of the Secret file, as octal digits (default 600)')
        change_node.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        change_group = change_parser.add_parser('group', help='Add A Group Secrets')
        change_group.add_argument('name', help='Name of the Group').completer = Helper().name_completer("group")
        change_group.add_argument('secret', help='Name of the Secret')
        change_group.add_argument('-c', '--content', action='store_true',
                                  help='Content of the Secret')
        change_group.add_argument('-qc', '--quick-content', dest='content',
                                metavar="File-Path OR In-Line", help='Content File-Path OR In-Line')
        change_group.add_argument('-p', '--path',help='Path of the Secret')
        change_group.add_argument('-o', '--owner', help='Owner of the Secret file: user or user:group, names or numeric ids')
        change_group.add_argument('-m', '--mode', help='Permissions of the Secret file, as octal digits (default 600)')
        change_group.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        change_cluster = change_parser.add_parser('cluster', help='Add A Cluster Secret')
        change_cluster.add_argument('secret', help='Name of the Secret')
        change_cluster.add_argument('-c', '--content', action='store_true',
                                 help='Content of the Secret')
        change_cluster.add_argument('-qc', '--quick-content', dest='content',
                                metavar="File-Path OR In-Line", help='Content File-Path OR In-Line')
        change_cluster.add_argument('-p', '--path', help='Path of the Secret')
        change_cluster.add_argument('-o', '--owner', help='Owner of the Secret file: user or user:group, names or numeric ids')
        change_cluster.add_argument('-m', '--mode', help='Permissions of the Secret file, as octal digits (default 600)')
        change_cluster.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        ## >>>>>>> Secrets Command >>>>>>> change
        change_secrets = secrets_args.add_parser('change', help='Change Secrets')
        change_parser = change_secrets.add_subparsers(dest='entity')
        change_node = change_parser.add_parser('node', help='Change Node Secrets')
        change_node.add_argument('name', help='Name of the Node').completer = Helper().name_completer("node")
        change_node.add_argument('secret', help='Name of the Secret').completer = Helper().secret_name_completer(self.route, "node")
        change_node.add_argument('-c', '--content', action='store_true',
                                 help='Content of the Secret')
        change_node.add_argument('-qc', '--quick-content', dest='content',
                                metavar="File-Path OR In-Line", help='Content File-Path OR In-Line')
        change_node.add_argument('-p', '--path', help='Path of the Secret')
        change_node.add_argument('-o', '--owner', help='Owner of the Secret file: user or user:group, names or numeric ids')
        change_node.add_argument('-m', '--mode', help='Permissions of the Secret file, as octal digits (default 600)')
        change_node.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        change_group = change_parser.add_parser('group', help='Change Group Secrets')
        change_group.add_argument('name', help='Name of the Group').completer = Helper().name_completer("group")
        change_group.add_argument('secret', help='Name of the Secret').completer = Helper().secret_name_completer(self.route, "group")
        change_group.add_argument('-c', '--content', action='store_true',
                                  help='Content of the Secret')
        change_group.add_argument('-qc', '--quick-content', dest='content',
                                metavar="File-Path OR In-Line", help='Content File-Path OR In-Line')
        change_group.add_argument('-p', '--path',help='Path of the Secret')
        change_group.add_argument('-o', '--owner', help='Owner of the Secret file: user or user:group, names or numeric ids')
        change_group.add_argument('-m', '--mode', help='Permissions of the Secret file, as octal digits (default 600)')
        change_group.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        change_cluster = change_parser.add_parser('cluster', help='Change Cluster Secrets')
        change_cluster.add_argument('secret', help='Name of the Secret').completer = Helper().secret_name_completer(self.route, "cluster")
        change_cluster.add_argument('-c', '--content', action='store_true',
                                 help='Content of the Secret')
        change_cluster.add_argument('-qc', '--quick-content', dest='content',
                                metavar="File-Path OR In-Line", help='Content File-Path OR In-Line')
        change_cluster.add_argument('-p', '--path', help='Path of the Secret')
        change_cluster.add_argument('-o', '--owner', help='Owner of the Secret file: user or user:group, names or numeric ids')
        change_cluster.add_argument('-m', '--mode', help='Permissions of the Secret file, as octal digits (default 600)')
        change_cluster.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        ## >>>>>>> Secrets Command >>>>>>> clone
        clone_secrets = secrets_args.add_parser('clone', help='Clone Secrets')
        clone_parser = clone_secrets.add_subparsers(dest='entity')
        clone_node = clone_parser.add_parser('node', help='Clone Node Secrets')
        clone_node.add_argument('name', help='Name of the Node').completer = Helper().name_completer("node")
        clone_node.add_argument('secret', help='Name of the Secret').completer = Helper().secret_name_completer(self.route, "node")
        clone_node.add_argument('newsecretname', help='New name for the Secret')
        clone_node.add_argument('-c', '--content', action='store_true',
                                help='Content of the Secret')
        clone_node.add_argument('-qc', '--quick-content', dest='content',
                                metavar="File-Path OR In-Line", help='Content File-Path OR In-Line')
        clone_node.add_argument('-p', '--path', help='Path of the Secret')
        clone_node.add_argument('-o', '--owner', help='Owner of the Secret file: user or user:group, names or numeric ids')
        clone_node.add_argument('-m', '--mode', help='Permissions of the Secret file, as octal digits (default 600)')
        clone_node.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        clone_group = clone_parser.add_parser('group', help='Clone Group Secrets')
        clone_group.add_argument('name', help='Name of the Group').completer = Helper().name_completer("group")
        clone_group.add_argument('secret', help='Name of the Secret').completer = Helper().secret_name_completer(self.route, "group")
        clone_group.add_argument('newsecretname', help='New name for the Secret')
        clone_group.add_argument('-c', '--content', action='store_true',
                                 help='Content of the Secret')
        clone_group.add_argument('-qc', '--quick-content', dest='content',
                                metavar="File-Path OR In-Line", help='Content File-Path OR In-Line')
        clone_group.add_argument('-p', '--path', help='Path of the Secret')
        clone_group.add_argument('-o', '--owner', help='Owner of the Secret file: user or user:group, names or numeric ids')
        clone_group.add_argument('-m', '--mode', help='Permissions of the Secret file, as octal digits (default 600)')
        clone_group.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        clone_cluster = clone_parser.add_parser('cluster', help='Clone Cluster Secrets')
        clone_cluster.add_argument('secret', help='Name of the Secret').completer = Helper().secret_name_completer(self.route, "cluster")
        clone_cluster.add_argument('newsecretname', help='New name for the Secret')
        clone_cluster.add_argument('-c', '--content', action='store_true',
                                 help='Content of the Secret')
        clone_cluster.add_argument('-qc', '--quick-content', dest='content',
                                metavar="File-Path OR In-Line", help='Content File-Path OR In-Line')
        clone_cluster.add_argument('-p', '--path', help='Path of the Secret')
        clone_cluster.add_argument('-o', '--owner', help='Owner of the Secret file: user or user:group, names or numeric ids')
        clone_cluster.add_argument('-m', '--mode', help='Permissions of the Secret file, as octal digits (default 600)')
        clone_cluster.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        ## >>>>>>> Secrets Command >>>>>>> delete
        remove_secrets = secrets_args.add_parser('remove', help='Remove Secrets')
        remove_parser = remove_secrets.add_subparsers(dest='entity')
        remove_node = remove_parser.add_parser('node', help='Remove Node Secrets')
        remove_node.add_argument('name', help='Name of the Node').completer = Helper().name_completer("node")
        remove_node.add_argument('secret', help='Name of the Secret').completer = Helper().secret_name_completer(self.route, "node")
        remove_node.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        remove_group = remove_parser.add_parser('group', help='Remove Group Secrets')
        remove_group.add_argument('name', help='Name of the Group').completer = Helper().name_completer("group")
        remove_group.add_argument('secret', help='Name of the Secret').completer = Helper().secret_name_completer(self.route, "group")
        remove_group.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        remove_cluster = remove_parser.add_parser('cluster', help='Remove Cluster Secrets')
        remove_cluster.add_argument('secret', help='Name of the Secret').completer = Helper().secret_name_completer(self.route, "cluster")
        remove_cluster.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        return parser


    def show_secret_table(self, uri, scope):
        """
        Fetch and render one scope of secrets. Cluster secrets arrive as a plain list
        rather than keyed by an entity name, which is why they do not go through the
        node/group rendering above.
        """
        get_list = Rest().get_data(uri)
        if get_list.status_code == 200:
            get_list = get_list.content
        else:
            Message().error_exit(get_list.content, get_list.status_code)
        self.logger.debug(f'Get List Data from Helper => {get_list}')
        if not get_list:
            return Message().show_error(f'{self.route} are not found.')
        data = get_list['config']['secrets'][scope]
        if self.args['raw']:
            return Presenter().show_json(Helper().prepare_json(data))
        table = f'{scope}{self.route}'
        fields, rows = Helper().get_secrets(table, {scope: data})
        self.logger.debug(f'Fields => {fields}')
        self.logger.debug(f'Rows => {rows}')
        return Presenter().show_table(f' << Cluster Secrets >>', fields, rows)


    def cluster_payload(self):
        """
        The request body for a cluster secret: a plain list under config:secrets:cluster,
        with the CLI-only arguments stripped out.
        """
        payload = dict(self.args)
        for remove in ['verbose', 'command', 'action', 'entity', 'raw']:
            payload.pop(remove, None)
        if payload.get('content') is False:
            payload.pop('content', None)
        if payload.get('path') is None:
            payload.pop('path', None)
        for optional in ['owner', 'mode']:
            if payload.get(optional) is None:
                payload.pop(optional, None)
        payload['name'] = payload.pop('secret')
        return payload


    def list_secrets(self):
        """
        Method to list Secrets all or only node or only group depending on the arguments.
        """
        error = False
        uri = self.route
        if self.args.get('entity') == 'cluster':
            # a cluster secret is not scoped by an entity name, so its URI stops there
            uri = f'{uri}/cluster'
            if self.args['secret'] is not None:
                uri = f'{uri}/{self.args["secret"]}'
            return self.show_secret_table(uri, 'cluster')
        if 'name' in self.args:
            uri = f'{uri}/{self.args["entity"]}/{self.args["name"]}'
            if self.args['secret'] is not None:
                uri = f'{uri}/{self.args["secret"]}'
        if self.args["entity"]:
            if self.args['name'] is None:
                error = Message().show_error('Kindly Choose a Node or Group.')
        if error is False:
            self.logger.debug(f'Secret URI => {uri}')
            get_list = Rest().get_data(uri)
            if get_list.status_code == 200:
                get_list = get_list.content
            else:
                Message().error_exit(get_list.content, get_list.status_code)
            self.logger.debug(f'Get List Data from Helper => {get_list}')
            if get_list:
                data = get_list['config']['secrets']
                if self.args['raw']:
                    json_data = Helper().prepare_json(data)
                    Presenter().show_json(json_data)
                else:
                    # every scope the daemon answered with, in the order the installer
                    # applies them: cluster, then the group's, then the node's own. A
                    # section is headed by the names it actually holds - a node's list
                    # carries its group's secrets, and those are the group's, not the
                    # node's
                    if 'cluster' in data:
                        table = f'cluster{self.route}'
                        fields, rows = Helper().get_secrets(table, {'cluster': data['cluster']})
                        Presenter().show_table(' << Cluster Secrets >>', fields, rows)
                    if 'group' in data:
                        table = f'group{self.route}'
                        fields, rows  =  Helper().get_secrets(table, data['group'])
                        self.logger.debug(f'Fields => {fields}')
                        self.logger.debug(f'Rows => {rows}')
                        if 'name' in self.args:
                            title = f' << Group {", ".join(data["group"])} Secrets >>'
                        else:
                            title = ' << Group Secrets >>'
                        Presenter().show_table(title, fields, rows)
                    if 'node' in data:
                        table = f'node{self.route}'
                        fields, rows  =  Helper().get_secrets(table, data['node'])
                        self.logger.debug(f'Fields => {fields}')
                        self.logger.debug(f'Rows => {rows}')
                        if 'name' in self.args:
                            title = f' << Node {", ".join(data["node"])} Secrets >>'
                        else:
                            title = ' << Node Secrets >>'
                        Presenter().show_table(title, fields, rows)
            else:
                Message().show_error(f'{self.route} are not found.')
        return True


    def show_secrets(self):
        """
        Method to show Secrets for node or group
        or only-one depending on the arguments.
        """
        response = False
        # one grammar for every scope: the secret may come as the positional or as -s;
        # they are kept apart because an optional positional overwrites a flag's value
        # when the flag comes first on the command line
        secret = self.args.get('secret') or self.args.get('secret_positional')
        if self.args.get('entity') == 'cluster':
            uri = f'{self.route}/cluster'
            if secret is not None:
                uri = f'{uri}/{secret}'
            return self.show_secret_table(uri, 'cluster')
        if self.args['entity'] is not None:
            uri = f'{self.route}/{self.args["entity"]}/{self.args["name"]}'
            if secret is not None:
                uri = f'{uri}/{secret}'
            self.logger.debug(f'Secret URI => {uri}')
            get_list = Rest().get_data(uri)
            if get_list.status_code == 200:
                get_list = get_list.content
            else:
                Message().error_exit(get_list.content, get_list.status_code)
            self.logger.debug(f'Get List Data from Helper => {get_list}')
            if get_list:
                data = get_list['config']['secrets']
                if self.args['raw']:
                    json_data = Helper().prepare_json(data)
                    response = Presenter().show_json(json_data)
                else:
                    # the cluster section is what every node gets before its group's and
                    # its own; leaving it out shows two scopes of the three
                    if 'cluster' in data:
                        table = f'cluster{self.route}'
                        fields, rows = Helper().filter_secret_col(table, {'cluster': data['cluster']})
                        response = Presenter().show_table_col('Cluster Secrets', fields, rows)
                    if 'group' in data:
                        table = f'group{self.route}'
                        fields, rows  = Helper().filter_secret_col(table, data['group'])
                        self.logger.debug(f'Fields => {fields}')
                        self.logger.debug(f'Rows => {rows}')
                        group_name = list(data["group"].keys())[0]
                        title = f'Group {group_name} Secrets'
                        response = Presenter().show_table_col(title, fields, rows)
                    if 'node' in data:
                        table = f'node{self.route}'
                        fields, rows  = Helper().filter_secret_col(table, data['node'])
                        self.logger.debug(f'Fields => {fields}')
                        self.logger.debug(f'Rows => {rows}')
                        title = f'Node {self.args["name"]} Secrets'
                        response = Presenter().show_table_col(title, fields, rows)
        else:
            response = Message().show_error('Either select node or group')
        return response


    def add_secrets(self):
        """
        Method to change Secrets for node or group
        depending on the arguments.
        """
        response = False
        if self.args.get('entity') == 'cluster':
            secret = self.args['secret']
            existing = Rest().get_data(f'{self.route}/cluster/{secret}')
            if existing.status_code == 200:
                Message().error_exit(f'{secret} already present in the cluster', existing.status_code)
            payload = self.cluster_payload()
            payload = Helper().prepare_payload(None, payload)
            request_data = {'config': {self.route: {'cluster': [payload]}}}
            self.logger.debug(f'Payload => {request_data}')
            # the collection endpoint, like the node and group add paths use: the
            # single-secret one reports every write as an update, which is a 204 with
            # no body and reads as a failure here
            response = Rest().post_data(self.route, 'cluster', request_data)
            if response.status_code in (201, 204):
                Message().show_success(f'Cluster secret {secret} is created.')
            else:
                Message().error_exit(response.content, response.status_code)
            return response
        if self.args['entity'] is not None:
            uri = f'{self.args["entity"]}/{self.args["name"]}'
            if self.args['secret'] is not None:
                if len(self.args["secret"]) == 1:
                    uri = f'{uri}/{self.args["secret"][0]}'
            self.logger.debug(f'Secret URI => {uri}')
            secret_uri = f'{self.route}/{self.args["entity"]}/{self.args["name"]}'
            secret_uri = f'{secret_uri}/{self.args["secret"]}'
            self.logger.debug(f'Secret URI => {secret_uri}')
            get_list = Rest().get_data(secret_uri)
            if get_list.status_code == 200:
                message = f'{self.args["secret"]} already present in {self.args["entity"]}'
                Message().error_exit(message, get_list.status_code)
            else:
                entity = self.args['entity']
                del self.args['entity']
                entity_name = self.args['name']
                for remove in ['verbose', 'command', 'action', 'name']:
                    self.args.pop(remove, None)
                if self.args['content'] is False:
                    self.args.pop('content', None)
                if self.args['path'] is None:
                    self.args.pop('path', None)
                # an attribute that was not asked for is not a request to clear it
                for optional in ['owner', 'mode']:
                    if self.args.get(optional) is None:
                        self.args.pop(optional, None)
                self.args['name'] = self.args['secret']
                self.args.pop('secret', None)
                pre_payload = {entity_name: [self.args], 'name': self.args['name']}
                payload = Helper().prepare_payload(None, pre_payload)
                payload.pop('name', None)
                if payload:
                    request_data = {'config': {self.route: {entity: payload}}}
                    self.logger.debug(f'Payload => {request_data}')
                    response = Rest().post_data(self.route, uri, request_data)
                    self.logger.debug(f'Response => {response}')
                    if response.status_code == 201:
                        Message().show_success(response.content)
                    else:
                        Message().error_exit(response.content, response.status_code)
        else:
            response = Message().show_error('Either select node or group')
        return response


    def change_secrets(self):
        """
        Method to change Secrets for node or group depending on the arguments.
        """
        response = False
        if self.args.get('entity') == 'cluster':
            secret = self.args['secret']
            existing = Rest().get_data(f'{self.route}/cluster/{secret}')
            if existing.status_code != 200:
                Message().error_exit(f'Kindly add the {secret} first in the cluster',
                                     existing.status_code)
            payload = self.cluster_payload()
            payload = Helper().prepare_payload(f'{self.route}/cluster', payload)
            request_data = {'config': {self.route: {'cluster': [payload]}}}
            self.logger.debug(f'Payload => {request_data}')
            response = Rest().post_data(self.route, f'cluster/{secret}', request_data)
            if response.status_code in (201, 204):
                Message().show_success(f'Cluster secret {secret} is updated.')
            else:
                Message().error_exit(response.content, response.status_code)
            return response
        if self.args['entity'] is not None:
            secret_uri = f'{self.route}/{self.args["entity"]}/{self.args["name"]}'
            secret_uri = f'{secret_uri}/{self.args["secret"]}'
            self.logger.debug(f'Secret URI => {secret_uri}')
            get_list = Rest().get_data(secret_uri)
            if get_list.status_code != 200:
                message = f'Kindly add the {self.args["secret"]} first in {self.args["entity"]}'
                Message().error_exit(message, get_list.status_code)
            else:
                uri = f'{self.args["entity"]}/{self.args["name"]}'
                if self.args['secret'] is not None:
                    # the single-secret endpoint, which accepts a change carrying only
                    # the attributes being changed. The bulk one demands the whole secret
                    # back, so changing a mode there means resupplying the content
                    uri = f'{uri}/{self.args["secret"]}'
                self.logger.debug(f'Secret URI => {uri}')
                entity = self.args['entity']
                del self.args['entity']
                entity_name = self.args['name']
                for remove in ['verbose', 'command', 'action', 'name']:
                    self.args.pop(remove, None)
                if self.args['content'] is False:
                    self.args.pop('content', None)
                if self.args['path'] is None:
                    self.args.pop('path', None)
                # an attribute that was not asked for is not a request to clear it
                for optional in ['owner', 'mode']:
                    if self.args.get(optional) is None:
                        self.args.pop(optional, None)
                self.args['name'] = self.args['secret']
                self.args.pop('secret', None)
                pre_payload = {entity_name: [self.args], 'name': self.args['name']}
                payload = Helper().prepare_payload(f'{self.route}/{entity}/{entity_name}', pre_payload)
                payload.pop('name', None)
                if payload:
                    request_data = {'config': {self.route: {entity: payload}}}
                    self.logger.debug(f'Payload => {request_data}')
                    response = Rest().post_data(self.route, uri, request_data)
                    self.logger.debug(f'Response => {response}')
                    if response.status_code == 204:
                        Message().show_success(f'{entity.capitalize()} {entity_name} secret {pre_payload["name"]} is updated.')
                    else:
                        Message().error_exit(response.content, response.status_code)
        else:
            response = Message().show_error('Either select node or group')
        return response


    def clone_secrets(self):
        """
        Method to Clone Secrets for node or group depending on the arguments.
        """
        response = False
        if self.args.get('entity') == 'cluster':
            secret = self.args['secret']
            payload = self.cluster_payload()
            newsecretname = payload.pop('newsecretname')
            if payload.get('content'):
                content = Helper().prepare_payload(f'{self.route}/cluster', payload)
                payload['content'] = content['content']
            payload['name'] = secret
            payload['newsecretname'] = newsecretname
            request_data = {'config': {self.route: {'cluster': [payload]}}}
            self.logger.debug(f'Payload => {request_data}')
            response = Rest().post_clone(self.route, f'cluster/{secret}', request_data)
            if response.status_code == 201:
                Message().show_success(response.content)
            else:
                Message().error_exit(response.content, response.status_code)
            return response
        if self.args['entity'] is not None:
            uri = f'{self.args["entity"]}/{self.args["name"]}/{self.args["secret"]}'
            self.logger.debug(f'Secret URI => {uri}')
            payload = {}
            entity = self.args['entity']
            del self.args['entity']
            entity_name = self.args['name']
            for remove in ['verbose', 'command', 'action', 'name']:
                self.args.pop(remove, None)
            tmp_payload = self.args
            if tmp_payload['content']:
                # the editor opens on the secret that is cloned
                tmp_payload['name'] = tmp_payload['secret']
                content = Helper().prepare_payload(f'{self.route}/{entity}/{entity_name}', tmp_payload)
                tmp_payload['content'] = content['content']
            else:
                # -c not given: say nothing about the content rather than sending the
                # flag's own False, which the daemon would store as the secret's value
                tmp_payload.pop('content', None)
            for optional in ['path', 'owner', 'mode']:
                if tmp_payload.get(optional) is None:
                    tmp_payload.pop(optional, None)
            tmp_payload['name'] = tmp_payload['secret']
            del tmp_payload['secret']
            payload[entity_name] = [tmp_payload]
            if payload:
                request_data = {'config': {self.route: {entity: payload}}}
                self.logger.debug(f'Payload => {request_data}')
                response = Rest().post_clone(self.route, uri, request_data)
                self.logger.debug(f'Response => {response}')
                if response.status_code == 201:
                    Message().show_success(response.content)
                else:
                    Message().error_exit(response.content, response.status_code)
        else:
            response = Message().show_error('Either select node or group')
        return response


    def remove_secrets(self):
        """
        Method to remove a Secrets for node or group depending on the arguments.
        """
        response = False
        abort = False
        if self.args.get('entity') == 'cluster':
            secret = self.args['secret']
            response = Rest().get_delete(self.route, f'cluster/{secret}')
            if response.status_code == 204:
                Message().show_success(f'Cluster secret {secret} is removed.')
            else:
                Message().error_exit(response.content, response.status_code)
            return response
        if self.args['entity'] is not None:
            payload = {}
            entity = self.args['entity']
            del self.args['entity']
            entity_name = self.args['name']
            del self.args['name']
            if entity and self.args['secret']:
                payload['name'] = entity
                payload['secret'] = self.args['secret']
                uri = f'{entity}/{entity_name}/{payload["secret"]}'
                self.logger.debug(f'Delete URI => {uri}')
            else:
                abort = Message().show_error('Provide Node/Group name and the secret name')
            if abort is False:
                response = Rest().get_delete(self.route, uri)
                self.logger.debug(f'Response => {response}')
                if response.status_code == 204:
                    Message().show_success(f'{entity.capitalize()} {entity_name} secret {payload["secret"]} is removed.')
                else:
                    Message().error_exit(response.content, response.status_code)
        else:
            response = Message().show_error('Either select node or group')
        return response
