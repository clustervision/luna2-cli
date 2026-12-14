#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# This code is part of the TrinityX software suite
# Copyright (C) 2026  ClusterVision Solutions b.v.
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
The archive ``luna osimage export`` writes and ``luna osimage import`` reads.

It is a plain tar of three members: the image record as JSON (``.config.dat``),
the name of the third member (``.osimage.dat``), and the image tree packed the
way the daemon packs an image. That is the format lexport writes, so archives
move between the two tools.

An archive comes from somewhere else and is read as root, so nothing it says is
trusted: the bundle is read with ``tarfile`` rather than a command, the member it
names never reaches a command line or becomes a path, and the tree is unpacked
with an argument list, never a shell.

Every function here either does its job or raises ``ArchiveError`` with one line
for the operator.
"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import time

__author__ = "ClusterVision Solutions b.v."
__copyright__ = "Copyright 2026, Luna2 Project [CLI]"
__license__ = "GPL"

TAR = '/usr/bin/tar'
LBZIP2 = '/usr/bin/lbzip2'
RECORD = '.config.dat'
POINTER = '.osimage.dat'
MOUNTS = '/proc/self/mounts'
# what the daemon adds to a record for display; none is a column of the image
DISPLAY_KEYS = ('assigned_tags', 'tag', 'lastpacked')
ARTEFACTS = ('imagefile', 'kernelfile', 'initrdfile')


class ArchiveError(Exception):
    """
    An archive or an image tree that cannot be used, said in one line.
    """


def _run(command: list[str], doing: str) -> None:
    for tool in (TAR, LBZIP2):
        if not os.path.exists(tool):
            raise ArchiveError(f'{tool} is needed and is not installed')
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, errors='replace', check=False)
    if result.returncode != 0:
        tail = '. '.join(result.stdout.strip().splitlines()[-5:])
        raise ArchiveError(f'{doing} failed with exit code {result.returncode}: {tail}')


def pack_tree(path: str, packed: str) -> None:
    """
    Packs the image tree at path into the file packed. The options are those of the
    daemon's own pack (plugins/osimage/operations/image/default.py), so an exported
    image holds what a packed one holds.
    """
    _run([TAR, '-C', path, '--one-file-system', '--xattrs', '--selinux', '--acls',
          '--ignore-failed-read', '--exclude=/proc/*', '--exclude=/dev/*', '--exclude=/sys/*',
          '--exclude=/tmp/*', f'--use-compress-program={LBZIP2}', '-c', '-f', packed, '.'],
         f'Packing {path}')


def unpack_tree(packed: str, path: str) -> None:
    """
    Unpacks a packed image tree into the directory path, with the extended
    attributes, ACLs and SELinux labels the pack stored.
    """
    _run([TAR, '-C', path, '--xattrs', '--xattrs-include=*', '--selinux', '--acls',
          f'--use-compress-program={LBZIP2}', '-x', '-f', packed],
         f'Unpacking into {path}')


def plain_record(record: dict) -> dict:
    """
    The record as the database holds it. The daemon marks an artefact that is not
    on its disk as !!name!!, which is for the eye and would be stored as the name.
    """
    plain = {key: value for key, value in record.items() if key not in DISPLAY_KEYS}
    for key in ARTEFACTS:
        value = plain.get(key)
        if isinstance(value, str) and len(value) > 4 and value.startswith('!!') and value.endswith('!!'):
            plain[key] = value[2:-2]
    return plain


def member_name(cluster: str, name: str) -> str:
    """
    The name the packed tree gets inside the archive, as lexport names it, and
    always one read_bundle accepts.
    """
    return f'{cluster}-{name}.tar.bz2'.replace('/', '_').lstrip('-')


def write_bundle(archive: str, record: dict, packed: str, member: str) -> None:
    """
    Writes the archive. It holds the image's own secrets, so it is never readable
    by others and never left half written under its final name.
    """
    partial = None
    try:
        handle, partial = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(archive)))
        with os.fdopen(handle, 'wb') as target:
            with tarfile.open(fileobj=target, mode='w', format=tarfile.GNU_FORMAT) as bundle:
                for name, content in ((RECORD, json.dumps(record)), (POINTER, member)):
                    info = tarfile.TarInfo(name)
                    info.size = len(content.encode())
                    info.mode = 0o600
                    info.mtime = int(time.time())
                    bundle.addfile(info, io.BytesIO(content.encode()))
                bundle.add(packed, arcname=member)
        os.replace(partial, archive)
    except (OSError, tarfile.TarError) as exp:
        if partial and os.path.exists(partial):
            os.unlink(partial)
        raise ArchiveError(f'{archive} not written: {exp}') from exp


def read_bundle(archive: str, workdir: str) -> tuple[dict, str]:
    """
    Reads an archive: returns the image record and the path, inside workdir, of
    the packed tree. The file gets a name of our own, whatever the archive calls it.
    """
    packed = os.path.join(workdir, 'image.tar.bz2')
    try:
        with tarfile.open(archive, mode='r:') as bundle:
            record = json.load(_member(bundle, RECORD))
            member = _member(bundle, POINTER).read().decode().strip()
            if not member or '/' in member or member.startswith('-') or member in (RECORD, POINTER):
                raise ArchiveError(f'not an exported osimage: it names its image {member!r}')
            with _member(bundle, member) as source, open(packed, 'wb') as target:
                shutil.copyfileobj(source, target)
    except (OSError, ValueError, tarfile.TarError) as exp:
        raise ArchiveError(f'not an exported osimage: {exp}') from exp
    # the name becomes part of a daemon route, and a route is chosen by its slashes
    name = record.get('name') if isinstance(record, dict) else None
    if not isinstance(name, str) or not name or re.search(r'[/?#%\\\x00-\x1f]', name):
        raise ArchiveError('not an exported osimage: it holds no usable image record')
    return record, packed


def _member(bundle: tarfile.TarFile, name: str):
    try:
        member = bundle.extractfile(name)
    except KeyError:
        member = None
    if member is None:
        raise ArchiveError(f'not an exported osimage: it has no file {name!r}')
    return member


def safe_image_path(path: str | None) -> str:
    """
    The path an image may be unpacked at, normalised. Never the root, a directory
    directly below it, a relative path or a mount point, whatever the caller forces.
    """
    if not path or not os.path.isabs(path):
        raise ArchiveError(f'Image path {path} is not an absolute path. Kindly give one with --path')
    path = os.path.normpath(path)
    if len(path.strip('/').split('/')) < 2:
        raise ArchiveError(f'Image path {path} is too close to the root of the file system')
    if os.path.ismount(path):
        raise ArchiveError(f'Image path {path} is a mount point')
    return path


def mounts_below(path: str) -> list[str]:
    """
    Every mount point at or below path. A tree is only given up for removal when
    this is empty: an image that was worked in can still hold a bind of the
    controller's own /dev, /proc or /sys, and removing the tree would remove what
    is behind it.
    """
    path = os.path.realpath(path)
    found = []
    with open(MOUNTS, 'r', encoding='utf-8', errors='replace') as mounts:
        for line in mounts:
            fields = line.split()
            if len(fields) < 2:
                continue
            # the kernel writes a space in a mount point as \040
            target = re.sub(r'\\([0-7]{3})', lambda octal: chr(int(octal.group(1), 8)), fields[1])
            if target == path or target.startswith(f'{path}/'):
                found.append(target)
    return found
