#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# This code is part of the TrinityX software suite
# Copyright (C) 2026  ClusterVision Solutions b.v.

"""
The archive of luna osimage export and import, without a daemon.

An archive is read as root and comes from somewhere else, so most of what is
pinned here is what an archive must not be able to do: name a file outside the
working directory, put an option or a shell word on a command line, or pick the
daemon route its record is sent to. The rest is that an image comes back as it
went in, and that archives still move between luna and lexport.
"""

import io
import json
import os
import shutil
import stat
import subprocess
import tarfile

import pytest

from luna.utils import imagearchive
from luna.utils.imagearchive import ArchiveError

RECORD = {'name': 'compute', 'path': '/trinity/images/compute', 'kernelversion': '5.14.0'}


@pytest.fixture
def tools(monkeypatch):
    """
    The real tar, and lbzip2 or the bzip2 it is a drop-in for where a workstation lacks it.
    """
    tar = shutil.which('tar')
    compressor = shutil.which('lbzip2') or shutil.which('bzip2')
    if not tar or not compressor:
        pytest.skip('needs tar and lbzip2 or bzip2')
    monkeypatch.setattr(imagearchive, 'TAR', tar)
    monkeypatch.setattr(imagearchive, 'LBZIP2', compressor)
    return tar


@pytest.fixture
def tree(tmp_path):
    """
    A small image tree: a file with a mode worth keeping, a hard link, a directory.
    """
    root = tmp_path / 'tree'
    (root / 'etc').mkdir(parents=True)
    root.chmod(0o755)
    (root / 'etc' / 'shadow').write_text('root:secret\n')
    (root / 'etc' / 'shadow').chmod(0o640)
    os.link(root / 'etc' / 'shadow', root / 'etc' / 'shadow-')
    return root


def _packed_tree(tools, tree, tmp_path):
    packed = tmp_path / 'packed.tar.bz2'
    imagearchive.pack_tree(str(tree), str(packed))
    return packed


def _bundle(path, pointer=b'inner.tar.bz2', record=json.dumps(RECORD).encode(), members=(('inner.tar.bz2', b'packed image'),)):
    """
    A bundle written member by member, so that a test can write a wrong one.
    """
    with tarfile.open(path, 'w') as bundle:
        for name, content in (('.config.dat', record), ('.osimage.dat', pointer), *members):
            if content is None:
                continue
            info = tarfile.TarInfo(name)
            info.size = len(content)
            bundle.addfile(info, io.BytesIO(content))
    return str(path)


# --- an image comes back as it went in ---------------------------------------

def test_a_tree_survives_the_round_trip_with_its_modes_links_and_attributes(tools, tree, tmp_path):
    try:
        os.setxattr(tree / 'etc' / 'shadow', 'user.trinity', b'kept')
    except OSError:
        pytest.skip('this file system stores no user attributes')
    os.umask(0o022)
    archive = tmp_path / 'compute.tar'
    imagearchive.write_bundle(str(archive), RECORD, str(_packed_tree(tools, tree, tmp_path)), 'c-compute.tar.bz2')
    work, target = tmp_path / 'work', tmp_path / 'unpacked'
    work.mkdir()
    target.mkdir(mode=0o700)
    record, packed = imagearchive.read_bundle(str(archive), str(work))
    imagearchive.unpack_tree(packed, str(target))
    assert record == RECORD
    shadow = target / 'etc' / 'shadow'
    assert shadow.read_text() == 'root:secret\n'
    assert stat.S_IMODE(shadow.stat().st_mode) == 0o640
    assert shadow.stat().st_ino == (target / 'etc' / 'shadow-').stat().st_ino, 'the hard link is one file again'
    assert stat.S_IMODE(target.stat().st_mode) == 0o755, 'the root of the image has its own mode back'
    assert 'user.trinity' in os.listxattr(shadow), 'what the pack stored, the unpack restores'
    assert os.getxattr(shadow, 'user.trinity') == b'kept'


def test_the_archive_is_for_its_owner_only_and_never_half_written(tmp_path):
    packed = tmp_path / 'packed'
    packed.write_bytes(b'packed image')
    out = tmp_path / 'out'
    out.mkdir()
    os.umask(0o022)
    imagearchive.write_bundle(str(out / 'compute.tar'), RECORD, str(packed), 'c-compute.tar.bz2')
    assert os.listdir(out) == ['compute.tar']
    assert stat.S_IMODE((out / 'compute.tar').stat().st_mode) == 0o600, 'it holds the shadow file of the image'
    with pytest.raises(ArchiveError):
        imagearchive.write_bundle(str(out / 'second.tar'), RECORD, str(tmp_path / 'not-there'), 'c-compute.tar.bz2')
    assert os.listdir(out) == ['compute.tar'], 'a failed write leaves nothing under either name'


