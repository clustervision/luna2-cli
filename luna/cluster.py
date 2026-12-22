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
Cluster Class for the CLI
"""
__author__      = "Sumit Sharma"
__copyright__   = "Copyright 2025, Luna2 Project [CLI]"
__license__     = "GPL"
__version__     = "2.2"
__maintainer__  = "Sumit Sharma"
__email__       = "sumit.sharma@clustervision.com"
__status__      = "Development"

import os
import sys
import json
import tempfile
from textwrap import dedent
from argparse import RawDescriptionHelpFormatter
import requests
from luna.utils.helper import Helper
from luna.utils.rest import Rest
from luna.utils.log import Log
from luna.utils.constant import BOOL_CHOICES, BOOL_META
from luna.utils.message import Message
from luna.utils.arguments import Arguments

# the daemon builds or restores every table in one request
TRANSFER_TIMEOUT = 600

ROOTUS_ONLY = '''\
    Runs as root on the controller, with the controller account. When root
    has logged in as a person, run 'luna access logout' first.'''

EXPORT_DESCRIPTION = f'''\
    Writes the whole cluster configuration to a file: every table of the
    Luna database, as JSON, in the form 'luna cluster import' reads. Without
    a file the configuration is printed to the screen. The files of the
    OSImages are not part of it, see 'luna osimage export'.

    The file holds the secrets of the cluster and is readable by root only.
    A file that exists is kept, unless --force is given.

{ROOTUS_ONLY}
'''

IMPORT_DESCRIPTION = f'''\
    Replaces the whole cluster configuration with the content of a file
    written by 'luna cluster export' or by 'lexport -c -e'. Every table in
    the file is emptied and filled again. When one table fails, the daemon
    puts all of them back as they were and nothing is imported.

    The files of the OSImages are not in the file. Import those afterwards,
    one by one, with 'luna osimage import'.

{ROOTUS_ONLY}
'''

class Cluster():
    """
    Cluster Class responsible to show and change information for the Cluster
    """

    def __init__(self, args=None, parser=None, subparsers=None):
        self.logger = Log.get_logger()
        self.args = args
        self.table = "cluster"
        if self.args:
            if self.args["action"] is None:
                self.cluster_info()
            elif self.args["action"] == 'show':
                self.cluster_info()
            elif self.args["action"] == 'change':
                self.change_cluster()
            elif self.args["action"] == 'showmounts':
                self.showmounts_cluster()
            elif self.args["action"] == 'addmount':
                Helper().add_mount(self.table, self.args)
            elif self.args["action"] == 'removemount':
                Helper().remove_mount(self.table, self.args)
            elif self.args["action"] == 'export':
                self.export_cluster()
            elif self.args["action"] == 'import':
                self.import_cluster()
            else:
                Message().show_warning('Use change as an argument to make an change in cluster.')
        else:
            self.get_arguments(parser, subparsers)


    def get_arguments(self, parser, subparsers):
        """
        Method will provide all the arguments related to the Cluster class.
        """
        controllers = Helper().get_controllers()
        cluster_menu = Helper().get_help_message(subparsers, self.table)
        Arguments().common_list_args(cluster_menu)
        cluster_args = cluster_menu.add_subparsers(dest='action', title='commands', description='Available cluster operations')
        cluster_show = cluster_args.add_parser('show', help='Show Cluster configuration details')
        cluster_show.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        cluster_showmounts = cluster_args.add_parser('showmounts', help="Show the Cluster's Network Mounts")
        Arguments().common_list_args(cluster_showmounts)
        cluster_addmount = cluster_args.add_parser('addmount', help="Add one Network Mount to the Cluster's document, or replace the one at its path")
        cluster_addmount.add_argument('-qmnt', '--quick-mount', dest='mount', required=True, metavar="File-Path OR In-Line",
                                      help='One mount entry, YAML or JSON, e.g. {path: /trinity/scratch, server: controller}')
        cluster_removemount = cluster_args.add_parser('removemount', help="Remove one Network Mount from the Cluster's document by its path")
        cluster_removemount.add_argument('path', help='Mountpoint of the entry to remove')
        cluster_export = cluster_args.add_parser('export', help='Export the whole Cluster configuration to a file, or to the screen',
                                                 formatter_class=RawDescriptionHelpFormatter, description=dedent(EXPORT_DESCRIPTION))
        cluster_export.add_argument('archive', nargs='?', help='File to write the Cluster configuration to. Without it the configuration is printed')
        cluster_export.add_argument('--force', action='store_true', default=None, help='Overwrite the file when it exists')
        cluster_export.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        cluster_import = cluster_args.add_parser('import', help='Import the whole Cluster configuration from a file',
                                                 formatter_class=RawDescriptionHelpFormatter, description=dedent(IMPORT_DESCRIPTION))
        cluster_import.add_argument('archive', help='File written by luna cluster export')
        cluster_import.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        cluster_change = cluster_args.add_parser('change', help='Change Cluster')
        cluster_change.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        for controller in controllers:
            cluster_change.add_argument(f"--{controller}", metavar='<IP Address>', help=f"Controller {controller} IP address")
        cluster_change.add_argument('-cn', '--controller_network', help='Network name to use when changing controller IP address outside current network scope')
        cluster_change.add_argument('-n', '--name', help='New Name For Cluster')
        cluster_change.add_argument('-u', '--user', help='Cluster User')
        cluster_change.add_argument('-T', '--ntp_server', metavar='N.N.N.N', help='NTP IP address')
        cluster_change.add_argument('-P', '--packing_bootpause', choices=BOOL_CHOICES,
                                    metavar=BOOL_META, help='Node booting paused until osimage packing is finished')
        cluster_change.add_argument('-C', '--createnode_ondemand', choices=BOOL_CHOICES,
                                    metavar=BOOL_META, help='On Demand Nodes')
        cluster_change.add_argument('-M', '--createnode_macashost', choices=BOOL_CHOICES,
                                    metavar=BOOL_META, help='On Demand Nodes use macaddress as hostname')
        cluster_change.add_argument('-N', '--nextnode_discover', choices=BOOL_CHOICES,
                                    metavar=BOOL_META, help='Discover Next Node')
        cluster_change.add_argument('-ns', '--nameserver_ip', help='Name Server IP address')
        cluster_change.add_argument('-fs', '--forwardserver_ip', help='DNS Forward Server IP address')
        cluster_change.add_argument('-d', '--domain_search', help='Domain Search')
        cluster_change.add_argument('-bl', '--bind_legacy', choices=BOOL_CHOICES,
                                    metavar=BOOL_META, help='Legacy BIND mode (enables dnssec-enable directive)')
        cluster_change.add_argument('-de', '--dnssec_enable', choices=BOOL_CHOICES,
                                    metavar=BOOL_META, help='Enable DNSSEC (only effective when bind_legacy is on)')
        cluster_change.add_argument('-dv', '--dnssec_validation', choices=BOOL_CHOICES,
                                    metavar=BOOL_META, help='Enable DNSSEC validation (skipped if dnssec_enable is no)')
        cluster_change.add_argument('-t', '--technical_contacts',  help='Technical Contact')
        cluster_change.add_argument('-p', '--provision_method', help='Provision Method')
        cluster_change.add_argument('-f', '--provision_fallback', help='Provision Fallback')
        cluster_change.add_argument('--install-mode', dest='install_mode',
                                    choices=['auto', 'sync', 'full', 'local', 'memboot', 'sanitize', 'legacy'],
                                    help='Install Mode')
        cluster_change.add_argument('-mnt', '--mounts', action='store_true',
                                    help='Network mounts document (YAML or JSON)')
        cluster_change.add_argument('-qmnt', '--quick-mounts', dest='mounts',
                                    metavar="File-Path OR In-Line", help='Network mounts YAML/JSON File-Path OR In-Line')
        cluster_change.add_argument('-s', '--security', choices=BOOL_CHOICES,
                                    metavar=BOOL_META, help='Secure mode: a Node gets its token with its TPM SHA256, not with username and password')
        cluster_change.add_argument('--debug', choices=BOOL_CHOICES,
                                    metavar=BOOL_META, help='Debug Mode')
        return parser


    def cluster_info(self):
        """
        This method to show the cluster information.
        """
        return Helper().show_data(self.table, self.args)


    def change_cluster(self):
        """
        This method update the luna cluster.
        """
        return Helper().update_record(self.table, self.args)


    def showmounts_cluster(self):
        """
        Method to show the cluster's network mounts document.
        """
        return Helper().show_mounts(self.table, self.args)


    def export_cluster(self):
        """
        Method to write the whole cluster configuration, as the daemon exports it, to a file or the screen.
        """
        Helper().require_rootus()
        archive = self.args['archive']
        if archive and os.path.exists(archive) and not self.args['force']:
            Message().error_exit(f'{archive} already exists. Kindly use another name, or --force to overwrite it')
        try:
            response = Rest().get_raw('config/cluster/export', timeout=TRANSFER_TIMEOUT, log_body=False, raise_timeout=True)
        except requests.exceptions.Timeout:
            Message().error_exit(f'No answer from the daemon within {TRANSFER_TIMEOUT} seconds. Nothing is exported')
        if response.status_code != 200:
            Message().error_exit(f'Cluster configuration is not exported: {Helper().answer_message(response)}')
        if not archive:
            sys.stdout.write(f'{response.text}\n')
            return True
        # the export holds the cluster's secrets: never readable by others, never half written
        partial = None
        try:
            handle, partial = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(archive)))
            with os.fdopen(handle, 'wb') as export:
                export.write(response.content)
            os.replace(partial, archive)
        except OSError as exp:
            if partial and os.path.exists(partial):
                os.unlink(partial)
            Message().error_exit(f'{archive} is not written: {exp}')
        return Message().show_success(f'Cluster configuration is exported to {archive}.')


    def import_cluster(self):
        """
        Method to replace the whole cluster configuration with the content of an exported file.
        """
        Helper().require_rootus()
        archive = self.args['archive']
        try:
            with open(archive, 'r', encoding='utf-8') as export:
                payload = json.load(export)
        except (OSError, ValueError) as exp:
            Message().error_exit(f'{archive} is not imported: {exp}')
        try:
            response = Rest().post_raw('config/cluster/import', payload=payload, timeout=TRANSFER_TIMEOUT,
                                       raise_timeout=True)
        except requests.exceptions.Timeout:
            Message().error_exit(f'No answer from the daemon within {TRANSFER_TIMEOUT} seconds. The import may still '
                                 'be running, kindly check the daemon log before importing again')
        if response.status_code != 201:
            Message().error_exit(f'Cluster configuration is not imported: {Helper().answer_message(response)}')
        return Message().show_success(f'Cluster configuration is imported from {archive}.')
