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
Main Class for the CLI
"""
__author__      = "Sumit Sharma"
__copyright__   = "Copyright 2025, Luna2 Project [CLI]"
__license__     = "GPL"
__version__     = "2.2"
__maintainer__  = "Sumit Sharma"
__email__       = "sumit.sharma@clustervision.com"
__status__      = "Development"

import os
import shutil
import tempfile
from textwrap import dedent
from argparse import RawDescriptionHelpFormatter
from operator import methodcaller
from time import sleep, time
from multiprocessing import Process
from luna.utils.helper import Helper
from luna.utils.rest import Rest
from luna.utils.log import Log
from luna.utils.constant import actions
from luna.utils.message import Message
from luna.utils.arguments import Arguments
from luna.utils.presenter import Presenter
from luna.utils import imagearchive
from luna.utils.imagearchive import ArchiveError

ROOT_ONLY = '''\
    Runs as root on the controller that holds the files of the OSImage, with
    the controller account. When root has logged in as a person, run
    'luna access logout' first.'''

EXPORT_DESCRIPTION = f'''\
    Writes one OSImage to an archive: its files, packed the way
    'luna osimage pack' packs them, and its settings. The archive is a tar
    file that 'luna osimage import' and lexport both read. Tags are not
    part of it.

    The files are packed in the working directory first (--tmp, /tmp by
    default) and then written to the archive, so both places need room for
    the packed OSImage.

    The archive holds the secrets of the OSImage and is readable by root
    only. An archive that exists is kept, unless --force is given.

{ROOT_ONLY}
'''

IMPORT_DESCRIPTION = f'''\
    Creates an OSImage from an archive written by 'luna osimage export' or
    by 'lexport -o -e': unpacks its files at the image path and stores its
    settings. --name and --path import it as another OSImage.

    An OSImage that exists is kept, unless --force is given. With --force
    the OSImage is deleted through the daemon and created again from the
    archive: its settings and its files both come from the archive, and its
    tags go with the old OSImage. The daemon refuses to delete an OSImage
    that nodes or groups use, and removes the old files itself. An image
    path that exists is never replaced, unless it is the path of the
    OSImage that --force deletes. A path at the root of the file system or
    a mount point is refused, with or without --force.

    The files are unpacked beside the image path before anything is
    deleted, and take its place once the daemon has deleted the old
    OSImage. This needs room for the packed OSImage in the working
    directory (--tmp, /tmp by default), and room for the new files next to
    the ones being replaced.

    The imported OSImage still names the kernel, ramdisk and image file of
    the original. Pack it with 'luna osimage pack' before nodes boot from it.

{ROOT_ONLY}
'''

class OSImage():
    """
    OSImage Class responsible to show, list, add, change,
    remove, rename, clone, pack and kernel update for the OSImage.
    """

    def __init__(self, args=None, parser=None, subparsers=None):
        self.logger = Log.get_logger()
        self.args = args
        self.table = "osimage"
        self.actions = actions(self.table)
        self.tag_actions = actions("tag_osimage")
        if self.args:
            self.logger.debug(f'Arguments Supplied => {self.args}')
            if self.args["action"] in self.actions:
                if self.args["action"] == 'tag':
                    if self.args["tag_action"] is None:
                        call = methodcaller('list_tag')
                        call(self)
                    else:
                        call = methodcaller(f'{self.args["tag_action"]}_tag')
                        call(self)
                else:
                    call = methodcaller(f'{self.args["action"]}_osimage')
                    call(self)
            else:
                Message().show_warning(f'Kindly choose from {self.actions}.')
        else:
            self.get_arguments(parser, subparsers)


    def get_arguments(self, parser, subparsers):
        """
        Method will provide all the arguments related to the OSImage class.
        """
        osimage_menu = Helper().get_help_message(subparsers, self.table)
        osimage_args = osimage_menu.add_subparsers(dest='action', title='commands', description='Available osimage operations')
        osimage_list = osimage_args.add_parser('list', help='Lists available OSImages')
        Arguments().common_list_args(osimage_list, True)
        osimage_show = osimage_args.add_parser('show', help='Show a OSImage')
        osimage_show.add_argument('name', help='OSImage Name').completer = Helper().name_completer(self.table)
        Arguments().common_list_args(osimage_show)
        osimage_member = osimage_args.add_parser('member', help='Lists which nodes are using the OSImage')
        osimage_member.add_argument('name', help='OSImage Name').completer = Helper().name_completer(self.table)
        Arguments().common_list_args(osimage_member)
        osimage_add = osimage_args.add_parser('add', help='Add an OSImage')
        osimage_add.add_argument('name', help='OSImage Name')
        Arguments().common_osimage_args(osimage_add)
        osimage_create = osimage_args.add_parser('create', help='Create an OSImage and build its content')
        osimage_create.add_argument('name', help='OSImage Name')
        Arguments().common_osimage_args(osimage_create)
        osimage_change = osimage_args.add_parser('change', help='Change OSImage setting and parameters')
        osimage_change.add_argument('name', help='OSImage Name').completer = Helper().name_completer(self.table)
        Arguments().common_osimage_args(osimage_change)
        osimage_change.add_argument('-t', '--tag', help='Set an OSImage Tag. Tags are used to label or version a packed OSImage')
        osimage_clone = osimage_args.add_parser('clone', help='Clone an OSImage')
        osimage_clone.add_argument('name', help='OSImage Name').completer = Helper().name_completer(self.table)
        Arguments().common_osimage_args(osimage_clone)
        osimage_clone.add_argument('-t', '--tag', help='Set an OSImage Tag. Tags are used to label or version a packed OSImage')
        osimage_clone.add_argument('--nocopy', action='store_true', default=None, help='Clone but without copying files')
        osimage_clone.add_argument('-b', '--bare', action='store_true', default=None, help='Bare clone, i.e. without packing')
        osimage_clone.add_argument('newosimage', help='New OSImage Name')
        osimage_rename = osimage_args.add_parser('rename', help='Rename OSImage')
        osimage_rename.add_argument('name', help='OSImage Name').completer = Helper().name_completer(self.table)
        osimage_rename.add_argument('newosimage', help='New OSImage Name')
        osimage_rename.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        osimage_remove = osimage_args.add_parser('remove', help='Remove an OSImage')
        osimage_remove.add_argument('name', help='Name of the OSImage').completer = Helper().name_completer(self.table)
        osimage_remove.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        osimage_pack = osimage_args.add_parser('pack', help='Pack an OSImage')
        osimage_pack.add_argument('name', help='Name of the OSImage').completer = Helper().name_completer(self.table)
        osimage_pack.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        osimage_cancel = osimage_args.add_parser('cancel', help='Cancel an in-flight OSImage pack or build')
        osimage_cancel.add_argument('name', help='Name of the OSImage').completer = Helper().name_completer(self.table)
        osimage_cancel.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        osimage_updatecerts = osimage_args.add_parser('updatecerts', help="Refresh the controller's RHSM CA certificates (/etc/rhsm/ca/) inside an OSImage")
        osimage_updatecerts.add_argument('name', help='Name of the OSImage').completer = Helper().name_completer(self.table)
        osimage_updatecerts.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        osimage_kernel = osimage_args.add_parser('kernel', help='Change the Kernel Version')
        osimage_kernel.add_argument('name', help='Name of the OSImage').completer = Helper().name_completer(self.table)
        osimage_kernel.add_argument('-r', '--initrdfile', help='Initrd or ramdisk File')
        osimage_kernel.add_argument('-f', '--kernelfile', help='Kernel File')
        osimage_kernel.add_argument('-k', '--kernelversion', help='Kernel Version')
        osimage_kernel.add_argument('-b', '--bare', action='store_true', default=None,
                                    help='Bare operation, i.e. without packing')
        osimage_kernel.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        osimage_export = osimage_args.add_parser('export', help='Export an OSImage, its files and its settings, to one archive',
                                                 formatter_class=RawDescriptionHelpFormatter, description=dedent(EXPORT_DESCRIPTION))
        osimage_export.add_argument('name', help='Name of the OSImage').completer = Helper().name_completer(self.table)
        osimage_export.add_argument('archive', nargs='?', help='Archive to write. Default is <cluster>-<name>-<time>.tar in the current directory')
        osimage_export.add_argument('--force', action='store_true', default=None, help='Overwrite the archive when it exists')
        osimage_export.add_argument('--tmp', dest='tmpdir', default='/tmp', metavar='DIR', help='Working directory with room for the packed OSImage. Default is /tmp')
        osimage_export.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        osimage_import = osimage_args.add_parser('import', help='Import an OSImage, its files and its settings, from an archive',
                                                 formatter_class=RawDescriptionHelpFormatter, description=dedent(IMPORT_DESCRIPTION))
        osimage_import.add_argument('archive', help='Archive written by luna osimage export')
        osimage_import.add_argument('-n', '--name', help='Import under this OSImage Name instead of the one in the archive')
        osimage_import.add_argument('-p', '--path', help='Path of the image, instead of the one in the archive')
        osimage_import.add_argument('--force', action='store_true', default=None, help='Delete the OSImage when it exists and create it again from the archive')
        osimage_import.add_argument('--tmp', dest='tmpdir', default='/tmp', metavar='DIR', help='Working directory with room for the packed OSImage. Default is /tmp')
        osimage_import.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')

        tag_menu = osimage_args.add_parser('tag', help='OSImage Tags. Tags are used to label or version a packed OSImage')
        tag_menu.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        tag_menu.add_argument('-R', '--raw', action='store_true', default=None, help='Raw JSON output')
        tag_args = tag_menu.add_subparsers(dest='tag_action')

        tag_show = tag_args.add_parser('show', help='Show details for an OSImage Tag')
        tag_show.add_argument('name', help='OSImage Name').completer = Helper().name_completer(self.table)
        Arguments().common_list_args(tag_show)

        tag_change = tag_args.add_parser('change', help='Change an OSImage Tag')
        tag_change.add_argument('name', help='OSImage Name').completer = Helper().name_completer(self.table)
        tag_change.add_argument('tag', help='OSImage Tag Name')
        tag_change.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')

        tag_remove = tag_args.add_parser('remove', help='Delete an OSImage Tag')
        tag_remove.add_argument('name', help='OSImage Name').completer = Helper().name_completer(self.table)
        tag_remove.add_argument('tag', help='OSImage Tag Name')
        tag_remove.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')


        return parser


    def list_osimage(self):
        """
        This method list all osimages.
        """
        return Helper().get_list(self.table, self.args)


    def show_osimage(self):
        """
        This method show a specific osimage.
        """
        return Helper().show_data(self.table, self.args)


    def member_osimage(self):
        """
        This method will show all Nodes boots with the OSimage.
        """
        return Helper().member_record(self.table, self.args)


    def add_osimage(self):
        """
        This method add a osimage.
        """
        return Helper().add_record(self.table, self.args)


    def create_osimage(self):
        """
        This method adds a osimage and has its content built and packed.

        The record is made through the same path add uses, and the build is then
        followed on the generic status channel: what a build reports is free-text
        progress per stage, which the control channel's parser cannot read.
        """
        name = self.args['name']
        Helper().add_record(self.table, self.args)
        result = Rest().get_raw(f'config/{self.table}/{name}/_create')
        if result.status_code != 200:
            Message().show_failed_exit(f'[ FAILED ] Image {name} not created: '
                                       f'{Helper().answer_message(result)}.')
        http_response = result.json() if result.content else {}
        if http_response.get('message'):
            Message().show_success(f'{http_response["message"]}')
        request_id = http_response.get('request_id')
        if not request_id:
            # the record is made, so this is not a refusal to report as one: there is
            # simply no stream to follow, and the build's outcome lives only there
            Message().show_failed_exit(f'[ FAILED ] Image {name}: no build was queued.')
        # a create the daemon deduplicated answers with the earlier one's id, and
        # following that stream is the point: both operators watch the one build
        if not Helper().dig_status(request_id, 1, route='config'):
            Message().show_failed_exit(f'[ FAILED ] Image {name} not created.')
        Message().show_success(f'[========] Image {name} created.')
        return True


    def change_osimage(self):
        """
        This method update a osimage.
        """
        return Helper().update_record(self.table, self.args)


    def rename_osimage(self):
        """
        This method rename a osimage.
        """
        return Helper().rename_record(self.table, self.args, self.args["newosimage"])


    def remove_osimage(self):
        """
        This method remove a osimage.
        """
        return Helper().delete_record(self.table, self.args)


    def clone_osimage(self):
        """
        This method clone a osimage.
        """
        response = None
        for remove in ['verbose', 'command', 'action']:
            self.args.pop(remove, None)
        payload = Helper().prepare_payload(self.table, self.args)
        request_data = {'config':{self.table:{payload['name']: payload}}}
        self.logger.debug(f'Payload => {request_data}')
        result = Rest().post_clone(self.table, payload['name'], request_data)
        if result.status_code == 201:
            # a clone that copies nothing is created on the spot, like any other add
            response = True
        elif result.status_code == 200:
            http_response = result.content
            if 'request_id' in http_response.keys():
                process1 = Process(target=Helper().loader, args=("OSImage Cloning...",))
                process1.start()
                uri = f'config/status/{http_response["request_id"]}'
                def dig_packing_status(uri):
                    task_status = 200
                    result = Rest().get_raw(route=uri, noexit=True)
                    if isinstance(result, bool):
                        sleep(2)
                        return 503
                    elif result.status_code == 404:
                        pass
                    elif result.status_code == 200:
                        http_response = result.json()
                        if 'status' in http_response and isinstance(http_response['status'], int):
                            task_status = http_response['status']
                        if http_response['message']:
                            message = http_response['message'].split(';;')
                            for msg in message:
                                sleep(1)
                                Message().show_success(f'{msg}')
                        if task_status == 404: # even if the image is not found, we fail
                            return 500
                        elif task_status != 200:
                            return task_status
                    else:
                        Message().show_error(Helper().answer_message(result), result.status_code)
                    return result.status_code
            response = True
            status = 200
            try:
                while status != 404:
                    status = dig_packing_status(uri)
                    if status in [500, 501, 503]:
                        response = False
                    sleep(2)
            finally:
                process1.terminate()
        if response:
            Message().show_success(f'[========] OSImage {self.args["newosimage"]} Cloned.')
        elif response is None:
            Message().show_failed_exit(f'[ FAILED ] Image {self.args["name"]} not Cloned: {result.content}.')
        else:
            Message().show_failed_exit(f'[ FAILED ] Image {self.args["name"]} not Cloned.')
        return response


    def pack_osimage(self):
        """
        This method pack a osimage.
        """
        response = None
        uri = f'config/{self.table}/{self.args["name"]}/_pack'
        result = Rest().get_raw(uri)
        if result.status_code == 200:
            http_response = result.json()
            if http_response['message']:
                if len(http_response['message']) > 5:
                    message = http_response['message'].split(';;')
                    for msg in message:
                        sleep(2)
                        Message().show_success(f'{msg}')
                else:
                    Message().show_success(f'{http_response["message"]}')

            if 'request_id' in http_response.keys():
                process1 = Process(target=Helper().loader, args=("OSImage Packing...",))
                process1.start()
                uri = f'config/status/{http_response["request_id"]}'
                def dig_packing_status(uri):
                    task_status = 200
                    result = Rest().get_raw(route=uri, noexit=True)
                    if isinstance(result, bool):
                        sleep(2)
                        return 503
                    elif result.status_code == 404:
                        pass
                    elif result.status_code == 200:
                        http_response = result.json()
                        if 'status' in http_response and isinstance(http_response['status'], int):
                            task_status = http_response['status']
                        if http_response['message']:
                            if len(http_response['message']) > 5:
                                message = http_response['message'].split(';;')
                                for msg in message:
                                    sleep(1)
                                    Message().show_success(f'{msg}')
                            else:
                                Message().show_success(f'{http_response["message"]}')
                        if task_status == 404: # even if the image is not found, we fail
                            return 500
                        elif task_status != 200:
                            return task_status
                    else:
                        Message().show_error(Helper().answer_message(result), result.status_code)
                        return 500
                    return result.status_code
            response = True
            status = 200
            try:
                while status != 404:
                    sleep(2) # yes, before.
                    status = dig_packing_status(uri)
                    if status in [500, 501, 503]:
                        response = False
            finally:
                process1.terminate()
        if response:
            Message().show_success(f'[========] Image {self.args["name"]} Packed.')
        elif response is None:
            Message().show_failed_exit(f'[ FAILED ] Image {self.args["name"]} not Packed: {Helper().answer_message(result)}.')
        else:
            Message().show_failed_exit(f'[ FAILED ] Image {self.args["name"]} not Packed.')
        return response


    def cancel_osimage(self):
        """
        This method cancels an in-flight pack or build for an osimage: for a pack the daemon
        stops the worker and clears its queue chain, so the image can be packed again.
        """
        uri = f'config/{self.table}/{self.args["name"]}/_cancel'
        result = Rest().get_raw(uri)
        if result.status_code == 200:
            http_response = result.json()
            Message().show_success(f'{http_response["message"]}')
            return True
        Message().show_failed_exit(f'[ FAILED ] Image {self.args["name"]} not cancelled: {Helper().answer_message(result)}.')
        return False


    def updatecerts_osimage(self):
        """
        This method refreshes the controller's RHSM CA certificates
        (/etc/rhsm/ca/) inside an osimage. The Satellite/Katello and Red Hat CA
        keys are rotated roughly every 6 months; a stale CA breaks dnf inside
        the image.
        """
        response = None
        uri = f'config/{self.table}/{self.args["name"]}/_updatecerts'
        result = Rest().get_raw(uri)
        if result.status_code == 200:
            http_response = result.json()
            if http_response['message']:
                if len(http_response['message']) > 5:
                    message = http_response['message'].split(';;')
                    for msg in message:
                        sleep(2)
                        Message().show_success(f'{msg}')
                else:
                    Message().show_success(f'{http_response["message"]}')

            if 'request_id' in http_response.keys():
                process1 = Process(target=Helper().loader, args=("OSImage Certificate Updating...",))
                process1.start()
                uri = f'config/status/{http_response["request_id"]}'
                def dig_packing_status(uri):
                    task_status = 200
                    result = Rest().get_raw(route=uri, noexit=True)
                    if isinstance(result, bool):
                        sleep(2)
                        return 503
                    elif result.status_code == 404:
                        pass
                    elif result.status_code == 200:
                        http_response = result.json()
                        if 'status' in http_response and isinstance(http_response['status'], int):
                            task_status = http_response['status']
                        if http_response['message']:
                            if len(http_response['message']) > 5:
                                message = http_response['message'].split(';;')
                                for msg in message:
                                    sleep(1)
                                    Message().show_success(f'{msg}')
                            else:
                                Message().show_success(f'{http_response["message"]}')
                        if task_status == 404: # even if the image is not found, we fail
                            return 500
                        elif task_status != 200:
                            return task_status
                    else:
                        Message().show_error(Helper().answer_message(result), result.status_code)
                        return 500
                    return result.status_code
            response = True
            status = 200
            try:
                while status != 404:
                    sleep(2) # yes, before.
                    status = dig_packing_status(uri)
                    if status in [500, 501, 503]:
                        response = False
            finally:
                process1.terminate()
        if response:
            Message().show_success(f'[========] Image {self.args["name"]} certificates updated.')
        elif response is None:
            Message().show_failed_exit(f'[ FAILED ] Image {self.args["name"]} certificates not updated: {Helper().answer_message(result)}.')
        else:
            Message().show_failed_exit(f'[ FAILED ] Image {self.args["name"]} certificates not updated.')
        return response


    def kernel_osimage(self):
        """
        This method change kernel version and pack a osimage again.
        """
        for remove in ['verbose', 'command', 'action']:
            self.args.pop(remove, None)
        payload = Helper().prepare_payload(self.table, self.args)
        request_data = {'config':{self.table:{payload['name']: payload}}}
        self.logger.debug(f'Payload => {request_data}')
        self.logger.debug(f'Change Kernel URI => {payload["name"]}/kernel')
        result = Rest().post_data(self.table, payload['name']+'/kernel', request_data)
        if result.status_code == 204:
            Message().show_success(f'OSImage {self.args["name"]} Kernel is updated.')
        elif result.status_code == 200:
            response = None
            http_response = result.content
            if http_response['message']:
                if len(http_response['message']) > 5:
                    message = http_response['message'].split(';;')
                    for msg in message:
                        sleep(2)
                        Message().show_success(f'{msg}')
                else:
                    Message().show_success(f'{http_response["message"]}')

            if 'request_id' in http_response.keys():
                process1 = Process(target=Helper().loader, args=("OSImage Kernel Updating...",))
                process1.start()
                uri = f'config/status/{http_response["request_id"]}'
                def dig_packing_status(uri):
                    task_status = 200
                    result = Rest().get_raw(route=uri, noexit=True)
                    if isinstance(result, bool):
                        sleep(2)
                        return 503
                    elif result.status_code == 404:
                        pass
                    elif result.status_code == 200:
                        http_response = result.json()
                        if 'status' in http_response and isinstance(http_response['status'], int):
                            task_status = http_response['status']
                        if http_response['message']:
                            message = http_response['message'].split(';;')
                            for msg in message:
                                sleep(1)
                                Message().show_success(f'{msg}')
                        if task_status == 404: # even if the image is not found, we fail
                            return 500
                        elif task_status != 200:
                            return task_status
                    else:
                        Message().show_error(Helper().answer_message(result), result.status_code)
                    return result.status_code
            response = True
            status = 200
            try:
                while status != 404:
                    sleep(2) # yes, before.
                    status = dig_packing_status(uri)
                    if status in [500, 501, 503]:
                        response = False
            finally:
                process1.terminate()
            if response:
                Message().show_success(f'[========] Image {self.args["name"]} Packed.')
            elif response is None:
                Message().show_failed_exit(f'[ FAILED ] Image {self.args["name"]} not Packed: {result.content}.')
            else:
                Message().show_failed_exit(f'[ FAILED ] Image {self.args["name"]} not Packed.')
        else:
            Message().error_exit(f'{result.content}', result.status_code)
        return True


    def transfer_checks(self):
        """
        An image tree is root's: anyone else packs an archive that looks whole and is not.
        """
        if os.geteuid() != 0:
            Message().error_exit('This command reads or writes the files of an OSImage. Kindly run it as root '
                                 'on the controller that holds them')
        Helper().require_rootus()
        if not os.path.isdir(self.args['tmpdir']):
            Message().error_exit(f'{self.args["tmpdir"]} is not a directory. Kindly give a working directory with --tmp')


    def export_osimage(self):
        """
        This method writes an osimage, its files and its settings, to one archive.
        """
        self.transfer_checks()
        name = self.args['name']
        response = Rest().get_raw(f'config/{self.table}/{name}')
        if response.status_code != 200:
            Message().show_failed_exit(f'[ FAILED ] Image {name} not exported: {Helper().answer_message(response)}.')
        record = response.json()['config'][self.table][name]
        cluster = Rest().get_raw('config/cluster')
        cluster = (cluster.json()['config']['cluster'].get('name') if cluster.status_code == 200 else None) or 'cluster'
        archive = self.args['archive'] or f'{cluster}-{name}-{int(time())}.tar'
        if os.path.exists(archive) and not self.args['force']:
            Message().error_exit(f'{archive} already exists. Kindly use another name, or --force to overwrite it')
        workdir = None
        try:
            path = record.get('path')
            if not path or not os.path.isabs(path) or not os.path.isdir(path):
                raise ArchiveError(f'its path {path} is not a directory on this controller')
            workdir = tempfile.mkdtemp(prefix='luna-osimage-', dir=self.args['tmpdir'])
            packed = os.path.join(workdir, 'image.tar.bz2')
            Message().show_success(f'Packing {path}, this can take a while.')
            imagearchive.pack_tree(path, packed)
            imagearchive.write_bundle(archive, imagearchive.plain_record(record), packed,
                                      imagearchive.member_name(cluster, name))
        except (ArchiveError, OSError) as exp:
            Message().show_failed_exit(f'[ FAILED ] Image {name} not exported: {exp}.')
        finally:
            if workdir:
                shutil.rmtree(workdir, ignore_errors=True)
        return Message().show_success(f'[========] Image {name} exported to {archive}.')


    def import_osimage(self):
        """
        This method creates an osimage from an archive, with --force in place of the one
        of that name. The files are unpacked beside the image path before the daemon is
        asked to delete the old osimage, so a refusal up to that point changes nothing.
        The old files are the daemon's to remove, never this command's.
        """
        self.transfer_checks()
        archive, force = self.args['archive'], self.args['force']
        workdir, staging, after = None, None, ''
        try:
            workdir = tempfile.mkdtemp(prefix='luna-osimage-', dir=self.args['tmpdir'])
            record, packed = imagearchive.read_bundle(archive, workdir)
            record = imagearchive.plain_record(record)
            name = record['name'] = self.args['name'] or record['name']
            path = record['path'] = imagearchive.safe_image_path(self.args['path'] or record.get('path'))
            response = Rest().get_raw(f'config/{self.table}/{name}')
            if response.status_code == 200 and not force:
                raise ArchiveError(f'OSImage {name} already exists. Kindly use another name with --name, or --force to replace it')
            if response.status_code not in (200, 404):
                raise ArchiveError(Helper().answer_message(response))
            existing = response.json()['config'][self.table][name] if response.status_code == 200 else None
            if os.path.lexists(path):
                if not existing or path != os.path.normpath(existing.get('path') or ''):
                    raise ArchiveError(f'Image path {path} already exists. Kindly use another path with --path')
                if os.path.islink(path) or not os.path.isdir(path):
                    raise ArchiveError(f'Image path {path} is not a directory')
                mounted = imagearchive.mounts_below(path)
                if mounted:
                    raise ArchiveError(f'Image path {path} is in use: still mounted below it: {", ".join(mounted)}')
            os.makedirs(os.path.dirname(path), exist_ok=True)
            staging = tempfile.mkdtemp(prefix=f'.{os.path.basename(path)}.import-', dir=os.path.dirname(path))
            Message().show_success(f'Unpacking into {path}, this can take a while.')
            imagearchive.unpack_tree(packed, staging)
            if existing:
                response = Rest().get_delete(self.table, name)
                if response.status_code != 204:
                    raise ArchiveError(Helper().answer_message(response))
                after = f'. OSImage {name} is deleted and nothing else was changed: kindly import again once {path} is free'
            if os.path.lexists(path):
                raise ArchiveError(f'Image path {path} is still in use' + ('' if existing else ' and nothing was changed'))
            os.rename(staging, path)
            staging = None
            after = f'. The files of the archive are at {path}, without an OSImage'
            try:
                response = Rest().post_raw(f'config/{self.table}/{name}', {'config': {self.table: {name: record}}})
            except SystemExit as stop:
                # Rest has said why it is leaving; the create may or may not have landed
                after = f'. The files of the archive are at {path}. Kindly check with luna osimage show {name} whether the OSImage is there'
                raise ArchiveError('the daemon did not confirm the OSImage') from stop
            if response.status_code not in (201, 204):
                raise ArchiveError(Helper().answer_message(response))
        except (ArchiveError, OSError) as exp:
            Message().show_failed_exit(f'[ FAILED ] {archive} not imported: {exp}{after}.')
        finally:
            for leftover in (workdir, staging):
                if leftover:
                    shutil.rmtree(leftover, ignore_errors=True)
        return Message().show_success(f'[========] Image {name} imported at {path}. Kindly pack it with '
                                      f'luna osimage pack {name} before nodes boot from it.')


    def list_tag(self):
        """
        This method list all osimage Tags.
        """
        return Helper().get_list("osimagetag", self.args)


    def show_tag(self):
        """
        This method show a specific osimage tag.
        """
        get_list = Rest().get_data("osimagetag", self.args['name'])
        if get_list.status_code == 200:
            get_list = get_list.content
        else:
            Message().error_exit(get_list.content, get_list.status_code)
        self.logger.debug(f'Get List Data from Helper => {get_list}')
        if get_list:
            data = get_list['config']["osimagetag"]
            if self.args['raw']:
                json_data = Helper().prepare_json(data)
                response = Presenter().show_json(json_data)
            else:
                data = Helper().prepare_json(data, True)
                # fields, rows  = Helper().filter_data("osimagetag", data)
                fields, osimage, rows  = Helper().filter_osimage_col("osimagetag", data)
                self.logger.debug(f'Fields => {fields}')
                self.logger.debug(f'Rows => {rows}')
                title = f' << OSImage Tags for {self.args["name"]} >>'
                # response = Presenter().show_table(title, fields, rows)
                # response = Presenter().show_table_col(title, fields, rows)
                response = Presenter().show_table_col_more_fields(title, fields, osimage, rows)
        else:
            response = Message().show_error(f'OSImage Tags is not found for {self.args["name"]}.')
        return response


    def change_tag(self):
        """
        This method update a osimage tag.
        """
        for remove in ['verbose', 'command', 'action', 'raw', 'tag_action']:
            self.args.pop(remove, None)
        request_data = {'config': {self.table: {self.args['name']: {'tag': self.args['tag']}}}}
        self.logger.debug(f'Payload => {request_data}')
        response = Rest().post_data(self.table, f"{self.args['name']}/tag", request_data)
        if response.status_code == 204:
            Message().show_success(f'OSImage {self.args["name"]} Tag {self.args["tag"]} is Updated.')
        else:
            Message().error_exit(response.content, response.status_code)
        return True


    def remove_tag(self):
        """
        This method remove a osimage tag.
        """
        route = f'/config/{self.table}/{self.args["name"]}/osimagetag/{self.args["tag"]}/_delete'
        response = Rest().get_raw(route)
        self.logger.debug(f'Response => {response}')
        if response.status_code == 204:
            Message().show_success(f'OSImage {self.args["name"]} Tag {self.args["tag"]} is removed.')
        else:
            if response.content:
                message = response.json()
                Message().error_exit(message["message"], response.status_code)
            else:
                Message().error_exit(
                    f'Tag {self.args["tag"]} could not be removed from {self.args["name"]}.',
                    response.status_code
                )
        return True