# --- archives move between luna and lexport ----------------------------------

def test_an_archive_written_the_way_lexport_writes_it_is_read(tools, tmp_path):
    made = tmp_path / 'made'
    made.mkdir()
    (made / '.config.dat').write_text(json.dumps(RECORD))
    (made / '.osimage.dat').write_text('mycluster-compute.tar.bz2')
    (made / 'mycluster-compute.tar.bz2').write_bytes(b'packed image')
    archive = tmp_path / 'lexport.tar'
    subprocess.run([tools, '-C', f'{made}/', '-cf', str(archive), '.config.dat', '.osimage.dat',
                    'mycluster-compute.tar.bz2'], check=True)
    work = tmp_path / 'work'
    work.mkdir()
    record, packed = imagearchive.read_bundle(str(archive), str(work))
    assert record == RECORD
    with open(packed, 'rb') as handle:
        assert handle.read() == b'packed image'


def test_an_archive_luna_writes_is_read_the_way_lexport_reads_it(tools, tmp_path):
    packed = tmp_path / 'packed'
    packed.write_bytes(b'packed image')
    archive = tmp_path / 'luna.tar'
    imagearchive.write_bundle(str(archive), RECORD, str(packed), 'mycluster-compute.tar.bz2')
    out = tmp_path / 'out'
    out.mkdir()
    subprocess.run([tools, '-C', str(out), '-xf', str(archive), '.config.dat', '.osimage.dat'], check=True)
    assert json.loads((out / '.config.dat').read_text()) == RECORD
    member = (out / '.osimage.dat').read_text()
    subprocess.run([tools, '-C', str(out), '-xf', str(archive), member], check=True)
    assert (out / member).read_bytes() == b'packed image'


# --- what an archive must not be able to do ----------------------------------

@pytest.mark.parametrize('pointer', [b'not-in-the-archive.tar.bz2', b'sub/inner.tar.bz2', b'../inner.tar.bz2',
                                     b'/etc/shadow', b'--to-command=touch owned', b'-T', b'', b'.config.dat',
                                     b'.osimage.dat', b'\xff\xfe'])
def test_an_archive_that_names_its_image_badly_is_refused_and_nothing_runs(tmp_path, monkeypatch, pointer):
    """
    lexport hands this name to tar, where a name that starts with a dash is an option
    and --to-command runs a program. Here it is looked up in the archive and nowhere else.
    """
    monkeypatch.setattr(imagearchive.subprocess, 'run',
                        lambda *argv, **kwargs: pytest.fail(f'a command was run: {argv}'))
    monkeypatch.chdir(tmp_path)
    members = (('inner.tar.bz2', b'packed image'), ('sub/inner.tar.bz2', b'packed image'),
               ('--to-command=touch owned', b'packed image'), ('-T', b'packed image'))
    archive = _bundle(tmp_path / 'hostile.tar', pointer=pointer, members=members)
    work = tmp_path / 'work'
    work.mkdir()
    with pytest.raises(ArchiveError):
        imagearchive.read_bundle(archive, str(work))
    assert os.listdir(work) == [], 'nothing was taken out of it'
    assert sorted(os.listdir(tmp_path)) == ['hostile.tar', 'work']


@pytest.mark.parametrize('name', ['compute/_delete', '../compute', 'compute?x=1', 'compute#', 'compute%2f_delete',
                                  'compute\n', '', None, 7])
def test_a_record_whose_name_would_pick_another_daemon_route_is_refused(tmp_path, name):
    """
    The name ends up in config/osimage/<name>, and config/osimage/<name>/_delete is a route too.
    """
    archive = _bundle(tmp_path / 'hostile.tar', record=json.dumps({**RECORD, 'name': name}).encode())
    work = tmp_path / 'work'
    work.mkdir()
    with pytest.raises(ArchiveError):
        imagearchive.read_bundle(archive, str(work))


@pytest.mark.parametrize('record', [None, b'', b'{"name": ', b'["compute"]', b'\xff\xfe'])
def test_an_archive_without_a_usable_record_is_refused(tmp_path, record):
    archive = _bundle(tmp_path / 'broken.tar', record=record)
    work = tmp_path / 'work'
    work.mkdir()
    with pytest.raises(ArchiveError):
        imagearchive.read_bundle(archive, str(work))


@pytest.mark.parametrize('content', [b'', b'this is not a tar file at all' * 100])
def test_a_file_that_is_no_archive_is_refused(tmp_path, content):
    (tmp_path / 'broken.tar').write_bytes(content)
    with pytest.raises(ArchiveError):
        imagearchive.read_bundle(str(tmp_path / 'broken.tar'), str(tmp_path))
    with pytest.raises(ArchiveError):
        imagearchive.read_bundle(str(tmp_path / 'not-there.tar'), str(tmp_path))


