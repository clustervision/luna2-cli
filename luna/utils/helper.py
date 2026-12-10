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
Helper Class for the CLI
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
from time import time, sleep
import base64
import binascii
import subprocess
import re
from random import randint
from os import getpid
from multiprocessing import Process
from copy import deepcopy
from textwrap import dedent
from argparse import RawDescriptionHelpFormatter
import urllib3
import hostlist
from termcolor import colored
from nested_lookup import nested_lookup, nested_update, nested_delete, nested_alter
from luna.utils.rest import Rest
from luna.utils.log import Log
from luna.utils.presenter import Presenter
from luna.utils.display import Display
from luna.utils.constant import (EDITOR_KEYS, BOOL_KEYS, ASCII_ONLY_KEYS,
    filter_columns, filter_nested, sortby, divider, spacer, overrides, parser_doc)
from luna.utils.disklayout import canonicalize as disklayout_canonicalize, to_yaml as disklayout_to_yaml
from luna.utils.mounts import canonicalize as mounts_canonicalize, to_yaml as mounts_to_yaml
from luna.utils.yamldoc import DocumentError
from luna.utils.message import Message


class Helper():
    """
    All kind of helper methods.
    """

    def __init__(self):
        """
        Constructor - As of now, nothing have to initialize.
        """
        self.logger = Log.get_logger()
        # editor files of a change in progress, by key; None when edits are not kept
        self.kept_edits = None


    def get_help_message(self, subparsers, table):
        """
        This method will prepare subparser with description.
        """
        menu = subparsers.add_parser(
            table,
            formatter_class = RawDescriptionHelpFormatter,
            help = parser_doc(table).help,
            description = dedent(parser_doc(table).description)
        )
        return menu


    @staticmethod
    def get_all_names(table):
        """
        Return a sorted list of all names for the given table (e.g. 'node', 'osimage', 'network').
        """
        try:
            get_list = Rest().get_data(table)
            if get_list.status_code == 200:
                content = get_list.content
                if content and "config" in content and table in content["config"]:
                    return sorted(content["config"][table].keys())
        except Exception:
            pass
        return []


    def name_completer(self, kind):
        """
        This method returns a completer function for the given kind of resource.
        """
        def completer(prefix, parsed_args, **kwargs):
            """
            Completer function that returns a list of names starting with the given prefix.
            """
            self.logger.info(f"prefix: {type(prefix)} {prefix}")
            return [n for n in self.get_all_names(kind) if n.startswith(prefix)]
        return completer


    def value_completer(self, values):
        """
        This method returns a completer offering a fixed list of values.

        It suggests without restricting, which is the point: argparse choices would
        also validate, and a Redfish role must not be validated against a list of
        ours. A vendor may define roles with any privilege set it likes, so an
        unrecognised name is unknown rather than wrong - the daemon treats it that
        way, and the command line has to agree or an operator cannot type the name
        their board actually uses.
        """
        def completer(prefix, parsed_args, **kwargs):
            return [value for value in values if value.startswith(prefix)]
        return completer


    def secret_name_completer(self, kind, entity=None):
        """
        This method returns a completer function for the given kind of resource.
        """
        def completer(prefix, parsed_args, **kwargs):
            """
            Completer function that returns a list of names starting with the given prefix.
            """
            self.logger.info(f"prefix: {type(prefix)} {prefix}")
            self.logger.info(f"parsed_args: {type(parsed_args)} {parsed_args}")
            self.logger.info(f"kind: {type(kind)} {kind}")
            self.logger.info(f"entity: {type(entity)} {entity}")
            entity_name = parsed_args.name
            uri = f'{kind}/{entity}/{entity_name}'
            self.logger.info(uri)
            get_list = Rest().get_data(uri)
            if get_list.status_code == 200:
                self.logger.info(get_list)
                get_list = get_list.content
                self.logger.info(get_list)
                node_secrets = get_list['config']['secrets'][entity][entity_name]
                return [item['name'] for item in node_secrets]
            else:
                self.logger.error(f"Failed to fetch secrets for {entity_name}: {get_list.content}")
                return []
        return completer


    def interface_name_completer(self, kind):
        """
        This method returns a completer function for the given kind of resource.
        """
        def completer(prefix, parsed_args, **kwargs):
            """
            Completer function that returns a list of names starting with the given prefix.
            """
            self.logger.info(f"prefix: {type(prefix)} {prefix}")
            self.logger.info(f"parsed_args: {type(parsed_args)} {parsed_args}")
            self.logger.info(f"kind: {type(kind)} {kind}")
            entity_name = parsed_args.name
            get_list = Rest().get_data(kind, entity_name+'/interfaces')
            self.logger.info(f"entity_name: {type(entity_name)} {entity_name}")
            self.logger.info(f"get_list.status_code: {type(get_list.status_code)} {get_list.status_code}")
            if get_list.status_code == 200:
                get_list = get_list.content
                node_interfaces = get_list['config'][kind][entity_name]['interfaces']
                self.logger.info(node_interfaces)
                return [item['interface'] for item in node_interfaces]
            else:
                self.logger.error(f"Failed to fetch secrets for {entity_name}: {get_list.content}")
                return []
        return completer


    def choice_to_bool(self, raw_data=None):
        """
        This method will convert string choices to
        boolean
        """
        for key in BOOL_KEYS:
            content = nested_lookup(key, raw_data)
            if content:
                if content[0] is not None:
                    if content[0] == '':
                        raw_data = nested_update(raw_data, key=key, value='')
                    elif content[0].lower() in ['y', 'yes', 'true']:
                        raw_data = nested_update(raw_data, key=key, value=True)
                    else:
                        raw_data = nested_update(raw_data, key=key, value=False)
        return raw_data


    def get_correct_option(self, table=None, name=None, interface=None):
        """
        This method will get the correct option value for the interface.
        """
        value = ''
        uri = name+'/interfaces/'+interface
        get_data = Rest().get_data(table, uri)
        if get_data.status_code == 200:
            value = nested_lookup('options', get_data.content)
            value = value[0] if value else ''
        return value


    def prepare_payload(self, table=None, raw_data=None, local=False):
        """
        This method will prepare the payload.
        if local is true, it allows to edit local, now inherited data
        """
        raw_data = self.choice_to_bool(raw_data)
        payload = {k: v for k, v in raw_data.items() if v is not None}
        for key in EDITOR_KEYS:
            content = nested_lookup(key, payload)
            if content:
                if content[0] is True:
                    if table:
                        get_list = Rest().get_data(table, payload['name'])
                        if get_list.status_code == 200:
                            get_list = get_list.content
                        else:
                            Message().error_exit(get_list.content, get_list.status_code)
                        if get_list:
                            _source = nested_lookup('_'+key+'_source', get_list)
                            if _source:
                                if 'default' in _source:
                                    Message().show_warning(f"WARNING :: {key} contents are 'default'. changes will be set locally")
                                elif table not in _source and not local:
                                    Message().error_exit(f'WARNING :: {key} is currently inherited from parent. use --local to override')
                            if key == 'options':
                                interface = nested_lookup('interface', raw_data)
                                value = self.get_correct_option(table, raw_data['name'], interface[0])
                            else:
                                value = nested_lookup(key, get_list)
                                value = value[0]
                            if isinstance(value, (str, type(None))):
                                content = self.open_editor(key, value, payload)
                                payload = nested_update(payload, key=key, value=content)
                    else:
                        content = self.open_editor(key, None, payload)
                        payload = nested_update(payload, key=key, value=content)
                elif content[0] is False:
                    payload = nested_delete(payload, key)
                elif content[0]:
                    if os.path.exists(content[0]):
                        if os.path.isfile(content[0]):
                            with open(content[0], 'rb') as file_data:
                                raw = file_data.read()
                            if key in self.DOCUMENT_KEYS:
                                content = self.document_b64(key, raw)
                            else:
                                if key in ASCII_ONLY_KEYS:
                                    self.check_ascii_only(key, raw)
                                content = self.base64_encode(raw)
                            payload = nested_update(payload, key=key, value=content)
                        else:
                            Message().error_exit(f'ERROR :: {content[0]} is a Invalid filepath.')
                    else:
                        if self.looks_like_missing_file(key, content[0]):
                            Message().error_exit(f'ERROR :: {key} :: file {content[0]} does not exist. '
                                                 f'Give an existing file, or the {key} itself in-line')
                        if key in self.DOCUMENT_KEYS:
                            content = self.document_b64(key, content[0])
                        else:
                            if key in ASCII_ONLY_KEYS:
                                self.check_ascii_only(key, content[0])
                            content = self.base64_encode(content[0].encode('utf-8', 'surrogateescape'))
                        payload = nested_update(payload, key=key, value=content)
        return payload


    def open_editor(self, key=None, value=None, payload=None):
        """
        This Method will open a default text editor to write the multiline text for keys such as
        comment, prescript, postscript, partscript, content etc. but not limited to them only.
        """
        random_path = str(time())+str(randint(1001,9999))+str(getpid())
        tmp_folder = f'/tmp/lunatmp-{random_path}'
        os.mkdir(tmp_folder)
        if key == 'content':
            filename = f'/tmp/lunatmp-{random_path}/{payload["name"]}{key}'
        else:
            filename = f'/tmp/lunatmp-{random_path}/{key}'
        with open(filename, "x", encoding='utf-8') as temp_file:
            if value:
                value = self.base64_decode(value)
                if key in self.DOCUMENT_KEYS:
                    try:
                        value = self.DOCUMENT_KEYS[key][1](value)
                    except DocumentError as error:
                        Message().error_exit(f'ERROR :: stored {key} is invalid :: {error}')
                temp_file.write(value)
        response = self.edit_file(key, filename)
        if self.kept_edits is None:
            os.remove(filename)
            os.rmdir(tmp_folder)
        else:
            self.kept_edits[key] = filename
        return response


    # Marks the reason a refused edit came back; these lines never reach the daemon.
    REFUSAL_MARK = '# luna: refused: '

    def edit_file(self, key=None, filename=None, reason=None):
        """
        Run the editor on a field's file and return the value to send. A document that
        does not parse goes back to the editor with the reason on top.
        """
        editor = str(os.path.abspath(__file__)).replace('helper.py', 'editor.sh')
        os.chmod(editor, 0o0755)
        while True:
            self.mark_refusal(filename, reason)
            subprocess.check_output(f"sed -i 's/\r$//' {editor}", shell=True)
            subprocess.call([editor, filename])
            subprocess.check_output(f"sed -i 's/\r$//' {filename}", shell=True)
            with open(filename, 'rb') as file_data:
                edited = self.strip_refusal(file_data.read())
            if key not in self.DOCUMENT_KEYS:
                if key in ASCII_ONLY_KEYS:
                    self.check_ascii_only(key, edited)
                return self.base64_encode(edited)
            try:
                return self.base64_encode(self.DOCUMENT_KEYS[key][0](edited))
            except DocumentError as error:
                reason = f'invalid {key} :: {error}'
                self.edit_again(reason, [filename])


    def mark_refusal(self, filename=None, reason=None):
        """
        Put the reason an edit was refused on top of its file, replacing an earlier one.
        """
        if not reason:
            return
        with open(filename, 'rb') as file_data:
            text = self.strip_refusal(file_data.read())
        mark = ''.join(f'{self.REFUSAL_MARK}{line}\n' for line in str(reason).splitlines())
        with open(filename, 'wb') as file_data:
            file_data.write(mark.encode('utf-8') + text)


    def strip_refusal(self, data=None):
        """
        The edited bytes without the refusal lines mark_refusal put on top.
        """
        mark = self.REFUSAL_MARK.encode('utf-8')
        if mark not in data:
            return data
        return b''.join(line for line in data.splitlines(keepends=True) if not line.startswith(mark))


    def edit_again(self, reason=None, files=None):
        """
        Offer a refused edit back to the editor. Returns when the operator wants that;
        otherwise exits non-zero with the edit kept, so nothing typed is lost.
        """
        sys.stderr.write(f'ERROR :: {reason}\n')
        if sys.stdin.isatty():
            if input('Edit again? [Y/n] ').strip().lower() in ('', 'y', 'yes'):
                return
        Message().error_exit(f'Your edit is kept in {", ".join(files)}')


    def forget_edits(self):
        """
        Remove the editor files kept for a change once it is stored.
        """
        for filename in (self.kept_edits or {}).values():
            os.remove(filename)
            os.rmdir(os.path.dirname(filename))
        self.kept_edits = None


    # The fields authored as a YAML/JSON document: (canonicalize, to_yaml) per key.
    # Both travel base64 like every other editor field; the difference is the
    # canonical pass on the way in and the YAML echo on the way into the editor.
    DOCUMENT_KEYS = {
        'disklayout': (disklayout_canonicalize, disklayout_to_yaml),
        'mounts': (mounts_canonicalize, mounts_to_yaml),
    }

    # Quick options whose legitimate value can never look like a path: a document
    # (disklayout, mounts, osimage_filter, mount) or NetworkManager ini (options).
    # For these a path-like value that does not exist is a typo, not content. Every
    # other editor key legitimately holds path-like text -- grab_filesystems is
    # '/ /boot' -- and is taken in-line; the classification of all of them is pinned
    # in tests/test_quick_option_missing_file.py.
    PATH_OR_INLINE_KEYS = ('disklayout', 'mounts', 'osimage_filter', 'options', 'mount')

    def looks_like_missing_file(self, key=None, value=None):
        """
        True when value for a document key is clearly meant as a file path
        (no newline, not starting with '{' or '[', no '=' in it, and starting with
        '/', './', '../' or '~', or ending in .json/.yaml/.yml) but no such file
        exists. A value carrying '=' is an assignment, not a path: an interface
        option naming a certificate the node will have is content, not a typo.
        """
        if key not in self.PATH_OR_INLINE_KEYS or not isinstance(value, str):
            return False
        text = value.strip()
        if not text or '\n' in text or text[0] in '{[' or '=' in text:
            return False
        pathlike = text.startswith(('/', './', '../', '~')) or text.lower().endswith(('.json', '.yaml', '.yml'))
        return pathlike and not os.path.exists(os.path.expanduser(text))

    def document_b64(self, key=None, raw=None):
        """
        Canonicalize a YAML/JSON document (disklayout, mounts) to JSON and base64-encode
        it. A malformed document aborts the command (nothing is stored) with a clear
        error, the visudo discipline: reject the edit, keep the stored config untouched.
        """
        try:
            canonical = self.DOCUMENT_KEYS[key][0](raw)
        except DocumentError as error:
            Message().error_exit(f'ERROR :: invalid {key} :: {error}')
        return self.base64_encode(canonical)


    def get_list(self, table=None, args=None):
        """
        Method to list all switches from Luna Configuration.
        """
        response = False
        fields, rows = [], []
        get_list = Rest().get_data(table)
        if get_list.status_code == 200:
            get_list = get_list.content
        else:
            Message().error_exit(get_list.content, get_list.status_code)
        self.logger.debug(f'Get List Data from Helper => {get_list}')
        if get_list:
            data = get_list['config'][table]
            if args['raw']:
                json_data = Helper().prepare_json(data)
                response = Presenter().show_json(json_data)
            elif args.get('csv'):
                response = self.column_csv(table, data, args['csv'])
            else:
                data = Helper().prepare_json(data, True)
                fields, rows  = self.filter_data(table, data)
                # fields = list(map(lambda x: x.replace('tpm_uuid', 'tpm_present'), fields))
                # fields = list(map(lambda x: x.replace('ns_ip', 'nameserver'), fields))
                self.logger.debug(f'Fields => {fields}')
                self.logger.debug(f'Rows => {rows}')
                title = f' << {table.capitalize()} >>'
                response = Presenter().show_table(title, fields, rows)
        else:
            response = Message().show_error(f'{table} is not found.')
        return response


    def column_csv(self, table=None, data=None, column=None):
        """
        Output a single column across all records as a comma-separated line.
        Only meant for the list context; empty values are skipped.
        """
        def collect(value, into):
            """
            Append scalar value(s) to `into`, skipping composite (dict) values.
            """
            if isinstance(value, list):
                for element in value:
                    if not isinstance(element, dict):
                        into.append(element)
            elif not isinstance(value, dict):
                into.append(value)

        values, matched = [], False
        for record in data.values():
            if column in record:
                matched = True
                collect(record[column], values)
            else:
                for field_value in record.values():
                    if isinstance(field_value, list):
                        for item in field_value:
                            if isinstance(item, dict) and column in item:
                                matched = True
                                collect(item[column], values)
        if not matched:
            available = sorted({key for record in data.values()
                                for key in record if not key.startswith('_')})
            Message().error_exit(f"Column '{column}' is not available for {table}. "
                                 f"Choose one of: {', '.join(available)}")
        values = [str(value) for value in values if value not in [None, '']]
        return Presenter().show_csv(values)


    def get_controllers(self, detail=None):
        """
        Method to show a switch in Luna Configuration. Detail True will return the full details.
        """
        response = {'controllers': []} if detail is True else []
        ini_file, _ = Rest.credential_files()
        if not (os.path.isfile(ini_file) and os.access(ini_file, os.R_OK)):
            # the parser is being built for someone who has not logged in yet: no daemon
            # to ask, and the only verb they can run is the login that creates the file
            return response
        if sys.argv[1:3] in (['access', 'login'], ['access', 'logout']):
            # these two replace or remove the credentials, which may be the ones the daemon refuses
            return response
        urllib3.disable_warnings()
        check = Rest().daemon_validation(parser=True)
        if check is not True:
            get_list = Rest().get_data('cluster')
            if get_list.status_code == 200:
                get_list = get_list.content
            else:
                Message().error_exit(get_list.content, get_list.status_code)
            self.logger.debug(f'Get List Data from Helper => {get_list}')
            if get_list:
                data = get_list['config']['cluster']
                json_data = Helper().prepare_json(data)
                for key, value in json_data.items():
                    if isinstance(value, dict):
                        response['controllers'].append(json_data[key]) if detail is True else response.append(key) # pylint: disable=W0106
            else:
                Message().show_error('Cluster is unavailable at this moment.')
        return response


    def show_disklayout(self, table=None, args=None):
        """
        Method to render the v2 disklayout of a node or group as tables.

        Reads the dedicated /config/<table>/<name>/disklayout route, which returns
        just the layout and its _disklayout_source rather than the whole record -
        the source says whether the node holds its own layout or inherits the
        group's, which is the first thing anyone reading a layout wants to know.
        """
        row_name = args['name']
        get_list = Rest().get_data(table, row_name + '/disklayout')
        if get_list.status_code == 200:
            get_list = get_list.content
        else:
            Message().error_exit(get_list.content, get_list.status_code)
        record = (get_list or {}).get('config', {}).get(table, {}).get(row_name, {})
        # The API carries editor-style fields base64-encoded (the same convention
        # prescript/partscript/postscript use), so decode before parsing. Reading
        # the record straight from Rest() skips prepare_json, which is where the
        # show path would have done this for us.
        raw = self.base64_decode(record.get('disklayout') or '') or ''
        source = record.get('_disklayout_source') or 'node'
        if not raw.strip():
            # No layout declared is a legal state, not an error: install_mode=auto
            # then falls back to a RAM root.
            Message().show_warning(f'No disklayout is configured for {table} {row_name}.')
            return True
        try:
            layout = json.loads(raw)
        except ValueError as exp:
            # Stored but unreadable. Say so and hand over what is there rather
            # than rendering an empty table that looks like "no layout".
            Message().show_error(f'The stored disklayout is not valid JSON: {exp}')
            Presenter().show_json(raw)
            return True
        if args['raw']:
            Presenter().show_json(Helper().prepare_json(layout))
            return True

        title = f'{table.capitalize()} {row_name} Disk Layout [from {source}]'
        sets = layout.get('sets') or []
        set_rows = []
        for a_set in sets:
            set_rows.append([
                a_set.get('name'), a_set.get('role'), a_set.get('selection'),
                a_set.get('raid'),
                ', '.join(a_set.get('devices') or []) or 'discovered',
                len(a_set.get('volumes') or []),
            ])
        Presenter().show_table(
            title,
            ['Set', 'Role', 'Selection', 'RAID', 'Devices', 'Volumes'],
            set_rows)

        vol_rows = []
        for a_set in sets:
            for vol in a_set.get('volumes') or []:
                vol_rows.append([
                    a_set.get('name'), vol.get('name'), vol.get('mountpoint'),
                    vol.get('fs'), vol.get('provider'), vol.get('size') or '-',
                ])
        if vol_rows:
            Presenter().show_table(
                f'{title} :: Volumes',
                ['Set', 'Volume', 'Mountpoint', 'Filesystem', 'Provider', 'Size'],
                vol_rows)
        return True


    def show_mounts(self, table=None, args=None):
        """
        Method to render the network mounts document of the cluster, a group or a
        node as a table, the twin of show_disklayout.

        Reads the dedicated /config/<table>[/<name>]/mounts route, which returns
        just the document and its _mounts_source: the source says which level
        (cluster, group, node) the document resolved from, which is the first
        thing anyone reading it wants to know.
        """
        row_name = args.get('name')
        uri = row_name + '/mounts' if row_name else 'mounts'
        get_list = Rest().get_data(table, uri)
        if get_list.status_code == 200:
            get_list = get_list.content
        else:
            Message().error_exit(get_list.content, get_list.status_code)
        record = (get_list or {}).get('config', {}).get(table, {})
        if row_name:
            record = record.get(row_name, {})
        raw = self.base64_decode(record.get('mounts') or '') or ''
        source = record.get('_mounts_source') or table
        who = f'{table} {row_name}' if row_name else table
        if not raw.strip():
            Message().show_warning(f'No mounts are configured for {who}.')
            return True
        try:
            document = json.loads(raw)
        except ValueError as exp:
            Message().show_error(f'The stored mounts document is not valid JSON: {exp}')
            Presenter().show_json(raw)
            return True
        if args['raw']:
            Presenter().show_json(Helper().prepare_json(document))
            return True

        title = f'{who.capitalize()} Mounts [from {source}]'
        rows = []
        for mount in document.get('mounts') or []:
            export = mount.get('export') or {}
            clients = ', '.join(
                f"{client.get('to')}({client.get('options')})" if client.get('options') else str(client.get('to'))
                for client in export.get('clients') or [])
            rows.append([
                mount.get('path'), mount.get('type') or 'nfs', mount.get('server') or '-',
                mount.get('source') or '-', mount.get('options') or '-',
                mount.get('state') or '-',
                clients if export else '-',
            ])
        Presenter().show_table(
            title,
            ['Path', 'Type', 'Server', 'Source', 'Options', 'State', 'Exported to'],
            rows)
        return True


    def _envelope(self, table=None, name=None, inner=None):
        """
        The config envelope every POST carries: config.<table>.<name> or, for the
        cluster, config.cluster.
        """
        return {'config': {table: {name: inner} if name else inner}}

    def _post_and_tell(self, table=None, uri=None, payload=None, name=None):
        """
        Post one change to a sub-route of a record and show the daemon's answer.
        """
        response = Rest().post_data(table, uri, payload)
        if response and response.status_code in [200, 201, 204]:
            # a creation answers 201 with its message, an update or removal 204 with none
            content = response.content if response.status_code != 204 else None
            message = content.get('message') if isinstance(content, dict) else content
            Message().show_success(message or (f'{table.capitalize()} {name} is updated.' if name else f'{table.capitalize()} is updated.'))
            return True
        Message().error_exit(response.content if response else 'no answer from the daemon',
                             response.status_code if response else 500)
        return False

    def add_mount(self, table=None, args=None):
        """
        Add one entry to the mounts document of the cluster, a group or a node, or
        replace the one at its path. The entry comes as a file or in-line, YAML or JSON.
        """
        from luna.utils.mounts import entry as mounts_entry, MountsError
        raw = args.get('mount') or ''
        if raw and os.path.isfile(raw):
            with open(raw, 'rb') as handle:
                raw = handle.read()
        elif self.looks_like_missing_file('mount', raw):
            Message().error_exit(f'ERROR :: mount :: file {raw} does not exist. '
                                 f'Give an existing file, or the mount entry itself in-line')
        try:
            entry = mounts_entry(raw)
        except MountsError as exp:
            Message().error_exit(str(exp))
        # the entry travels base64 inside the config envelope, as the whole document does
        encoded = self.base64_encode(json.dumps(entry).encode())
        name = args.get('name')
        return self._post_and_tell(table, f'{name}/mounts' if name else 'mounts',
                                   self._envelope(table, name, {'mount': encoded}), name)

    def remove_mount(self, table=None, args=None):
        """
        Remove the entry at a path from the mounts document of the cluster, a group or a node.
        """
        name = args.get('name')
        return self._post_and_tell(table, f'{name}/mounts/_remove' if name else 'mounts/_remove',
                                   self._envelope(table, name, {'path': args.get('path')}), name)

    def change_profile(self, table=None, args=None, assign=True):
        """
        Assign one profile to a group or node beside the ones it has, or take one away.
        """
        name = args.get('name')
        uri = f'{name}/profiles' if assign else f'{name}/profiles/_unassign'
        return self._post_and_tell(table, uri, self._envelope(table, name, {'profile': args.get('profile')}), name)

    def show_data(self, table=None, args=None):
        """
        Method to show a switch in Luna Configuration.
        """
        row_name = None
        if 'name' in args:
            row_name = args['name']
        get_list = Rest().get_data(table, row_name)
        if get_list.status_code == 200:
            get_list = get_list.content
        else:
            Message().error_exit(get_list.content, get_list.status_code)
        self.logger.debug(f'Get List Data from Helper => {get_list}')
        if get_list:
            if row_name:
                data = get_list['config'][table][row_name]
            else:
                data = get_list['config'][table]
            json_data = Helper().prepare_json(data)
            if args['raw']:
                response = Presenter().show_json(json_data)
            else:
                div = divider(table)
                limit = True
                if "full_scripts" in args:
                    limit = False if args["full_scripts"] == True else True
                if isinstance(json_data, dict) and json_data.get('disklayout'):
                    # Summarise BEFORE the length limit runs: disklayout is an
                    # EDITOR_KEY, so less_content would otherwise cut the JSON
                    # mid-document and leave an unparseable fragment on screen.
                    json_data['disklayout'] = self.brief_disklayout(json_data['disklayout'])
                if isinstance(json_data, dict) and json_data.get('mounts'):
                    json_data['mounts'] = self.brief_mounts(json_data['mounts'])
                # json_data is already decoded above; limit_content() avoids decoding it again.
                data = self.limit_content(json_data, limit)
                fields, rows  = self.filter_data_col(table, data)
                self.logger.debug(f'Fields => {fields}')
                self.logger.debug(f'Rows => {rows}')
                title = f'{table.capitalize()} => {data["name"]}'
                response = Presenter().show_table_col(title, fields, rows, div)
        else:
            response = Message().show_error(f'{args["name"]} is not found in {table}.')
        return response


    def show_switch_nodes(self, switch_name=None, raw=None):
        """
        Show the nodes attached to a switch, matched by their switch and
        switchport fields. The daemon has no reverse-lookup endpoint for
        this, so the full node list is fetched and filtered client-side.
        """
        response = Rest().get_data('node')
        if response.status_code != 200:
            return False
        data = response.content.get('config', {}).get('node', {})
        matches = []
        for name in sorted(data.keys()):
            node = data[name]
            if node.get('switch') == switch_name:
                matches.append({'name': name, 'switchport': node.get('switchport'), 'group': node.get('group')})
        if raw:
            Presenter().show_json(matches)
            return True
        if not matches:
            return True
        fields = ['#', 'Node', 'Switchport', 'Group']
        rows = [[i + 1, m['name'], m['switchport'], m['group']] for i, m in enumerate(matches)]
        title = f' << Switch {switch_name} Attached Nodes >>'
        Presenter().show_table(title, fields, rows)
        return True


    def member_record(self, table=None, args=None):
        """
        This method fetch the nodes to the provided entity.
        """
        response = False
        get_list = Rest().get_data(table, args['name']+'/_member')
        if get_list.status_code == 200:
            get_list = get_list.content
        else:
            Message().error_exit(get_list.content, get_list.status_code)
        self.logger.debug(f'Get List Data from Helper => {get_list}')
        if get_list:
            data = get_list['config'][table][args["name"]]['members']
            data = Helper().prepare_json(data)
            if args['raw']:
                response = Presenter().show_json(data)
            else:
                num = 1
                fields = ['#', 'Nodes']
                rows = []
                for member in data:
                    new_row = [num, member]
                    rows.append(new_row)
                    num = num + 1
                title = f'<< {table.capitalize()} {args["name"]} Member Nodes >>'
                response = Presenter().show_table(title, fields, rows)
        else:
            response = Message().show_error(f'{table} {args["name"]} not have any node.')
        return response


    def reserved_ip(self, args=None):
        """
        This method will fetch all the reserved IP Address for a network.
        """
        response = False
        get_list = Rest().get_data('network', args['name']+'/_member')
        if get_list.status_code == 200:
            get_list = get_list.content
        else:
            Message().error_exit(get_list.content, get_list.status_code)
        self.logger.debug(f'Get List Data from Helper => {get_list}')
        if get_list:
            data = get_list['config']['network'][args["name"]]['taken']
            data = Helper().prepare_json(data)
            if args['raw']:
                response = Presenter().show_json(data)
            else:
                num = 1
                fields = ['#', 'IP Address', 'Device Name']
                rows = []
                for each in data:
                    new_row = [num, each['ipaddress'], each['device']]
                    rows.append(new_row)
                    num = num + 1
                title = f'<< Reserved IP Addresses for Network {args["name"]} >>'
                response = Presenter().show_table(title, fields, rows)
        else:
            response = Message().show_error(f'Network {args["name"]} not have any IP reserved.')
        return response


    def add_record(self, table=None, data=None):
        """
        This method will add a new record.
        """
        for remove in ['verbose', 'command', 'action']:
            data.pop(remove, None)
        payload = self.prepare_payload(None, data)
        request_data = {'config':{table:{payload['name']: payload}}}
        self.logger.debug(f'Payload => {request_data}')
        record = Rest().get_data(table, payload['name'])
        if record.status_code == 200:
            message = f'{payload["name"]} already present in {table.capitalize()}'
            Message().error_exit(message, record.status_code)
        else:
            response = Rest().post_data(table, payload['name'], request_data)
            self.logger.debug(f'Response => {response}')
            if response.status_code == 201:
                Message().show_success(response.content)
            else:
                Message().error_exit(response.content, response.status_code)
        return True


    def update_record(self, table=None, data=None, local=False):
        """
        This method will update a record.
        """
        response = None
        for remove in ['verbose', 'command', 'action']:
            data.pop(remove, None)
        if 'raw' in data:
            data.pop('raw', None)
        self.kept_edits = {}
        payload = self.prepare_payload(table, data, local)
        name = payload.get('name')
        response = self.post_record(table, payload)
        # a refused change goes back to the editor with the daemon's reason, for every
        # field that was edited in it, until it is stored or the operator stops
        while response and response.status_code not in [201, 204] and self.kept_edits:
            reason = Message().answer_message(response.content, response.status_code)
            self.edit_again(reason, list(self.kept_edits.values()))
            for key, filename in self.kept_edits.items():
                payload = nested_update(payload, key=key, value=self.edit_file(key, filename, reason))
            response = self.post_record(table, payload)
        self.forget_edits()
        self.logger.debug(f'Response => {response}')
        if response:
            if response.status_code in [201, 204]:
                additional_message = ''
                if len(response.content) > 0:
                    additional_message = response.content
                if name:
                    Message().show_success(f'{table.capitalize()} {name} is updated. {additional_message}')
                else:
                    Message().show_success(f'{table.capitalize()} is updated. {additional_message}')
            else:
                Message().error_exit(response.content, response.status_code)
        return True


    def post_record(self, table=None, payload=None):
        """
        Send an update_record payload; the daemon's response, or None for nothing sent.
        """
        response = None
        name = payload.get('name')
        if 'name' in payload and 'cluster' not in table:
            request_data = {'config':{table:{name: payload}}}
        else:
            request_data = {'config':{table: payload}}
        self.logger.debug(f'Payload => {request_data}')
        if 'cluster' in table:
            response = Rest().post_data(table, None, request_data)
        else:
            record = Rest().get_data(table, payload['name'])
            if record.status_code == 200:
                if len(payload) == 1:
                    Message().error_exit('Kindly choose something to update.')
                else:
                    response = Rest().post_data(table, name, request_data)
            else:
                Message().error_exit(f'Kindly add the {payload["name"]} first', record.status_code)
        return response


    def compare_data(self, table=None, data=None):
        """
        This method will compare the payload data with the original data.
        """
        check = False
        db_data = Rest().get_data(table, data['name'])
        if db_data.status_code == 200:
            db_data = db_data.content
        else:
            Message().error_exit(db_data.content, db_data.status_code)
        self.logger.debug(f'Get List Data from Helper => {db_data}')
        db_data = db_data['config'][table][data['name']]
        db_data = Helper().prepare_json(db_data)
        for remove in ['verbose', 'command', 'action']:
            data.pop(remove, None)
        data = {k: v for k, v in data.items() if v is not None}
        for key, value in data.items():
            if key in EDITOR_KEYS:
                if value is False:
                    data = nested_delete(data, key)
        final_data = deepcopy(data)
        for key, value in data.items():
            if key in db_data:
                if db_data[key] != value:
                    self.logger.debug(f"key   {key} value   {db_data[key]} value   {value}")
                    check = True
                del final_data[key]
            else:
                check = True

        if 'interface' in final_data:
            uri = data['name']+'/interfaces/'+final_data['interface']
            interface_data = Rest().get_data(table, uri)
            if interface_data.status_code == 200:
                interface_data = interface_data.content
                if isinstance(interface_data, str):
                    check = True
                else:
                    interface_data = interface_data['config'][table][data["name"]]['interfaces'][0]
                    interface_data = Helper().prepare_json(interface_data)
                    interface_data = self.remove_none(interface_data)
                    for key, value in final_data.items():
                        if key not in interface_data:
                            check = True
                            self.logger.debug(f"-----------------------different~~~~~   {key}")
                        else:
                            if value != interface_data[key]:
                                check = True
                                self.logger.debug(f"-----------------------different   {key}")
            else:
                check = True
        return check


    def remove_none(self, data=None):
        """
        This method will remove the None values recursively from the object.
        """
        if isinstance(data, (list, tuple, set)):
            return type(data)(self.remove_none(x) for x in data if x is not None)
        elif isinstance(data, dict):
            return type(data)((self.remove_none(k), self.remove_none(v))
            for k, v in data.items() if k is not None and v is not None)
        else:
            return data


    def delete_record(self, table=None, data=None):
        """
        This method will delete a record.
        """
        for remove in ['verbose', 'command', 'action']:
            data.pop(remove, None)
        self.logger.debug(f'Payload => {data}')
        response = Rest().get_delete(table, data['name'])
        self.logger.debug(f'Response => {response}')
        if response.status_code == 204:
            Message().show_success(f'{table.capitalize()} {data["name"]} is removed.')
        else:
            Message().error_exit(response.content, response.status_code)
        return True


    def rename_record(self, table=None, data=None, newname=None):
        """
        This method will rename a record.
        """
        for remove in ['verbose', 'command', 'action']:
            data.pop(remove, None)
        request_data = {'config':{table:{data['name']: data}}}
        self.logger.debug(f'Payload => {request_data}')
        response = Rest().post_data(table, data['name'], request_data)
        self.logger.debug(f'Response => {response}')
        if response.status_code == 204:
            Message().show_success(f'{table.capitalize()} {data["name"]} is renamed to {newname}.')
        else:
            Message().error_exit(response.content, response.status_code)
        return True


    def clone_record(self, table=None, data=None):
        """
        This method will clone a record.
        """
        for remove in ['verbose', 'command', 'action']:
            data.pop(remove, None)
        payload = self.prepare_payload(table, data)
        request_data = {'config':{table:{payload['name']: payload}}}
        self.logger.debug(f'Payload => {request_data}')
        response = Rest().post_clone(table, payload['name'], request_data)
        self.logger.debug(f'Response => {response}')
        if response.status_code == 201:
            Message().show_success(response.content)
        else:
            Message().error_exit(response.content, response.status_code)
        return True


    def grab_osimage(self, table=None, data=None):
        """
        Method to grab an osimage for a node.
        """
        process1 = Process(target=Helper().loader, args=("OSImage Grabbing...",))
        response = False
        for remove in ['verbose', 'command', 'action']:
            data.pop(remove, None)
        uri = f'config/{table}/{data["name"]}/_osgrab'
        data = self.prepare_payload(table, data)
        request_data = {'config':{table:{data['name']: data}}}
        self.logger.debug(f'Payload => {data}')
        http_response = Rest().post_raw(uri, request_data)
        result = http_response
        if http_response.status_code == 200:
            process1.start()
            http_response = http_response.json()
            if 'request_id' in http_response.keys():
                uri = f'config/status/{http_response["request_id"]}'
                def dig_grabbing_status(uri):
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
                                if task_status != 200:
                                    Message().show_success(f'[ FAILED ] {msg}')
                                else:
                                    Message().show_success(f'[========] {msg}')
                    if task_status == 404: # even if the image or node is not found, we fail
                        return 500
                    elif task_status != 200:
                        return task_status
                    return result.status_code
            status = 200
            response = True
            try:
                while status != 404:
                    status = dig_grabbing_status(uri)
                    if status in [500, 501, 503]:
                        response = False
                    sleep(2)
            finally:
                process1.terminate()
        if response:
            Message().show_success(f'[========] OSImage Grabbed for node {data["name"]}.')
        else:
            Message().show_failed_exit(f'[ FAILED ] OSImage not grabbed for node {data["name"]}: {self.answer_message(result)}.')
        return True


    def push_osimage(self, table=None, data=None):
        """
        Method to push an osimage for a node or a group.
        """
        process1 = Process(target=Helper().loader, args=("OSImage Pushing...",))
        response = False
        for remove in ['verbose', 'command', 'action']:
            data.pop(remove, None)
        uri = f'config/{table}/{data["name"]}/_ospush'
        data = self.prepare_payload(table, data)
        request_data = {'config':{table:{data['name']: data}}}
        self.logger.debug(f'Payload => {data}')
        http_response = Rest().post_raw(uri, request_data)
        result = http_response
        if http_response.status_code == 200:
            process1.start()
            http_response = http_response.json()
            if 'request_id' in http_response.keys():
                uri = f'config/status/{http_response["request_id"]}'
                def dig_push_status(uri):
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
                                if ':success' in msg:
                                    Message().show_success(f'[========] {msg}')
                                elif task_status != 200:
                                    Message().show_success(f'[ FAILED ] {msg}')
                                else:
                                    Message().show_success(f'[========] {msg}')
                    if task_status == 404: # even if the image, node or group is not found, we fail
                        return 500
                    elif task_status != 200:
                        return task_status
                    return result.status_code
            status = 200
            response = True
            try:
                while status != 404:
                    status = dig_push_status(uri)
                    if status in [500, 501, 503]:
                        response = False
                    sleep(2)
            finally:
                process1.terminate()
        if response:
            Message().show_success(f'[========] OSImage Pushed for {table} {data["name"]}.')
        else:
            Message().show_failed_exit(f'[ FAILED ] OSImage not pushed for {table} {data["name"]}: {self.answer_message(result)}.')
        return True


    def get_hostlist(self, raw_hosts=None):
        """
        This method will perform power option on node.
        """
        response = []
        self.logger.debug(f'Received hostlist: {raw_hosts}.')
        try:
            response = hostlist.expand_hostlist(raw_hosts)
            self.logger.debug(f'Expanded hostlist: {response}.')
        except hostlist.BadHostlist:
            self.logger.debug(f'Hostlist is incorrect: {raw_hosts}.')
        return response


    def luna_hostlist(self, raw_hosts=None):
        """
        This method will perform power option on node.
        """
        response = []
        for each in raw_hosts:
            if '..' in each:
                host_range = re.findall(r'\d+', each)
                if len(host_range) != 2:
                    Message().error_exit(f"Incorrect Hostlist: {each}")
                rectify = each.replace('..', '')
                for raw in host_range:
                    rectify = rectify.replace(raw, '')
                rectify = f'{rectify}[{host_range[0]}-{host_range[1]}]'
                rectify = self.get_hostlist(rectify)
                response = response + rectify
            else:
                response.append(each)
        return response


    def expand_switchports(self, names=None, switchport=None):
        """
        Expand a --switchport value against the node names being written.
        A bracket expression (e.g. swp[1-4]) must expand to exactly one
        port per node, matched by position; a plain value only applies
        when a single node is being written.
        """
        if switchport in (None, ''):
            return [switchport] * len(names)
        expanded = self.get_hostlist(switchport)
        if not expanded:
            Message().error_exit(f'Invalid --switchport expression: {switchport}')
        if len(expanded) != len(names):
            Message().error_exit(
                f'--switchport {switchport} expands to {len(expanded)} port(s), which does not '
                f'match the {len(names)} node(s) supplied. Kindly provide a matching range, '
                f'e.g. swp[1-{len(names)}].'
            )
        return expanded


    def check_switchport_conflicts(self, switch=None, assignments=None, existing_nodes=None):
        """
        Client-side guard: the daemon does not enforce switch+switchport
        uniqueness, so verify none of the assignments about to be written
        collide with each other or with another node already on the same
        switch. Best-effort only - a concurrent write, or anything that
        talks to the daemon API directly, can still race past this.
        """
        if not switch or not assignments:
            return
        existing_nodes = existing_nodes or {}
        seen = {}
        for name, port in assignments:
            if not port:
                continue
            for other_name, other_data in existing_nodes.items():
                if other_name == name:
                    continue
                if other_data.get('switch') == switch and other_data.get('switchport') == port:
                    Message().error_exit(
                        f'Switchport {port} on switch {switch} is already assigned to node {other_name}'
                    )
            if port in seen:
                Message().error_exit(
                    f'Switchport {port} on switch {switch} is assigned to more than one node in this '
                    f'command ({seen[port]}, {name}).'
                )
            seen[port] = name


    def common_list_args(self, parser=None, csv=False):
        """
        This method will provide the common list and show arguments..
        """
        parser.add_argument('-v', '--verbose', action='store_true', default=None, help='Verbose Mode')
        parser.add_argument('-R', '--raw', action='store_true', default=None, help='Raw JSON output')
        if csv:
            parser.add_argument('--csv', metavar='<column>', default=None,
                                help='Output a single column as comma-separated values')
        return parser


    def answer_message(self, answer=None):
        """
        The message in an answer of the daemon, for a command that reads the raw answer
        itself. A refusal carries its message in JSON; an answer that does not is shown
        as the text it is.
        """
        try:
            return answer.json()['message']
        except (ValueError, KeyError, TypeError, AttributeError):
            content = getattr(answer, 'content', answer)
            return content.decode(errors='replace') if isinstance(content, bytes) else content


    def require_rootus(self):
        """
        Stops unless the daemon takes the caller for the controller's own account,
        which is the only one the cluster and image transfers are meant for.
        """
        response = Rest().get_raw('whoami')
        if response.status_code != 200:
            Message().error_exit(response, response.status_code)
        if response.json().get('id') != 0:
            Message().error_exit('This command is for the controller account only. Kindly run it as root on '
                                 'the controller, and run luna access logout first when root has logged in '
                                 'as a person')


    def loader(self, message=None):
        """
        This method is a loader, will run while transactions happens.
        """
        animation = [
        f"[=       ] {message}",
        f"[===     ] {message}",
        f"[====    ] {message}",
        f"[=====   ] {message}",
        f"[======  ] {message}",
        f"[======= ] {message}",
        f"[========] {message}",
        f"[ =======] {message}",
        f"[  ======] {message}",
        f"[   =====] {message}",
        f"[    ====] {message}",
        f"[     ===] {message}",
        f"[      ==] {message}",
        f"[       =] {message}",
        f"[        ] {message}",
        f"[        ] {message}",        ]
        not_complete = True
        i = 0
        try:
            while not_complete:
                print(animation[i % len(animation)], end='\r')
                sleep(.1)
                i += 1
        except KeyboardInterrupt:
            return False
        return True


    def control_print(self, system=None, content=None, count=None):
        """
        This method will parse the data for Control API's.
        """
        result = {}
        possible_cases = ['ok', 'on', 'off']
        if 'failed' in content['control']:
            for key, value in content['control']['failed'].items():
                result[key] = value

        if system in content['control']:
            for case in possible_cases:
                if case in content['control'][system]:
                    for key, value in content['control'][system][case].items():
                        # redfish shows what it actually did (staged resource, task id) instead of a bare OK.
                        if system == 'redfish' and case == 'ok' and value:
                            result[key] = value
                        else:
                            result[key] = case.upper()
        result = dict(sorted(result.items()))

        header = "| #     |     Node Name      |       "
        header += "Status                                              |"
        hr_line = 'X--------------------------------------------'
        hr_line += '--------------------------------------------X'
        rows = []
        for key, value in result.items():
            rows.append([count, key, value])
            count = count + 1

        if rows:
            for row in rows:
                if row[0] == 1:
                    Message().show_success(hr_line)
                    Message().show_success(header)
                    Message().show_success(hr_line)
                row[0] = f'{row[0]}'.ljust(6)
                row[1] = f'{row[1]}'.ljust(19)
                row[2] = f'{row[2]}'.ljust(58)
                line = f'| {row[0]}| {row[1]}| {row[2]}|'
                Message().show_success(line)
        return count


    def dig_status(self, request_id=None, count=None, system=None, route='control'):
        """
        This method streams a request's status until the daemon says the stream
        ended, and returns whether everything it saw succeeded.

        One poller for both status channels, because there is one status table
        behind them and only the rendering differs. The control channel parses
        every message as node:command result:message and answers a structured
        per-node result; the generic one answers the lines as they were written.
        Work reporting free-text progress - a BIOS push, a stage at a time - has
        to read the generic one: a plain line makes the control endpoint fail
        rather than print it, and then nothing after it is shown either.

        Which channel is the caller's to say, since only the caller knows what
        its own work writes. Which renderer is not: the reply says which shape it
        is, so a caller cannot name a channel and get the wrong printer.

        A loop rather than the recursion this grew from: a BIOS push polls every
        two seconds across reboots, which is deep enough for that to matter.
        """
        count = count or 1
        outcome = True
        while True:
            sleep(2)
            status = Rest().get_raw(f'{route}/status/{request_id}')
            if status is False:
                # get_raw answers False on an SSL error without exiting. Tested
                # against the sentinel and not for truth: a Response is falsy for
                # any code outside 2xx, so 'not status' would swallow the 404 that
                # ends the stream and poll for ever
                continue
            if status.status_code == 404:
                hr_line = 'X--------------------------------------------'
                hr_line += '--------------------------------------------X'
                Message().show_success(hr_line)
                return outcome
            if status.status_code != 200:
                Message().show_error(f"Something Went Wrong {status.status_code}")
                return False
            content = status.json()
            if 'control' in content:
                count = Helper().control_print(system, content, count)
                continue
            # this batch's own status, not the running outcome: marking every
            # later line FAILED because an earlier one was is a lie about them
            failed = content.get('status') not in (200, None)
            outcome = outcome and not failed
            for line in [entry for entry in (content.get('message') or '').split(';;') if entry]:
                Message().show_success(f'[{"FAILED" if failed else "======"}] {line}')


    def filter_deviated(self, data=None):
        """
        Filter a group/node list dict down to the entries whose _override flag is set.
        """
        return {name: item for name, item in data.items() if item.get('_override')}


    def deviated_field_names(self, table=None, record=None):
        """
        Sorted field names set locally at this level, via merge_source()'s _..._source comparison.
        """
        _, resp_overrides = self.merge_source(table, record)
        return sorted(resp_overrides)


    def deviated_fields(self, table=None, record=None):
        """
        Comma-separated field names that deviate, for the list -d table view.
        """
        return ', '.join(self.deviated_field_names(table, record))


    def deviated_values(self, table=None, record=None):
        """
        Map each deviated field name to its value, for the list -d -R view.
        Decodes editor content and normalises stringified booleans/nulls.
        """
        values = {}
        for name in self.deviated_field_names(table, record):
            value = record.get(name)
            if name in EDITOR_KEYS:
                value = self.base64_decode(value)
            elif isinstance(value, str):
                lowered = value.lower()
                if lowered == 'true':
                    value = True
                elif lowered == 'false':
                    value = False
                elif lowered in ('none', 'null'):
                    value = None
            values[name] = value
        return values


    def show_deviated(self, table=None, data=None, args=None):
        """
        Render the deviate view: every entry that overrides its parent, and with
        which fields. Each is re-read individually for its per-entry *_source fields.
        """
        records = {}
        for name in data.keys():
            record = Rest().get_data(table, name)
            if record.status_code == 200:
                records[name] = record.content['config'][table][name]
            else:
                Message().error_exit(record.content, record.status_code)
        if args.get('raw'):
            json_data = {name: {'name': name, 'deviated': self.deviated_values(table, record)}
                         for name, record in records.items()}
            return Presenter().show_json(json_data)
        fields = ['#', 'name', 'deviated']
        rows = [[num, name, self.deviated_fields(table, record)]
                for num, (name, record) in enumerate(records.items(), start=1)]
        title = f' << {table.capitalize()} - Deviated >>'
        return Presenter().show_table(title, fields, rows)


    def filter_interface(self, table=None, data=None):
        """
        This method will generate the data as for
        row format from the interface
        """
        
        self.logger.debug(f'table => {table}')
        self.logger.debug(f'data => {data}')
        fields, rows, colored_fields = [], [], []
        fields = filter_columns(table)
        self.logger.debug(f'fields => {fields}')
        for field_key in fields:
            val_row = []
            for ele in data:
                if field_key in list(ele.keys()):
                    if ele[field_key] == 'in progress':
                        val_row.append(colored('in progress', 'green'))
                    elif ele[field_key] == 'queued':
                        val_row.append(colored('queued', 'yellow'))
                    elif ele[field_key] == 1:
                        val_row.append(colored('yes', 'green'))
                    elif ele[field_key] == 0:
                        val_row.append(colored('no', 'yellow'))
                    elif ele[field_key] == 'maintask':
                        val_row.append(colored('Main Task', 'blue'))
                    elif ele[field_key] == 'subtask':
                        val_row.append(colored('Sub Task', 'magenta'))
                    else:
                        val_row.append(ele[field_key])
                else:
                    val_row.append("--NA--")
                self.logger.debug(f'Element => {ele}')
            rows.append(val_row)
            val_row = []
            colored_fields.append(field_key)
        fields = colored_fields
        self.logger.debug(f'Rows before Swapping => {rows}')
        final_rows = []
        for array in range(len(rows[0])) :
            tmp = []
            for element in rows:
                tmp.append(element[array])
            final_rows.append(tmp)
        rows = final_rows
        # Adding Serial Numbers to the dataset
        fields.insert(0, '#')
        num = 1
        for outer in rows:
            outer.insert(0, num)
            num = num + 1
        # Adding Serial Numbers to the dataset
        return fields, rows


    def nested_lines(self, entries=None, keys=None):
        """
        One cell for a list of records - a group's interfaces, a redfishsetup's
        accounts. Each record opens with its identifying key flush left and the
        rest of its fields indented beneath it, so the eye finds where one record
        ends and the next begins. With keys given, only those fields are shown.
        """
        lines = []
        for entry in entries:
            for key, value in entry.items():
                if keys and key not in keys:
                    continue
                self.logger.debug(f'Key => {key} Value => {value}')
                indent = '' if key in ('interface', 'name') else '  '
                lines.append(f'{indent}{key} = {value}')
        return '\n'.join(lines)


    def filter_data(self, table=None, data=None):
        """
        This method will generate the data as for
        row format
        """
        self.logger.debug(f'Table => {table}')
        self.logger.debug(f'Data => {data}')
        fields, rows, colored_fields = [], [], []
        fields = filter_columns(table)
        self.logger.debug(f'Fields => {fields}')
        datacopy=data.copy()
        for ele in datacopy.keys():
            if '_override' in datacopy[ele]:
                if datacopy[ele]['_override'] and 'name' in datacopy[ele]:
                    data[ele]['name'] = f"{data[ele]['name']} *"
                del data[ele]['_override']
                if '_override' in fields:
                    fields.remove('_override')
        for field_key in fields:
            val_row = []
            num = 1
            for ele in data:
                if field_key in list((data[ele].keys())):
                    if isinstance(data[ele][field_key], list):
                        new_list = self.nested_lines(data[ele][field_key], filter_nested(table))
                        new_list = new_list if num == len(data) else f'{new_list}\n'
                        val_row.append(new_list)
                    elif isinstance(data[ele][field_key], dict):
                        # a map such as usergroups {name: role} reads as 'name (role), ...'
                        val_row.append(', '.join(f'{k} ({v})' for k, v in data[ele][field_key].items()))
                    elif field_key == 'tpm_uuid':
                        if data[ele][field_key]:
                            val_row.append(True)
                        else:
                            val_row.append(False)
                    else:
                        if table == "network":
                            if field_key == "network":
                                network = data[ele][field_key]
                                if "network_ipv6" in data[ele].keys():
                                    if data[ele]['network_ipv6'] not in ['', None]:
                                        network = f'{data[ele][field_key]}\n{data[ele]["network_ipv6"]}'
                                network = network if num == len(data) else f'{network}\n'
                                val_row.append(network)
                         
                            
                            elif field_key == "dhcp_range_begin":
                                dhcp_range_begin = data[ele][field_key]
                                if "dhcp_range_begin_ipv6" in data[ele].keys():
                                    if data[ele]['network_ipv6'] not in ['', None]:
                                        dhcp_range_begin = f'{data[ele][field_key]}\n{data[ele]["dhcp_range_begin_ipv6"]}'
                                dhcp_range_begin = dhcp_range_begin if num == len(data) else f'{dhcp_range_begin}\n'
                                val_row.append(dhcp_range_begin)
                           
                            
                            elif field_key == "dhcp_range_end":
                                dhcp_range_end = data[ele][field_key]
                                if "dhcp_range_end_ipv6" in data[ele].keys():
                                    if data[ele]['network_ipv6'] not in ['', None]:
                                        dhcp_range_end = f'{data[ele][field_key]}\n{data[ele]["dhcp_range_end_ipv6"]}'
                                dhcp_range_end = dhcp_range_end if num == len(data) else f'{dhcp_range_end}\n'
                                val_row.append(dhcp_range_end)
                            elif field_key == "dhcp_mode":
                                dhcp_mode = "--NA--"
                                if data[ele].get("dhcp_nodes_in_pool"):
                                    dhcp_mode = "nodes_in_pool"
                                elif data[ele].get("dhcp_nodes_only"):
                                    dhcp_mode = "nodes_only"
                                dhcp_mode = dhcp_mode if num == len(data) else f'{dhcp_mode}\n'
                                val_row.append(dhcp_mode)
                            else:
                                val_row.append(data[ele][field_key])
                        else:
                            val_row.append(data[ele][field_key])
                else:
                    val_row.append("--NA--")
                num = num + 1
            rows.append(val_row)
            self.logger.debug(f'Each Row => {val_row}')
            val_row = []
            colored_fields.append(field_key)
        fields = colored_fields
        final_rows = []
        for array in range(len(rows[0])) :
            tmp = []
            for element in rows:
                tmp.append(element[array])
            final_rows.append(tmp)
        rows = final_rows
        # Adding Serial Numbers to the dataset
        fields.insert(0, '#')
        num = 1
        for outer in rows:
            outer.insert(0, num)
            num = num + 1
        # Adding Serial Numbers to the dataset
        return Display.filter_fields(table, fields, rows)


    def base64_encode(self, content=None):
        """
        This method will encode a base 64 string.
        """
        try:
            if content is not None:
                content = base64.b64encode(content).decode("utf-8")
        except binascii.Error:
            self.logger.debug(f'Base64 Encode Error => {content}')
        return content


    def check_ascii_only(self, key=None, content=None):
        """
        Exit with a clear error if content (str or bytes, for an ASCII_ONLY_KEYS
        field) contains any non-ASCII character - e.g. a curly quote or dash
        pasted from a rich-text editor (TRIX-1868).
        """
        if isinstance(content, bytes):
            try:
                text = content.decode('utf-8')
            except UnicodeDecodeError as error:
                Message().error_exit(f'ERROR :: {key} is not valid UTF-8 text :: {error}')
                return
        else:
            text = content
        positions = {}
        for index, char in enumerate(text):
            if ord(char) > 127:
                positions.setdefault(char, []).append(index)
        if positions:
            detail = '\n'.join(
                f"  {char!r} (U+{ord(char):04X}) at position {indexes[0]}"
                + (f", {len(indexes)} occurrences" if len(indexes) > 1 else '')
                for char, indexes in positions.items())
            Message().error_exit(
                f"ERROR :: {key} contains characters outside plain ASCII - remove "
                f"them (often a curly quote or dash pasted from a rich-text editor) "
                f"and try again:\n{detail}")


    def base64_decode(self, content=None):
        """
        This method will decode the base 64 string.
        """
        try:
            if content is not None:
                content = content.replace("\r", "\\r")
                content = base64.b64decode(content, validate=True).decode("utf-8")
        except UnicodeDecodeError:
            self.logger.debug(f'Base64 Unicode Decode Error => {content}')
        except ValueError:
            # Covers binascii.Error and the ValueError b64decode raises for non-ASCII input.
            self.logger.debug(f'Base64 Decode Error => {content}')
        return content


    def update_dict(self, data=None):
        """
        Deep Update the Dict
        """
        for key, value in data.items():
            if isinstance(value, str):
                value = None if value == 'None' else value
                if value is not  None:
                    data[key] = self.base64_decode(value)
                    return self.update_dict(data)
            else:
                return self.update_dict(data)
        return data


    def callback(self, value=None):
        """
        This method is a call back method for the nested lookup.
        """
        if isinstance(value, str):
            if value.lower() == 'none':
                value = None
            elif value.lower() == 'true':
                value = True
            elif value.lower() == 'false':
                value = False
            elif value.lower() == 'null':
                value = None
        response = value
        if value not in  [None, True, False] and isinstance(value, str):
            response = self.base64_decode(value)
        return response


    def nested_dict(self, dictionary=None, limit=False):
        """
        This method will check the nested dictionary.
        """
        for key, value in dictionary.items():
            if isinstance(value, str):
                if key in EDITOR_KEYS:
                    doc = nested_alter({key : value}, key, self.callback)
                    dictionary[key] = self.less_content(doc[key], limit)
                else:
                    dictionary[key] = value
            elif isinstance(value, dict):
                # Recurse on the nested value, not the container - else it never gets smaller.
                dictionary[key] = self.nested_dict(value, limit)
            elif isinstance(value, list):
                return self.nested_list(dictionary, key, value, limit)
        return dictionary


    def nested_list(self, dictionary=None, key=None, value=None, limit=False):
        """
        This method will check the list for a dictionary.
        """
        response = []
        if value:
            for occurrence in value:
                if isinstance(occurrence, str):
                    if key in EDITOR_KEYS:
                        doc = nested_alter({key : occurrence}, key, self.callback)
                        response.append(self.less_content(doc[key], limit))
                    else:
                        response.append(occurrence)
                elif isinstance(occurrence, dict):
                    response.append(self.nested_dict(occurrence, limit))
        dictionary[key] = response
        return dictionary


    def less_content(self, content=None, limit=False):
        """
        This method will reduce the length of the content.
        """
        if limit:
            if content not in  [None, True, False] and isinstance(content, str):
                if len(content) > 60:
                    if "\n" in content:
                        total_lines = content.count('\n')
                        if total_lines-3 > 0:
                            last_line = f"\n{total_lines-3} More lines..."
                            content = content.split('\n', 3)
                            content = '\n'.join(content[:3])
                            content = f"{content}{last_line}"
                    else:
                        content = content[:60]+' ...'
        return content


    def limit_content(self, data=None, limit=False):
        """
        Trim already-decoded EDITOR_KEYS values for the table view, without
        running them back through prepare_json()'s base64_decode step.
        """
        if isinstance(data, list):
            return [self.limit_content(item, limit) for item in data]
        if isinstance(data, dict):
            for key, value in data.items():
                if isinstance(value, str) and key in EDITOR_KEYS:
                    data[key] = self.less_content(value, limit)
                elif isinstance(value, (dict, list)):
                    data[key] = self.limit_content(value, limit)
        return data


    def prepare_json(self, json_data=None, limit=False):
        """
        This method will decode the base 64 string.
        """
        self.logger.debug(f'Data Limit => {limit}')
        if isinstance(json_data, list):
            new_json_data=[]
            for list_data in json_data:
                new_json_data.append(self.prepare_json(list_data, limit))
            return new_json_data
        elif isinstance(json_data, dict):
            for key, value in json_data.items():
                if isinstance(value, str):
                    if key in EDITOR_KEYS:
                        doc = nested_alter({key : value}, key, self.callback)
                        json_data[key] = self.less_content(doc[key], limit)
                    else:
                        json_data[key] = value
                elif isinstance(value, dict):
                    json_data[key] = self.nested_dict(value, limit)
                elif isinstance(value, list):
                    final_list = []
                    if value:
                        for occurrence in value:
                            if isinstance(occurrence, str):
                                doc = nested_alter({key : occurrence}, key, self.callback)
                                final_list.append(self.less_content(doc[key], limit))
                            elif isinstance(occurrence, dict):
                                final_list.append(self.nested_dict(occurrence, limit))
                    json_data[key] = final_list
        return json_data


    def get_secrets(self, table=None, data=None):
        """
        This method will filter data for Secrets
        """
        self.logger.debug(f'Table => {table} and Data => {data}')
        rows, colored_fields = [], []
        fields = filter_columns(table)
        self.logger.debug(f'Fields => {fields}')
        # Built from the field list, not fixed appends, so it can't desync from filter_columns/sortby.
        for key in data:
            for value in data[key]:
                self.logger.debug(f'Key => {key} and Value => {value}')
                new_row = []
                for field in fields:
                    if field in ('Node', 'Group'):
                        new_row.append(key)
                    elif field == 'content':
                        content = self.base64_decode(value.get('content'))
                        if content is not None:
                            new_row.append(content[:60]+'...')
                        else:
                            new_row.append(content)
                    else:
                        new_row.append(value.get(field))
                rows.append(new_row)
        for newfield in fields:
            colored_fields.append(newfield)
        fields = colored_fields
        # Adding Serial Numbers to the dataset
        fields.insert(0, '#')
        num = 1
        for outer in rows:
            outer.insert(0, num)
            num = num + 1
        # Adding Serial Numbers to the dataset
        return fields, rows


    def filter_secret_col(self, table=None, data=None):
        """
        This method will generate the data as for
        row format
        """
        self.logger.debug(f'Table => {table} and Data => {data}')
        rows, colored_fields = [], []
        fields = sortby(table)
        self.logger.debug(f'Fields => {fields}')
        # Built from the field list, not fixed appends, so it can't desync from filter_columns/sortby.
        for key in data:
            for value in data[key]:
                self.logger.debug(f'Key => {key} and Value => {value}')
                new_row = []
                for field in fields:
                    if field in ('Node', 'Group'):
                        new_row.append(key)
                    elif field == 'content':
                        content = self.base64_decode(value.get('content'))
                        if content is not None:
                            new_row.append(content[:60]+'...')
                        else:
                            new_row.append(content)
                    else:
                        new_row.append(value.get(field))
                rows.append(new_row)
        for newfield in fields:
            colored_fields.append(newfield)
        fields = colored_fields
        # Adding Serial Numbers to the dataset
        fields.insert(0, '#')
        num = 1
        for outer in rows:
            outer.insert(0, num)
            num = num + 1
        # Adding Serial Numbers to the dataset
        new_fields, new_row = [], []
        for row in rows:
            new_fields = new_fields + fields
            new_row = new_row + row
            new_fields.append("")
            new_row.append("")
        return new_fields, new_row


    def brief_disklayout(self, raw=None):
        """
        Render a stored disklayout as a short block for `show`, in the same shape
        `show` already uses for interfaces: an unindented header per set, then its
        volumes indented under it.

        `show` is the command everyone runs first, so the layout should be legible
        there rather than a wall of JSON truncated by the table. The full document
        stays one command away via showdisklayout (-R for the JSON).

        A set's volumes share ONE line, and that is load-bearing rather than
        cosmetic: less_content keeps only the first three lines of anything longer
        than 60 characters, so a line per volume would silently lose most of itself
        on screen. Provider and volume names are the detail that gets dropped here;
        showdisklayout carries them.

        Never raises. This sits in the common show path for both node and group,
        and stored content is not ours to trust -- a layout that cannot be parsed
        must not take `luna node show` down with it.
        """
        if raw is None or not str(raw).strip():
            return raw
        try:
            layout = json.loads(raw)
            sets = layout.get('sets')
            if not isinstance(sets, list):
                raise ValueError('sets must be a list')
            lines = []
            for a_set in sets:
                devices = a_set.get('devices')
                where = ', '.join(devices) if isinstance(devices, list) and devices else (
                    a_set.get('selection') or '?')
                lines.append(f"set = {a_set.get('name')} ({where}, raid {a_set.get('raid')})")
                volumes = a_set.get('volumes')
                if not isinstance(volumes, list):
                    continue
                parts = []
                for vol in volumes:
                    mount, filesystem = vol.get('mountpoint') or '?', vol.get('fs') or '?'
                    size = vol.get('size') or '-'
                    # swap's mountpoint IS "swap"; printing both just repeats it.
                    parts.append(f'{mount} {size}' if mount == filesystem
                                 else f'{mount} {filesystem} {size}')
                if parts:
                    lines.append('  ' + ', '.join(parts))
            return '\n'.join(lines) if lines else raw
        except (ValueError, TypeError, AttributeError, KeyError) as exp:
            self.logger.debug(f'Could not summarise disklayout => {exp}')
            return '<unreadable disklayout JSON - see showdisklayout -R>'


    def brief_mounts(self, raw=None):
        """
        Render a stored mounts document as one short line for `show`: the paths
        it declares. The full document stays one command away via showmounts.

        One line, deliberately: less_content keeps only the first three lines of
        anything longer than 60 characters, so a line per mount would silently
        lose most of a real document on screen.

        Never raises, for the same reason as brief_disklayout: stored content is
        not ours to trust and must not take `show` down with it.
        """
        if raw is None or not str(raw).strip():
            return raw
        try:
            document = json.loads(raw)
            mounts = document.get('mounts')
            if not isinstance(mounts, list):
                raise ValueError('mounts must be a list')
            paths = [str(mount.get('path')) for mount in mounts]
            return f"{len(paths)} mounts: {', '.join(paths)}" if paths else 'no mounts'
        except (ValueError, TypeError, AttributeError, KeyError) as exp:
            self.logger.debug(f'Could not summarise mounts => {exp}')
            return '<unreadable mounts JSON - see showmounts -R>'


    def filter_data_col(self, table=None, data=None):
        """
        This method will generate the data as for row format
        """
        # self.table = "network"
        self.logger.debug(f'Table => {table} and Data => {data}')
        defined_keys = sortby(table)
        self.logger.debug(f'Fields => {defined_keys}')
        space = spacer(table)
        merge_exception = None
        if table == 'node':
            merge_exception = ["prescript", "partscript", "postscript"]
        data, override = self.merge_source(table, data, merge_exception)
        datacopy=data.copy()
        for key in datacopy.keys():
            if key == '_override':
                if data[key]:
                    data['info'] = "Config differs from parent - local overrides"
                del data[key]
        for new_key in list(data.keys()):
            if new_key not in defined_keys:
                defined_keys.append(new_key)
        index_map = {v: i for i, v in enumerate(defined_keys)}
        data = sorted(data.items(), key=lambda pair: index_map[pair[0]])
        self.logger.debug(f'Sorted Data => {data}')
        fields, rows = [], []
        for key in data:
            key_name = key[0]
            if key_name in override:
                key_name += ' *'
            fields.append(key_name)
            if isinstance(key[1], list):
                rows.append(self.nested_lines(key[1]))
            elif isinstance(key[1], dict):
                new_list = []
                num = 1
                for internal in key[1]:
                    self.logger.debug(f'Key => {internal} and Value => {key[1][internal]}')
                    in_key = internal
                    in_val = key[1][internal]
                    new_list.append(f'{in_key} = {in_val} ')
                    num = num + 1
                new_list = '\n'.join(new_list)
                rows.append(new_list)
                new_list = []
            elif key[0] == 'access':
                rows.append(self.access_in_words(key[1]))
            else:
                rows.append(key[1])
            if space and key[0] in space:
                fields.append('')
                rows.append('')
        fields = ['source' if item.startswith('_') else item for item in fields]
        return Display.filter_fields(table, fields, rows, column=True)


    def access_triplet_in_words(self, triplet=None):
        """
        Three characters as a person holds them, with their meaning: 'r-x (read, operate)'.
        """
        text = str(triplet or '')
        if len(text) != 3 or any(c not in 'rwx-' for c in text):
            return triplet
        names = {'r': 'read', 'w': 'change', 'x': 'operate'}
        words = [names[c] for c in text if c != '-']
        return f"{text} ({', '.join(words) if words else 'nothing'})"

    def access_in_words(self, mode=None):
        """
        The mode as the daemon renders it, followed by what each class may do, in words:
        'rwxr-x--- (owner: read, change, operate · team: read, operate · others: nothing)'.
        The letters stay because chmod takes them; the words say what they mean.
        """
        text = str(mode or '')
        if len(text) != 9 or any(c not in 'rwx-' for c in text):
            return mode
        names = {'r': 'read', 'w': 'change', 'x': 'operate'}
        classes = []
        for label, triplet in (('owner', text[0:3]), ('team', text[3:6]), ('others', text[6:9])):
            words = [names[c] for c in triplet if c != '-']
            classes.append(f"{label}: {', '.join(words) if words else 'nothing'}")
        return f"{text} ({' · '.join(classes)})"


    def merge_source(self, table=None, data=None, exception=None):
        """
        This method will merge *_source field to the real field with braces and remove the
        *_source keys from the output.
        """
        response = deepcopy(data)
        override = overrides(table)
        resp_overrides = []
        for key, value in data.items():
            script = True if 'part' in key or 'post' in key or 'pre' in key else False
            if '_source' in key:
                raw_name = key.replace('_source', '')
                if raw_name[0] == '_':
                    raw_name = raw_name[1:]
                if table == value:
                    if raw_name in override:
                        resp_overrides.append(raw_name)
                if exception and raw_name in exception:
                    default_value = data[key]
                    response[key] = f'({default_value})'
                    default_value = data[raw_name].rstrip()
                    if len(default_value) == 0:
                        response[raw_name] = '<empty>'
                    else:
                        response[raw_name] = default_value
                    continue
                if isinstance(data[raw_name], str):
                    default_value = data[raw_name].rstrip()
                    if len(default_value) == 0:
                        default_value = '<empty>'
                else:
                    default_value = data[raw_name]
                if value in data:
                    if script is True and default_value != '<empty>':
                        response[raw_name] = f'({data[value]}) {default_value}'
                    else:
                        response[raw_name] = f'{default_value} ({data[value]})'
                else:
                    if str(value) == str(table):
                        response[raw_name] = f'{default_value}'
                    else:
                        if script is True and default_value != '<empty>':
                            response[raw_name] = f'({value}) {default_value}'
                        else:
                            response[raw_name] = f'{default_value} ({value})'
                del response[key]
        return response, resp_overrides


    def filter_osimage_col(self, table=None, data=None):
        """
        This method will generate the data as for row format
        """
        self.logger.debug(f'Table => {table} and Data => {data}')
        defined_keys = sortby(table)
        self.logger.debug(f'Fields => {defined_keys}')
        for new_key in list(data.keys()):
            if new_key not in defined_keys:
                defined_keys.append(new_key)
        index_map = {v: i for i, v in enumerate(defined_keys)}
        data = sorted(data.items(), key=lambda pair: index_map[pair[0]])
        self.logger.debug(f'Sorted Data => {data}')
        osimage = ["OSImage\n"]
        fields, rows = ["Tags\n"], ["Details\n"]
        for key in data:
            fields.append(key[0])
            osimage.append(key[1]['osimage'])
            if isinstance(key[1], list):
                new_list = []
                for internal in key[1]:
                    for internal_val in internal:
                        self.logger.debug(f'Key: {internal_val} Value: {internal[internal_val]}')
                        if internal_val == "interface":
                            new_list.append(f'{internal_val} = {internal[internal_val]}')
                        else:
                            new_list.append(f'  {internal_val} = {internal[internal_val]}')
                new_list = '\n'.join(new_list)
                rows.append(new_list)
                new_list = []
            elif isinstance(key[1], dict):
                new_list = []
                num = 1
                for internal in key[1]:
                    self.logger.debug(f'Key => {internal} and Value => {key[1][internal]}')
                    if internal != "name":
                        in_key = internal
                        in_val = key[1][internal]
                        if len(key[1]) == num:
                            new_list.append(f'{in_key} = {in_val} \n')
                        else:
                            new_list.append(f'{in_key} = {in_val} ')
                    num = num + 1
                new_list = '\n'.join(new_list)
                rows.append(new_list)
                new_list = []
            else:
                rows.append(key[1])
        return fields, osimage, rows


    def filter_nodelist_col(self, table=None, data=None, extra_fields=None):
        """
        This method will generate the data as for
        row format
        """
        self.logger.debug(f'Table => {table}')
        self.logger.debug(f'Data => {data}')
        fields, rows, colored_fields = [], [], []
        fields = filter_columns(table)
        if extra_fields:
            fields = fields + [field for field in extra_fields if field not in fields]
        self.logger.debug(f'Fields => {fields}')
        macaddress_row = []
        ipaddress_row = []
        datacopy=data.copy()
        for ele in datacopy.keys():
            if '_override' in datacopy[ele]:
                if datacopy[ele]['_override'] and 'name' in datacopy[ele]:
                    data[ele]['name'] = f"{data[ele]['name']} *"
                del data[ele]['_override']
                if '_override' in fields:
                    fields.remove('_override')
        for field_key in fields:
