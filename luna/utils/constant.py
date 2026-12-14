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
Constant File for the CLI.
"""
__author__      = "Sumit Sharma"
__copyright__   = "Copyright 2025, Luna2 Project [CLI]"
__license__     = "GPL"
__version__     = "2.2"
__maintainer__  = "Sumit Sharma"
__email__       = "sumit.sharma@clustervision.com"
__status__      = "Development"

import types

INI_FILE = '/trinity/local/luna/cli/config/luna.ini'
TOKEN_FILE = '/trinity/local/luna/cli/config/token.txt'
# A person's own login, read before the controller's file; luna access login writes it.
USER_INI_FILE = '~/.luna/luna.ini'
USER_TOKEN_FILE = '~/.luna/token'
USER_LOG_FILE = '~/.luna/luna2-cli.log'
VERSION_FILE = 'VERSION.txt'
LOG_DIR = '/var/log/luna'
LOG_FILE = '/var/log/luna/luna2-cli.log'
DAEMON_INI_FILE = '/trinity/local/luna/daemon/config/luna.ini'
DAEMON_LOG_FILE = '/var/log/luna/luna2-daemon.log'
ARCHITECTURE_CHOICES = ['x86', 'arm64', 'openpower']
ARCHITECTURE_META = '{' + ','.join(ARCHITECTURE_CHOICES) + '}'
BOOL_CHOICES = ['y', 'yes', 'n', 'no', '']
BOOL_META = "{y,yes,n,no,''}"
BOOL_KEYS = [
    'debug',
    'security',
    'createnode_ondemand',
    'createnode_macashost',
    'nextnode_discover',
    'dhcp',
    'setupbmc',
    'setupredfish',
    'netboot',
    'bootmenu',
    'service'
]
EDITOR_KEYS = [
    'options', 'content', 'comment', 'prescript', 'partscript', 'postscript', 'grab_filesystems',
    'grab_exclude', 'kerneloptions', 'ztpconfig', 'disklayout', 'osimage_filter', 'mounts'
]
# Free-text fields rejected if they contain a non-ASCII character (TRIX-1868).
# content is excluded: it is a byte-preserving path for binary secrets/profile files.
ASCII_ONLY_KEYS = ['comment', 'prescript', 'partscript', 'postscript']
SERVICE_ACTIONS = ['start', 'stop', 'restart', 'reload', 'status']
SERVICES = ['dhcp', 'dns']
TOOL_DESCRIPTION = '''\
    Manage Luna Cluster
    --------------------------------
        - This tool will be helpful to communicate with the luna daemon.
        - use -h or --help at any point where you are not sure what to use.
'''
# TOOL_EPILOG = '© 2025 ClusterVision'
TOOL_EPILOG = ''


def parser_doc(table: str) -> types.SimpleNamespace:
    """
    This method provide the documentation for the subparsers.
    """
    response = types.SimpleNamespace()
    static = {
        "cluster" : {
            "help": "Cluster Information.",
            "description":  '''\
                Luna cluster shows and alters cluster level configuration
                like DNS forwarders, provisioning method etc.
            '''
        },
        "cloud": {
            "help": "Cloud Operations.",
            "description":  '''\
                This refers to anything related to external cloud provider(s)
                and making changes to those within trinityX.
            '''
        },
        "network": {
            "help": "Network operations.",
            "description":  '''\
                Luna network manages the networks. Changed values will also
                automatically be reflected in depended components like groups
                and nodes where respective interfaces are member of the
                altered network.
            '''
        },
        "osimage": {
            "help": "OSImage operations.",
            "description":  '''\
                This refers to changes and management of supported osimages
                within trinityX and to boot worker nodes.
            '''
        },
        "bmcsetup": {
            "help": "BMC Setup operations.",
            "description":  '''\
                Luna bmcsetup manages bmc or ipmi configurations through
                profiles. In here netchannels and passwords can be configured.
            '''
        },
        "redfishsetup": {
            "help": "Redfish Setup operations.",
            "description":  '''\
                Luna redfishsetup manages how Luna reaches a BMC over Redfish -
                the scheme, the port and whether the certificate is verified -
                together with the accounts it logs in with. A node picks one up
                from its group unless it names one of its own.
            '''
        },
        "biosconfig": {
            "help": "BIOS Configuration operations.",
            "description":  '''\
                Luna biosconfig manages BIOS settings grabbed off a golden node,
                to be pushed to other nodes of the same hardware. A configuration
                is created by 'luna node biosgrab' rather than by hand, and holds
                only what the node's own attribute registry says may be carried
                to another machine. Its exclude list can be changed here, and a
                clone of it becomes a profile once entries are changed on it
                by concept (--set hyperthreading=off). Assign a configuration to
                a node or a group (--biosconfig) and 'biospush' with no name
                pushes what is assigned.
            '''
        },
        "firmwarecatalog": {
            "help": "Firmware Catalogue operations.",
            "description":  '''\
                Luna firmwarecatalog holds the version each firmware component
                should be running, per kind of hardware, and the image that
                carries it. It is keyed on the manufacturer and model a board
                reports and never on a group, because one group routinely holds
                more than one platform. An entry is written here rather than
                grabbed from a machine: it is desired state, so it has to be
                stated. Apply it with 'luna node firmwarepush'.
            '''
        },
        "switch": {
            "help": "Switch operations.",
            "description":  '''\
                Luna switch manages the optional switches. Switches configured
                with an IP address and OID will be scanned on interval to aid in
                switch port based node detection.
            '''
        },
        "otherdev": {
            "help": "Other Devices operations.",
            "description":  '''\
                Luna otherdev(ices) allows to add, change and remove devices like
                cameras, PDU-s and UPS-es. These devices will not be probed or
                accessed are primarily there to complete a rack layout (pun) or
                cluster interal DNS zone information.
            '''
        },
        "rack": {
            "help": "Rack operations.",
            "description":  '''\
                Luna rack manages racks and the placement of devices inside them,
                mirroring the TrinityX OOD Rack View from the command line.
            '''
        },
        "group" : {
            "help": "Group operations.",
            "description":  '''\
                Luna group manages the groups or categories of nodes. Nodes are
                typically member of a group where equal configuration can be done
                on a higher level. Good examples are to use a group for nodes where
                these boot the same osimage. It is common practice to have separate
                groups for a function or category like a compute node category,
                storage servers and login nodes.
            '''
        },
        "node" : {
            "help": "Compute Node operations.",
            "description":  '''\
                Luna node manages the nodes. All inheritable configuration from the
                group or cluster can be overridden here. This offers a great range of
                freedom where a set of nodes being nearly identical except for e.g.
                the bmcsetup can be setup without having duplicate configuration.
                The alternative bmcsetup profile can be simply set for just that node.
            '''
        },
        "secrets" : {
            "help": "Secrets operations.",
            "description":  '''\
                Luna secrets stores data for the cluster, groups and nodes in an encrypted
                way. Secrets is typically used to store keytabs, certificates or other
                sensitive information that would otherwise be stored inside the osimage.
                Secrets stack: a node receives the cluster secrets, its group secrets and
                its own, all of them.
            '''
        },
        "boot" : {
            "help": "Where nodes are in a (re)boot cycle.",
            "description":  '''\
                Luna boot summarises where the cluster is in a boot: how many nodes are
                waiting to be handed their installer, how many are fetching their image,
                how many are configuring, and how many are done. Grouped by group and by
                the osimage each node will actually boot.
            '''
        },
        "profile" : {
            "help": "Profile operations.",
            "description":  '''\
                Luna profile bundles configuration files with a service to act on, and
                assigns that bundle to groups and nodes. The files are written into the
                node during install and the service is enabled or disabled accordingly.
                Profiles stack: a node applies the profiles of its group plus its own.
            '''
        },
        "service" : {
            "help": "Service operations.",
            "description":  '''\
                Luna service allows to manually stop, start, restart and status services
                like dns and dhcp.
            '''
        },
        "control" : {
            "help": "Control Nodes.",
            "description":  '''\
                This is a Luna tool fully supporting the APIs. It replaces the separate
                lpower tool.
            '''
        },
        "monitor" : {
            "help": "Get Monitor Status.",
            "description":  '''\
                This relates to monitoring luna status messages and queues.
            '''
        },
        "user" : {
            "help": "Luna users.",
            "description":  '''\
                The identities that hold a Luna token: people and service accounts.
                Not the cluster's OS accounts, which obol manages.
            '''
        },
        "usergroup" : {
            "help": "Usergroups, memberships and the directory group map.",
            "description":  '''\
                Organisations, departments and teams of Luna users; the role each
                member holds in them; and the map from a directory group onto a
                usergroup. Not a node group, and not an OS group.
            '''
        },
        "access" : {
            "help": "Login, whoami, chmod, chgrp, chown, add or remove a usergroup or an owner.",
            "description":  '''\
                Log in as yourself, ask who the daemon takes you for, and change who
                may do what with an object: its mode, its usergroups, its owners.
            '''
        }
    }
    response.help = static[table]["help"]
    response.description = static[table]["description"]
    return response


def actions(table: str) -> list:
    """
    This method provide the actions for the class.
    """
    response = False
    common_actions = ["list", "show", "add", "change", "rename", "clone", "remove"]
    network_actions = ["list", "show", "add", "change", "rename", "remove"]
    interface_actions = ["listinterface", "showinterface", "changeinterface", "removeinterface", "renameinterface"]
    inventory_actions = ["listinventory", "showinventory", "refreshinventory", "setupredfish"]
    disklayout_actions = ["showdisklayout", "showmounts", "addmount", "removemount"]
    profile_actions = ["assignprofile", "unassignprofile"]
    member_action = ["member"]
    static = {
        "cloud" : network_actions,
        "group": common_actions + member_action + ["ospush", "biospush", "firmwarepush"] + interface_actions + disklayout_actions + profile_actions,
        "node": common_actions + ["osgrab", "ospush", "biosgrab", "biospush", "firmwarepush"] + interface_actions + inventory_actions + disklayout_actions + profile_actions,
        "boot": ["status"],
        "profile": common_actions + member_action + ["status", "addfile", "changefile", "removefile"],
        "network": network_actions + ["reserve", "ipinfo", "nextip", "dns", "route"],
        "osimage": common_actions + member_action + ["create", "pack", "cancel", "kernel", "tag", "updatecerts", "export", "import"],
        "bmcsetup": common_actions + member_action,
        "redfishsetup": common_actions + member_action + ["addaccount", "changeaccount", "removeaccount"],
        # no add: a configuration comes into existence by being grabbed off a
        # node, never by being typed in. A clone of that grab is a profile
        "biosconfig": ["list", "show", "change", "clone", "rename", "remove", "status"],
        # an entry is desired state, written by hand, so unlike biosconfig it has
        # an add. There is no clone: two entries differing in one field is how a
        # catalogue starts disagreeing with itself about the same hardware
        "firmwarecatalog": ["list", "show", "add", "change", "rename", "remove", "status"],
        "otherdev": common_actions,
        "rack": network_actions + ["place", "unplace", "resize", "orient", "inventory", "pool", "export", "import"],
        "switch" : common_actions + ["listinterface", "showinterface", "changeinterface", "removeinterface", "renameinterface"],
        "control" : ["power", "sel", "chassis", "redfish", "nextboot"],
        "power" : ["on", "off", "status", "reset", "cycle"],
        "sel" : ["list", "clear"],
        "chassis" : ["identify", "noidentify"],
        "redfish" : ["upload", "setting"],
        # bios arms a one-shot boot into BIOS setup and resets; status reads the
        # override back; clear disarms it without a reset. Redfish only: the IPMI
        # boot flags are not reliable
        "nextboot" : ["bios", "status", "clear"],
        "tag_osimage" : ["change", "remove"],
        "user": network_actions + ["access"],
        "usergroup": network_actions + ["member", "addmember", "removemember", "map", "addmap", "removemap", "access"],
        "access": ["login", "logout", "whoami", "chmod", "chgrp", "chown", "addusergroup", "removeusergroup",
                   "addowner", "removeowner"]
    }
    response = list(static[table])
    return response


# The tables the daemon governs with owners, usergroups and access; the same three fields
# join every list and show of them, as ls -l shows a file's owner, group and mode.
GOVERNED_TABLES = ('node', 'group', 'osimage', 'bmcsetup', 'redfishsetup', 'biosconfig', 'firmwarecatalog',
                   'profile', 'cluster', 'network', 'route', 'cloud', 'switch', 'otherdevices', 'otherdev', 'rack')
ACCESS_FIELDS = ['owners', 'usergroups', 'access']

# Optional [DISPLAY] preferences, enabled by default on governed list and show views.
# Add a field group here to reuse the same configuration and filtering logic.
FILTER_FIELDS = {'SHOW_RBAC': tuple(ACCESS_FIELDS)}


def filter_columns(table: str) -> list:
    """
    This method remove the unnecessary fields from the dataset.
    """
    response = False
    static = {
        'user': ['username', 'source', 'enabled', 'admin', 'delegate', 'usergroups', 'lastlogin'],
        'usergroup': ['name', 'comment', 'hardware', 'members'],
        'cloud': ['name', 'type'],
        'bmcsetup': ['name', 'userid', 'netchannel', 'mgmtchannel', 'unmanaged_bmc_users', 'cipher'],
        'redfishsetup': ['name', 'scheme', 'port', 'verify', 'accounts'],
        'biosconfig': ['name', 'manufacturer', 'model', 'biosversion', 'grabbedfrom', 'settings'],
        'firmwarecatalog': ['name', 'manufacturer', 'model', 'component', 'version', 'imagefile'],
        'group': ['name', 'bmcsetupname', 'osimage', 'roles', 'interfaces'],
        'groupinterface': ['interface', 'network', 'options', 'vlanid', 'vlan_parent',
                           'bond_mode', 'bond_slaves', 'dhcp', 'mtu'],
        'groupsecrets': ['Group', 'name', 'path', 'owner', 'mode', 'content'],
        'clustersecrets': ['name', 'path', 'owner', 'mode', 'content'],
        'profile': ['name', 'scope', 'service', 'action', 'files'],
        'profilefile': ['name', 'path', 'owner', 'mode', 'content'],
        'network': ['name', 'network', 'type', 'zone', 'dhcp', 'dhcp_range_begin', 'dhcp_range_end',
                    'shared', 'dhcp_mode'],
        'dns': ['host', 'ipaddress'],
        'route': ['name', 'destination', 'gateway', 'metric', 'device', 'assigned'],
        'node': [
            'name', 'group', 'osimage', 'setupbmc', 'bmcsetup', 'status', 'tpm_present',
            'interfaces'
        ],
        'nodeinterface': ['interface', 'ipaddress', 'macaddress', 'network', 'options', 'mtu',
                          'vlanid', 'vlan_parent', 'bond_mode', 'bond_slaves', 'dhcp'],
        'switchinterface': ['interface', 'mgmt', 'ipaddress', 'ipaddress_ipv6', 'macaddress', 'network'],
        'nodesecrets': ['Node', 'name', 'path', 'owner', 'mode', 'content'],
        'osimage': ['name', 'path', 'kernelversion', 'distribution', 'osrelease', 'architecture',
                    'lastpacked'],
        'otherdev': ['name', 'network', 'ipaddress', 'macaddress', 'comment'],
        'switch': ['name', 'network', 'oid', 'read', 'ipaddress', 'netboot'],
        'osimagetag': ['osimage', 'name', 'kernelfile', 'initrdfile', 'imagefile', 'path', 'nodes',
                       'groups'],
        'status': ['username_initiator', 'request_id', 'read', 'message', 'created'],
        'queue': [
            'username_initiator', 'queue_id', 'request_id', 'level', 'status', 'subsystem', 'task', 'created'
        ]
    }
    response = list(static.get(table) or [])
    if table in GOVERNED_TABLES:
        # ls -l: who owns it and who may do what, on every governed listing
        response += [field for field in ACCESS_FIELDS if field not in response]
    return response


def filter_nested(table: str) -> list:
    """
    The keys a list view keeps of a record inside a cell. The list is the
    overview and, like bmcsetup's, leaves credentials out; show renders the
    whole record.
    """
    response = False
    static = {
        'redfishsetup': ['name', 'username'],
    }
    if table in static:
        response = list(static[table])
    return response


def overrides(table=None):
    """
    This method has information regarding what could be an override for what table: node, group,
    cluster, etc
    """
    response = False
    static = {
        'node': [
            'osimage', 'osimagetag', 'kerneloptions', 'setupbmc', 'bmcsetup', 'redfishsetup', 'biosconfig', 'netboot', 'ipxe_kernel',
            'bootmenu', 'roles', 'scripts', 'prescript', 'partscript', 'postscript',
            'install_mode', 'disklayout', 'osimage_filter', 'mounts',
            'provision_interface', 'provision_method', 'provision_fallback', 'routes',
            'unmanaged_bmc_users'
        ],
        'group': [
            'provision_method', 'provision_interface', 'provision_fallback', 'kerneloptions',
            'osimagetag', 'install_mode', 'routes', 'mounts',
            'ipxe_kernel', 'bootmenu', 'unmanaged_bmc_users'
        ]
    }
    if table and table in static:
        response = list(static[table])
    return response


def sortby(table: str) -> list:
    """
    This method remove the unnecessary fields from the dataset.
    """
    response = False
    static = {
        'cluster': [
            'name', 'controller', 'technical_contacts', 'provision_method', 'provision_fallback',
            'install_mode', 'packing_bootpause', 'mounts',
            'nameserver_ip', 'forwardserver_ip', 'domain_search', 'bind_legacy', 'dnssec_enable',
            'dnssec_validation', 'ntp_server',
            'nextnode_discover', 'createnode_ondemand', 'createnode_macashost', 'security',
            'user', 'owners', 'usergroups', 'access', 'debug'
        ],
        'cloud': ['name', 'type'],
        # grouped, and the groups are what the dividers below draw a rule between:
        # identity, then where the machine is, then how we reach its BMC, then how
        # it boots, then what is layered onto it, then how it is installed, then the
        # scripts, then provisioning. A field that is not listed here still appears -
        # it is appended at the end - so adding one to the schema and forgetting this
        # list is untidy rather than invisible.
        'node': [
            'info',
            'name', 'hostname', 'status', 'vendor', 'assettag', 'group', 'osimage', 'osimagetag',
            'interfaces', 'routes', 'position', 'switch', 'switchport', 'cloud',
            'setupbmc', 'setupredfish', 'bmcsetup', 'redfishsetup', 'unmanaged_bmc_users',
            'netboot', 'ipxe_kernel', 'kerneloptions', 'biosconfig', 'bootmenu', 'service',
            'roles', 'scripts', 'profiles', 'profiles_digest',
            'install_mode', '_disklayout_source', 'disklayout',
            '_osimage_filter_source', 'osimage_filter',
            '_mounts_source', 'mounts',
            '_prescript_source', 'prescript',
            '_partscript_source', 'partscript',
            '_postscript_source', 'postscript',
            'provision_interface', 'provision_method', 'provision_fallback', 'tpm_uuid',
            'tpm_pubkey', 'tpm_sha256',
            'owners', 'usergroups', 'access',
            'comment'
        ],
        # the same blocks as 'node' above, in the same order, minus the fields a
        # group does not have. Reading one after the other should not feel like
        # two different tools.
        'group': [
            'info',
            'name', 'domain', 'osimage', 'osimagetag',
            'interfaces', 'routes',
            'setupbmc', 'setupredfish', 'bmcsetupname', 'redfishsetupname',
            'unmanaged_bmc_users',
            'netboot', 'ipxe_kernel', 'kerneloptions', 'biosconfig', 'bootmenu',
            'roles', 'scripts', 'profiles',
            'install_mode', 'disklayout', 'osimage_filter', '_mounts_source', 'mounts',
            'prescript', 'partscript', 'postscript',
            'provision_interface', 'provision_method', 'provision_fallback',
            'owners', 'usergroups', 'access',
            'comment'
        ],
        'bmcsetup': [
            'name', 'userid', 'username', 'password', 'unmanaged_bmc_users',
            'netchannel', 'mgmtchannel', 'cipher',
            'owners', 'usergroups', 'access',
            'comment'
        ],
        'redfishsetup': [
            'name', 'scheme', 'port', 'verify',
            'accounts',
            'owners', 'usergroups', 'access',
            'comment'
        ],
        'biosconfig': [
            'name', 'manufacturer', 'model', 'biosversion',
            'grabbedfrom', 'updated',
            'settings', 'grab_exclude',
            'owners', 'usergroups', 'access',
            'comment'
        ],
        'firmwarecatalog': [
            'name', 'manufacturer', 'model', 'component',
            'version', 'imagefile', 'updated',
            'owners', 'usergroups', 'access',
            'comment'
        ],
        # grouped like 'node' above: what the image is, then what it grabs, then the
        # files a node boots and unpacks, then who may touch it. owners/usergroups/
        # access are listed rather than left to the GOVERNED_TABLES append, so they
        # sit above the comment instead of after it.
        'osimage': [
            'name', 'path', 'kernelversion', 'distribution', 'osrelease', 'architecture', 'tag',
            'kerneloptions', 'kernelmodules',
            'grab_filesystems', 'grab_exclude',
            'kernelfile', 'initrdfile', 'imagefile', 'lastpacked',
            'owners', 'usergroups', 'access',
            'comment'
        ],
        'switch': [
            'name', 'vendor', 'ostype',
            'mgmt_interface', 'uplinkports', 'network',
            'ipaddress', 'ipaddress_ipv6', 'macaddress',
            'oid', 'read', 'rw',
            'netboot', 'default_url', 'bootfile', 'ztpformat', 'ztpconfig',
            'url_protocol', 'url_server', 'tftp_enable',
            'owners', 'usergroups', 'access',
            'comment'
        ],
        'otherdev': ['name', 'network', 'ipaddress', 'macaddress', 'owners', 'usergroups', 'access', 'comment'],
        'nodeinterface': [
            'interface', 'ipaddress', 'macaddress', 'network', 'mtu', 'options',
            'vlanid', 'vlan_parent',
            'bond_mode', 'bond_slaves'
        ],
        'switchinterface': ['interface', 'mgmt', 'ipaddress', 'ipaddress_ipv6', 'macaddress', 'network'],
        # 'interface' is what the daemon returns; 'interfacename' matched nothing, so the
        # interface's own name fell out of the append and rendered below network.
        'groupinterface': [
            'interface', 'network', 'mtu', 'options',
            'vlanid', 'vlan_parent', 'bond_mode', 'bond_slaves'
        ],
        'groupsecrets': ['Group', 'name', 'path', 'owner', 'mode', 'content'],
        'nodesecrets': ['Node', 'name', 'path', 'owner', 'mode', 'content'],
        'clustersecrets': ['name', 'path', 'owner', 'mode', 'content'],
        'profile': ['name', 'scope', 'service', 'action', 'files'],
        'profilefile': ['name', 'path', 'owner', 'mode', 'content'],
        'network': [
            'name', 'type', 'zone', 'non_authoritative', 'dhcp',
            'network', 'gateway', 'nameserver_ip', 'dhcp_range_begin', 'dhcp_range_end',
            'network_ipv6', 'gateway_ipv6', 'nameserver_ip_ipv6',
            'dhcp_range_begin_ipv6', 'dhcp_range_end_ipv6',
            'ntp_server', 'gateway_metric', 'routes',
            'dhcp_nodes_in_pool', 'dhcp_nodes_only', 'shared',
            'dhcp_relay', 'dhcp_link_subnet', 'dhcp_link_subnet_ipv6',
            'owners', 'usergroups', 'access',
            'comment'
        ],
        'osimagetag': [
            'osimage', 'name', 'kernelfile', 'initrdfile', 'imagefile', 'path', 'nodes', 'groups'
        ],
        'route': ['name', 'destination', 'gateway', 'metric', 'device',
                  'owners', 'usergroups', 'access', 'comment', 'assigned'],
        'user': [
            'name', 'username', 'source', 'external_id',
            'enabled', 'admin', 'delegate', 'password_set', 'usergroups',
            'createdby', 'created', 'lastlogin'
        ],
        'usergroup': ['name', 'comment', 'hardware', 'members']
    }
    response = list(static.get(table) or [])
    if table in GOVERNED_TABLES:
        response += [field for field in ACCESS_FIELDS if field not in response]
    return response


def divider(table=None):
    """
    This method returns when a divider after what field is desired for a table
    """
    response = False
    # the LAST field of each block in sortby() above. Both spellings of every one:
    # a field that deviates from its parent renders as '<name> *' (helper.py adds
    # the marker), and the rule is matched on what is rendered - so listing only
    # the bare name loses the divider exactly when a node overrides that field.
    node_blocks = ['info', 'osimagetag', 'cloud', 'unmanaged_bmc_users', 'service',
                   'profiles_digest', 'mounts', 'prescript', 'partscript',
                   'postscript', 'tpm_sha256', 'access']
    group_blocks = ['info', 'osimagetag', 'routes', 'unmanaged_bmc_users', 'bootmenu',
                    'profiles', 'mounts', 'prescript', 'partscript', 'postscript',
                    'provision_fallback', 'access']
    static = {
        # a cluster has no parent, so its fields never render with the ' *' marker
        'cluster': ['technical_contacts', 'mounts', 'ntp_server', 'createnode_macashost', 'user', 'access',
                    'debug'],
        'node': node_blocks + [f'{field} *' for field in node_blocks],
        'group': group_blocks + [f'{field} *' for field in group_blocks],
        # an osimage has no parent either, so bare names are enough
        'osimage': ['tag', 'kernelmodules', 'grab_exclude', 'lastpacked', 'access'],
        # the same three points spacer() grouped on, drawn as rules instead of air
        'network': ['dhcp', 'dhcp_range_end', 'dhcp_range_end_ipv6', 'routes',
                    'dhcp_nodes_only', 'dhcp_link_subnet_ipv6', 'access'],
        'switch': ['ostype', 'macaddress', 'rw', 'ztpconfig', 'tftp_enable', 'access'],
        'bmcsetup': ['unmanaged_bmc_users', 'cipher', 'access'],
        'redfishsetup': ['verify', 'accounts', 'access'],
        'biosconfig': ['biosversion', 'updated', 'grab_exclude', 'access'],
        'firmwarecatalog': ['component', 'updated', 'access'],
        'user': ['external_id', 'usergroups']
    }
    if table in static:
        response = list(static[table])
    return response


def spacer(table=None):
    """
    This method returns when an extra space to be added after what field is desired for a table
    """
    response = False
    static = {
        'network': ['prescript', 'partscript', 'postscript']
    }
    if table in static:
        response = list(static[table])
    return response