@pytest.mark.parametrize('dirname', ['a; touch owned; b', '$(touch owned)', '`touch owned`', 'a && touch owned',
                                     'a | touch owned', '-C'])
def test_a_path_with_shell_words_in_it_is_one_argument_and_nothing_more(tools, tree, tmp_path, monkeypatch, dirname):
    """
    lexport unpacks with a shell line that has the image path in it.
    """
    packed = _packed_tree(tools, tree, tmp_path)
    place = tmp_path / 'place'
    target = place / 'images' / dirname
    target.mkdir(parents=True)
    monkeypatch.chdir(place)
    imagearchive.unpack_tree(str(packed), str(target))
    assert os.listdir(place) == ['images'] and os.listdir(place / 'images') == [dirname], 'no word of it was run'
    assert os.path.isfile(target / 'etc' / 'shadow'), 'and the image is in the directory named'


def test_a_tree_that_cannot_be_unpacked_says_so(tools, tmp_path):
    (tmp_path / 'broken.tar.bz2').write_bytes(b'this is not a packed image')
    (tmp_path / 'target').mkdir()
    with pytest.raises(ArchiveError) as refusal:
        imagearchive.unpack_tree(str(tmp_path / 'broken.tar.bz2'), str(tmp_path / 'target'))
    assert 'exit code' in str(refusal.value)


# --- where an image may be unpacked, and what may be removed -----------------

@pytest.mark.parametrize('path', ['/', '//', '/trinity', '/trinity/', '/trinity/images/..', '/trinity/../etc',
                                  'trinity/images/compute', './compute', '', None, '!!undefined!!'])
def test_a_path_at_the_root_or_relative_to_nothing_is_never_an_image_path(path):
    with pytest.raises(ArchiveError):
        imagearchive.safe_image_path(path)


def test_a_mount_point_is_never_an_image_path(monkeypatch):
    monkeypatch.setattr(imagearchive.os.path, 'ismount', lambda path: path == '/trinity/images/compute')
    with pytest.raises(ArchiveError):
        imagearchive.safe_image_path('/trinity/images/compute/')
    assert imagearchive.safe_image_path('/trinity/images//other/') == '/trinity/images/other'


@pytest.fixture
def mounts(tmp_path, monkeypatch):
    def write(*targets):
        table = tmp_path / 'mounts'
        table.write_text(''.join(f'proc {target} proc rw 0 0\n' for target in ('/proc', *targets)))
        monkeypatch.setattr(imagearchive, 'MOUNTS', str(table))
    write()
    return write


def test_a_mount_at_or_below_a_tree_is_found_and_a_neighbour_is_not(tmp_path, mounts):
    tree = tmp_path / 'my image'
    tree.mkdir()
    escaped = str(tree).replace(' ', '\\040')
    mounts(f'{escaped}/proc', f'{escaped}2/proc', escaped, f'{escaped}/a/b')
    assert imagearchive.mounts_below(str(tree)) == [f'{tree}/proc', str(tree), f'{tree}/a/b']
    mounts(f'{escaped}2/proc')
    assert imagearchive.mounts_below(str(tree)) == []


# --- the record --------------------------------------------------------------

def test_the_record_is_stored_as_the_database_holds_it():
    shown = {'name': 'compute', 'imagefile': '!!compute-1.tar.bz2!!', 'kernelfile': 'compute-1-vmlinuz',
             'initrdfile': '!!compute-1-initramfs!!', 'comment': '!!important!!', 'tag': 'default',
             'assigned_tags': 'a,b', 'owners': 'rootus'}
    assert imagearchive.plain_record(shown) == {
        'name': 'compute', 'imagefile': 'compute-1.tar.bz2', 'kernelfile': 'compute-1-vmlinuz',
        'initrdfile': 'compute-1-initramfs', 'comment': '!!important!!', 'owners': 'rootus'}
    assert shown['imagefile'] == '!!compute-1.tar.bz2!!', 'the answer of the daemon is left as it was'


@pytest.mark.parametrize('cluster, expected', [('mycluster', 'mycluster-compute.tar.bz2'),
                                               ('-odd', 'odd-compute.tar.bz2'), ('a/b', 'a_b-compute.tar.bz2')])
def test_the_name_given_to_the_packed_tree_is_one_the_reader_accepts(tmp_path, cluster, expected):
    member = imagearchive.member_name(cluster, 'compute')
    assert member == expected
    packed = tmp_path / 'packed'
    packed.write_bytes(b'packed image')
    imagearchive.write_bundle(str(tmp_path / 'a.tar'), RECORD, str(packed), member)
    (tmp_path / 'work').mkdir()
    assert imagearchive.read_bundle(str(tmp_path / 'a.tar'), str(tmp_path / 'work'))[0] == RECORD