#            if field_key in ['prescript', 'partscript', 'postscript']:
#               continue
            val_row = []
            num = 1
            for ele in data:
                if field_key in list((data[ele].keys())):
                    if isinstance(data[ele][field_key], list):
                        new_list = []
                        if field_key == 'interfaces':
                            internal_macaddress = []
                            internal_ipaddress = []
                            for internal in data[ele][field_key]:
                                internal_interface, interface_details = None, ''
                                if 'interface' in internal:
                                    internal_interface = internal['interface']
                                if 'macaddress' in internal:
                                    internal_macaddress.append(f"{internal_interface} = {internal['macaddress']}")
                                if internal_interface:
                                    for internal_val in ['ipaddress','ipaddress_ipv6']:
                                        if internal_val in internal and internal[internal_val]:
                                            in_key = internal_val
                                            in_val = internal[internal_val]
                                            interface_details += in_val + ' '
                                    if 'dhcp' in internal and internal['dhcp']:
                                        interface_details += 'dhcp '
                                    internal_ipaddress.append(f'{internal_interface} = {interface_details} ')
                            # adding a nasty dirty space when we have multiple interfaces. spacer.
                            if len(internal_macaddress)>1 or len(internal_ipaddress)>1:
                                internal_ipaddress.append('')
                                internal_macaddress.append('')
                            # --
                            internal_macaddress = '\n'.join(internal_macaddress)
                            internal_ipaddress = '\n'.join(internal_ipaddress)
                            macaddress_row.append(internal_macaddress)
                            ipaddress_row.append(internal_ipaddress)
                        else:
                            for internal in data[ele][field_key]:
                                for internal_val in internal:
                                    self.logger.debug(f'Key => {internal_val}')
                                    self.logger.debug(f'Value => {internal[internal_val]}')
                                    in_key = internal_val
                                    in_val = internal[internal_val]
                                    new_list.append(f'{in_key} = {in_val} ')
                        new_list = '\n'.join(new_list)
                        val_row.append(new_list)
                        new_list = []
                    else:
                        val_row.append(data[ele][field_key])
                else:
                    val_row.append("--NA--")
                num = num + 1
            rows.append(val_row)
            self.logger.debug(f'Each Row => {val_row}')
            val_row = []
            colored_fields.append(field_key)
        rows.append(macaddress_row)
        rows.append(ipaddress_row)
        colored_fields.append('MAC addresses')
        colored_fields.append('IP addresses')
        # removing the column for interfaces. it's empty at this stage anyways
        index_for_interfaces = colored_fields.index('interfaces')
        del colored_fields[index_for_interfaces]
        del rows[index_for_interfaces]
        fields = colored_fields
        final_rows = []
        for array in range(len(rows[0])) :
            tmp = []
            for element in rows:
                tmp.append(element[array])
            final_rows.append(tmp)
        rows = final_rows
        # Adding Serial Numbers to the dataset
        fields.insert(0, '#')
        num = 1
        for outer in rows:
            outer.insert(0, num)
            num = num + 1
        # Adding Serial Numbers to the dataset
        return Display.filter_fields(table, fields, rows)
