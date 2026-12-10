#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# This code is part of the TrinityX software suite
# Copyright (C) 2026  ClusterVision Solutions b.v.

"""
luna osimage export and luna osimage import, against a daemon that only records.

A forced import replaces an image, so what is pinned here is the order of things:
nothing is touched before the archive is read, the files are unpacked beside the
image, the daemon is asked to delete the old image, the new files take the free
path, and only then is the image created. A refusal up to the delete leaves the
files and the settings as they were, and nothing behind in the working directory.
The old files are the daemon's to remove; the command never removes them.
"""

import io
import json
import logging
import os
import re
import shutil
import stat
import tarfile
import types

import pytest

import luna.utils.log as luna_log
from luna.utils import imagearchive

STORED = {'name': 'compute', 'kernelversion': '5.14.0', 'kernelfile': 'compute-1-vmlinuz',
          'initrdfile': 'compute-1-initramfs', 'imagefile': 'compute-1.tar.bz2', 'comment': None,
          'owners': 'rootus', 'usergroups': '', 'access': 'rwxrwxr--'}


@pytest.fixture(autouse=True)
def _stub_logger():
    """
    The real logger opens a root-only log file; the modules only want a logger to exist.
    """
    previous = luna_log.Log._Log__logger  # noqa: SLF001 - name-mangled by design
    luna_log.Log._Log__logger = logging.getLogger('luna2-cli-tests')  # noqa: SLF001
    yield
    luna_log.Log._Log__logger = previous  # noqa: SLF001


def _answer(code, body=None):
    content = json.dumps(body).encode()
    return types.SimpleNamespace(status_code=code, content=content, json=lambda: json.loads(content))


@pytest.fixture
def controller(tmp_path, monkeypatch):
    """
    Root on a controller with one image, compute, a daemon that records every call,
    the real tar, and a mount table of our own.
    """
    import luna.osimage as osimage
    import luna.utils.helper as helper
    tar = shutil.which('tar')
    compressor = shutil.which('lbzip2') or shutil.which('bzip2')
    if not tar or not compressor:
        pytest.skip('needs tar and lbzip2 or bzip2')
    monkeypatch.setattr(imagearchive, 'TAR', tar)
    monkeypatch.setattr(imagearchive, 'LBZIP2', compressor)
    mounts = tmp_path / 'mounts'
    mounts.write_text('proc /proc proc rw 0 0\n')
    monkeypatch.setattr(imagearchive, 'MOUNTS', str(mounts))
    images, work, out = tmp_path / 'images', tmp_path / 'work', tmp_path / 'out'
    for directory in (images / 'compute' / 'etc', work, out):
        directory.mkdir(parents=True)
    (images / 'compute' / 'etc' / 'release').write_text('the image as it is\n')
    monkeypatch.chdir(out)
    monkeypatch.setattr(os, 'geteuid', lambda: 0)
    fake = types.SimpleNamespace(calls=[], images=images, work=work, out=out, mounts=mounts,
                                 whoami=_answer(200, {'user': 'luna', 'id': 0}),
                                 records={'compute': {**STORED, 'path': str(images / 'compute'), 'tag': 'default',
                                                      'assigned_tags': 'a,b'}},
                                 posted=_answer(201, {'message': 'OS Image created'}))

    class Rest():
        def get_raw(self, route=None, uri=None, noexit=False, timeout=None, log_body=True):
            fake.calls.append(('get', route))
            if route == 'whoami':
                return fake.whoami
            if route == 'config/cluster':
                return _answer(200, {'config': {'cluster': {'name': 'mycluster'}}})
            name = route.split('/')[-1]
            if name in fake.records:
                return _answer(200, {'config': {'osimage': {name: fake.records[name]}}})
            return _answer(404, {'message': f'No {name} is available'})

        def post_raw(self, route=None, payload=None, timeout=None):
            fake.calls.append(('post', route, payload))
            return fake.posted

        def get_delete(self, table=None, name=None):
            fake.calls.append(('delete', f'config/{table}/{name}/_delete'))
            return fake.delete(name)

    def delete(name):
        """
        The daemon's delete: the record goes, and the tree is renamed aside for its housekeeper.
        """
        tree = fake.records.pop(name)['path']
        os.rename(tree, images / f'.{name}.removing')
        return _answer(204, {})

    fake.delete = delete
    monkeypatch.setattr(osimage, 'Rest', Rest)
    monkeypatch.setattr(helper, 'Rest', Rest)

    def run(action, **given):
        args = {'action': action, 'name': None, 'archive': None, 'force': None, 'path': None,
                'tmpdir': str(work), 'verbose': None, **{key: value and str(value) for key, value in given.items()}}
        return osimage.OSImage(args=args)

    fake.run = run
    fake.posts = lambda: [call for call in fake.calls if call[0] == 'post']
    return fake


@pytest.fixture
def archive(controller):
    """
    An export of compute, taken before the test changes anything.
    """
    controller.run('export', name='compute', archive=controller.out / 'compute.tar')
    controller.calls.clear()
    return controller.out / 'compute.tar'


def _members(archive):
    with tarfile.open(archive) as bundle:
        return bundle.getnames(), json.load(bundle.extractfile('.config.dat'))


def _rewritten(archive, record=None, packed=None):
    """
    The same archive with another record or another packed tree in it.
    """
    with tarfile.open(archive) as bundle:
        members = {name: bundle.extractfile(name).read() for name in bundle.getnames()}
    inner = members['.osimage.dat'].decode()
    if record is not None:
        members['.config.dat'] = json.dumps(record).encode()
    if packed is not None:
        members[inner] = packed
    with tarfile.open(archive, 'w') as bundle:
        for name, content in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(content)
            bundle.addfile(info, io.BytesIO(content))
    return archive


def _tree(path):
    return sorted(os.path.relpath(os.path.join(place, name), path)
                  for place, _, names in os.walk(path) for name in names)


# --- who may run it ----------------------------------------------------------

@pytest.mark.parametrize('action', ['export', 'import'])
def test_anyone_but_root_is_refused_before_the_daemon_is_asked_anything(controller, monkeypatch, capsys, action):
    """
    As anyone else tar packs what it can read and reports success on the rest.
    """
    monkeypatch.setattr(os, 'geteuid', lambda: 1000)
    with pytest.raises(SystemExit) as stop:
        controller.run(action, name='compute', archive=controller.out / 'compute.tar')
    assert stop.value.code == 1
    assert controller.calls == []
    assert os.listdir(controller.out) == [] and os.listdir(controller.work) == []
    assert 'root' in capsys.readouterr().err


@pytest.mark.parametrize('action', ['export', 'import'])
def test_root_logged_in_as_a_person_is_refused_before_any_other_call(controller, capsys, action):
    controller.whoami = _answer(200, {'user': 'alice', 'id': 7, 'admin': True})
    with pytest.raises(SystemExit) as stop:
        controller.run(action, name='compute', archive=controller.out / 'compute.tar')
    assert stop.value.code == 1
    assert controller.calls == [('get', 'whoami')]
    assert os.listdir(controller.out) == [] and os.listdir(controller.work) == []
    assert 'luna access logout' in capsys.readouterr().err


def test_a_working_directory_that_is_not_there_is_refused(controller, capsys):
    with pytest.raises(SystemExit) as stop:
        controller.run('export', name='compute', tmpdir=controller.work / 'not-there')
    assert stop.value.code == 1
    assert '--tmp' in capsys.readouterr().err and os.listdir(controller.out) == []


# --- export ------------------------------------------------------------------

def test_an_export_holds_the_record_as_stored_and_the_tree_and_leaves_no_working_files(controller, capsys):
    controller.records['compute']['imagefile'] = '!!compute-1.tar.bz2!!'
    os.umask(0o022)
    controller.run('export', name='compute', archive=controller.out / 'compute')
    assert os.listdir(controller.out) == ['compute'], 'the name is used as it was given'
    assert stat.S_IMODE((controller.out / 'compute').stat().st_mode) == 0o600
    names, record = _members(controller.out / 'compute')
    assert names == ['.config.dat', '.osimage.dat', 'mycluster-compute.tar.bz2']
    assert record == {**STORED, 'path': str(controller.images / 'compute')}, (
        'no display keys, and the artefact under its own name')
    assert os.listdir(controller.work) == [], 'the working directory is empty again'
    assert controller.posts() == []
    assert 'exported' in capsys.readouterr().out


def test_an_export_without_a_file_name_is_named_after_cluster_image_and_time(controller, monkeypatch):
    import luna.osimage as osimage
    monkeypatch.setattr(osimage, 'time', lambda: 1800000000.7)
    controller.run('export', name='compute')
    assert os.listdir(controller.out) == ['mycluster-compute-1800000000.tar']


def test_an_existing_archive_is_kept_unless_force_is_given_and_nothing_is_packed(controller, monkeypatch, capsys):
    target = controller.out / 'compute.tar'
    target.write_text('the previous export')
    packing = imagearchive.pack_tree
    monkeypatch.setattr(imagearchive, 'pack_tree', lambda *argv: pytest.fail('packed before the refusal'))
    with pytest.raises(SystemExit) as stop:
        controller.run('export', name='compute', archive=target)
    assert stop.value.code == 1
    assert target.read_text() == 'the previous export' and 'already exists' in capsys.readouterr().err
    monkeypatch.setattr(imagearchive, 'pack_tree', packing)
    controller.run('export', name='compute', archive=target, force=True)
    assert _members(target)[1]['name'] == 'compute'


@pytest.mark.parametrize('path', ['!!undefined!!', 'compute', '', None, '/not/there/at/all'])
def test_an_image_without_files_on_this_controller_is_refused_before_tar_runs(controller, monkeypatch, capsys, path):
    """
    The daemon shows a path it cannot work out as !!undefined!!, and a relative one is
    relative to a directory only the daemon knows.
    """
    controller.records['compute']['path'] = path
    monkeypatch.setattr(imagearchive, 'pack_tree', lambda *argv: pytest.fail('tar was run'))
    with pytest.raises(SystemExit) as stop:
        controller.run('export', name='compute', archive=controller.out / 'compute.tar')
    assert stop.value.code == 1
    assert os.listdir(controller.out) == [] and os.listdir(controller.work) == []
    assert 'not exported' in capsys.readouterr().err


def test_a_failed_pack_fails_the_export_and_leaves_nothing_behind(controller, monkeypatch, capsys):
    monkeypatch.setattr(imagearchive, 'LBZIP2', shutil.which('false'))
    with pytest.raises(SystemExit) as stop:
        controller.run('export', name='compute', archive=controller.out / 'compute.tar')
    assert stop.value.code == 1
    assert os.listdir(controller.out) == [] and os.listdir(controller.work) == []
    assert 'exit code' in capsys.readouterr().err


def test_an_image_the_daemon_does_not_know_is_not_exported(controller, capsys):
    with pytest.raises(SystemExit) as stop:
        controller.run('export', name='nosuch', archive=controller.out / 'nosuch.tar')
    assert stop.value.code == 1
    assert 'No nosuch is available' in capsys.readouterr().err and os.listdir(controller.out) == []


# --- import ------------------------------------------------------------------

def test_an_import_under_a_new_name_creates_the_image_beside_the_old_one(controller, archive, capsys):
    target = controller.images / 'copy'
    controller.run('import', archive=archive, name='copy', path=target)
    assert _tree(target) == ['etc/release'] and (target / 'etc' / 'release').read_text() == 'the image as it is\n'
    assert controller.calls[:2] == [('get', 'whoami'), ('get', 'config/osimage/copy')], (
        'the daemon is asked about the name the image will have, not the one in the archive')
    assert controller.posts() == [('post', 'config/osimage/copy',
                                   {'config': {'osimage': {'copy': {**STORED, 'name': 'copy', 'path': str(target)}}}})], (
        'the record of the archive under its new name and path, and not one key more')
    assert sorted(os.listdir(controller.images)) == ['compute', 'copy'], 'nothing is left beside the images'
    assert os.listdir(controller.work) == []
    assert 'luna osimage pack copy' in capsys.readouterr().out


@pytest.mark.parametrize('code', [201, 204])
def test_a_forced_import_unpacks_then_deletes_then_moves_then_creates(controller, archive, monkeypatch, code):
    """
    Settings and files both come from the archive, and each step waits for the one before it.
    """
    import luna.osimage as osimage
    compute = controller.images / 'compute'
    (compute / 'etc' / 'release').write_text('changed after the export\n')
    (compute / 'added-later').write_text('x')
    controller.posted = _answer(code, {'message': 'OS Image compute created'})
    seen = {}
    unpack, delete, post = imagearchive.unpack_tree, controller.delete, osimage.Rest.post_raw

    def unpack_and_note(packed, path):
        unpack(packed, path)
        controller.calls.append(('unpack', os.path.dirname(path)))

    def delete_and_note(name):
        staged = [entry for entry in os.listdir(controller.images) if entry.startswith('.compute.import-')]
        seen['delete'] = (_tree(compute), [_tree(controller.images / entry) for entry in staged])
        return delete(name)

    def post_and_note(rest, route=None, payload=None, timeout=None):
        seen['create'] = (compute / 'etc' / 'release').read_text()
        return post(rest, route, payload, timeout)

    monkeypatch.setattr(imagearchive, 'unpack_tree', unpack_and_note)
    monkeypatch.setattr(osimage.Rest, 'post_raw', post_and_note)
    controller.delete = delete_and_note
    controller.run('import', archive=archive, force=True)
    assert [call[:2] for call in controller.calls] == [
        ('get', 'whoami'), ('get', 'config/osimage/compute'), ('unpack', str(controller.images)),
        ('delete', 'config/osimage/compute/_delete'), ('post', 'config/osimage/compute')]
    assert seen['delete'] == (['added-later', 'etc/release'], [['etc/release']]), (
        'unpacked beside the image before the delete, the image untouched')
    assert seen['create'] == 'the image as it is\n', 'the new files are in place before the record is created'
    assert controller.posts()[0][2] == {'config': {'osimage': {'compute': {**STORED, 'path': str(compute)}}}}
    assert _tree(compute) == ['etc/release']
    assert sorted(os.listdir(controller.images)) == ['.compute.removing', 'compute'] and os.listdir(controller.work) == []
    assert _tree(controller.images / '.compute.removing') == ['added-later', 'etc/release'], 'the old files are the daemon\'s'


def test_a_delete_the_daemon_refuses_changes_nothing(controller, archive, capsys):
    """
    The daemon refuses to delete an image that nodes or groups use; by then only the unpacked copy exists.
    """
    compute = controller.images / 'compute'
    (compute / 'etc' / 'release').write_text('changed after the export\n')
    controller.delete = lambda name: _answer(400, {'message': 'Invalid request: osimage compute currently in use by node001 ...'})
    with pytest.raises(SystemExit) as stop:
        controller.run('import', archive=archive, force=True)
    assert stop.value.code == 1
    assert [call[0] for call in controller.calls].count('delete') == 1 and controller.posts() == []
    assert (compute / 'etc' / 'release').read_text() == 'changed after the export\n'
    assert os.listdir(controller.images) == ['compute'] and os.listdir(controller.work) == []
    error = capsys.readouterr().err.strip().splitlines()
    assert len(error) == 1 and 'in use by node001' in error[0] and 'deleted' not in error[0]


def test_a_path_the_delete_did_not_free_is_neither_removed_nor_written_into(controller, archive, capsys):
    """
    Before the daemon has moved the old tree out of the way, the path is not the command's to take.
    """
    compute = controller.images / 'compute'
    (compute / 'etc' / 'release').write_text('changed after the export\n')
    controller.delete = lambda name: controller.records.pop(name) and _answer(204, {})
    with pytest.raises(SystemExit) as stop:
        controller.run('import', archive=archive, force=True)
    assert stop.value.code == 1
    assert controller.posts() == []
    assert (compute / 'etc' / 'release').read_text() == 'changed after the export\n'
    assert _tree(controller.images) == ['compute/etc/release'] and os.listdir(controller.work) == []
    error = capsys.readouterr().err.strip().splitlines()
    assert len(error) == 1 and f'Image path {compute} is still in use' in error[0]
    assert 'OSImage compute is deleted and nothing else was changed' in error[0]


@pytest.mark.parametrize('given', [{'path': 'other'}, {'name': 'copy', 'path': 'compute'}])
def test_a_forced_import_never_takes_a_path_the_delete_does_not_free(controller, archive, monkeypatch, capsys, given):
    """
    Only the path of the image --force deletes is freed; another tree stays where it is.
    """
    (controller.images / 'other' / 'etc').mkdir(parents=True)
    (controller.images / 'other' / 'etc' / 'release').write_text('another tree\n')
    monkeypatch.setattr(imagearchive, 'unpack_tree', lambda *argv: pytest.fail('unpacked'))
    with pytest.raises(SystemExit) as stop:
        controller.run('import', archive=archive, force=True, name=given.get('name'), path=controller.images / given['path'])
    assert stop.value.code == 1
    assert [call for call in controller.calls if call[0] in ('delete', 'post')] == []
    assert _tree(controller.images) == ['compute/etc/release', 'other/etc/release']
    assert 'already exists' in capsys.readouterr().err


def test_a_forced_import_to_a_new_path_leaves_the_old_tree_to_the_daemon(controller, archive):
    compute, moved = controller.images / 'compute', controller.images / 'moved'
    controller.delete = lambda name: controller.records.pop(name) and _answer(204, {})
    controller.run('import', archive=archive, force=True, path=moved)
    assert [call[:2] for call in controller.calls][2:] == [('delete', 'config/osimage/compute/_delete'),
                                                          ('post', 'config/osimage/compute')]
    assert controller.posts()[0][2]['config']['osimage']['compute']['path'] == str(moved)
    assert _tree(moved) == ['etc/release'] and _tree(compute) == ['etc/release']


def test_the_command_never_removes_the_files_of_an_image(controller, archive, monkeypatch):
    """
    Removing an image tree is the daemon's: it refuses an image in use, and its housekeeper does it.
    """
    (controller.images / 'compute' / 'only-in-the-old-files').write_text('x')
    removed = []
    rmtree, remove, unlink = shutil.rmtree, os.remove, os.unlink

    def holds_old_files(target):
        target = os.fspath(target)
        return os.path.basename(target) == 'only-in-the-old-files' or (
            os.path.isdir(target) and any('only-in-the-old-files' in names for _, _, names in os.walk(target)))

    def spy(real):
        def removing(target, *argv, **kwargs):
            if holds_old_files(target):
                removed.append((real.__name__, os.fspath(target)))
            return real(target, *argv, **kwargs)
        return removing

    monkeypatch.setattr(shutil, 'rmtree', spy(rmtree))
    monkeypatch.setattr(os, 'remove', spy(remove))
    monkeypatch.setattr(os, 'unlink', spy(unlink))
    controller.run('import', archive=archive, force=True)
    assert removed == []
    assert (controller.images / '.compute.removing' / 'only-in-the-old-files').exists()


def test_no_command_removes_an_image_tree_by_itself():
    """
    Only the command's own working directory and its own unpacked copy are ever removed.
    """
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for place in ('luna/osimage.py', 'luna/utils/imagearchive.py'):
        with open(os.path.join(root, place), 'r', encoding='utf-8') as handle:
            source = handle.read()
        assert set(re.findall(r'rmtree\(([^,)]*)', source)) <= {'workdir', 'leftover'}, place
        assert 'rm -rf' not in source and "'rm'" not in source and 'remove_tree' not in source, place


@pytest.mark.parametrize('given', [{}, {'name': 'copy'}, {'path': 'elsewhere'}])
def test_an_image_or_a_path_that_exists_is_kept_unless_force_is_given(controller, archive, capsys, given):
    """
    The name alone, the path alone, and both.
    """
    if 'path' in given:
        given = {'path': controller.images / 'elsewhere'}
    with pytest.raises(SystemExit) as stop:
        controller.run('import', archive=archive, **given)
    assert stop.value.code == 1
    assert controller.posts() == []
    assert _tree(controller.images) == ['compute/etc/release'] and os.listdir(controller.work) == []
    assert 'already exists' in capsys.readouterr().err


def test_a_record_the_daemon_refuses_after_the_delete_says_where_the_files_are(controller, archive, capsys):
    compute = controller.images / 'compute'
    controller.posted = _answer(400, {'message': 'Invalid request: Columns are incorrect'})
    with pytest.raises(SystemExit) as stop:
        controller.run('import', archive=archive, force=True)
    assert stop.value.code == 1
    error = capsys.readouterr().err.strip().splitlines()
    assert len(error) == 1 and 'Columns are incorrect' in error[0]
    assert f'The files of the archive are at {compute}, without an OSImage' in error[0]
    assert _tree(compute) == ['etc/release'] and os.listdir(controller.work) == []


def test_a_create_the_daemon_never_confirms_still_says_where_the_files_are(controller, archive, capsys, monkeypatch):
    """
    Rest ends the command itself on a timeout, a lost connection or a daemon error. By then
    the files are in place, and whether the OSImage exists is not known.
    """
    import luna.osimage as osimage
    compute = controller.images / 'compute'

    def leaves(self, route=None, payload=None, timeout=None):
        osimage.Message().error_exit(f'Request Timeout while https://controller:7050/{route}')

    monkeypatch.setattr(osimage.Rest, 'post_raw', leaves)
    with pytest.raises(SystemExit) as stop:
        controller.run('import', archive=archive, force=True)
    error = capsys.readouterr().err.strip().splitlines()
    assert _tree(compute) == ['etc/release'] and os.listdir(controller.work) == []
    assert f'The files of the archive are at {compute}. Kindly check with luna osimage show compute' in error[-1]
    assert error[0].startswith('Request Timeout while') and len(error) == 2 and stop.value.code == 1


def test_a_tree_that_does_not_unpack_is_never_offered_to_the_daemon(controller, archive, capsys):
    compute = controller.images / 'compute'
    _rewritten(archive, packed=b'this is not a packed image')
    with pytest.raises(SystemExit) as stop:
        controller.run('import', archive=archive, force=True)
    assert stop.value.code == 1
    assert controller.posts() == []
    assert _tree(compute) == ['etc/release']
    assert os.listdir(controller.images) == ['compute'] and os.listdir(controller.work) == []
    assert 'exit code' in capsys.readouterr().err


@pytest.mark.parametrize('force', [None, True])
@pytest.mark.parametrize('path', ['/', '/etc', 'images/compute', '!!undefined!!', 'MOUNT'])
def test_a_path_no_image_belongs_at_is_refused_with_or_without_force(controller, archive, monkeypatch, force, path):
    """
    lexport lets --force skip this check, and then removes what is at the path.
    """
    if path == 'MOUNT':
        path = str(controller.images / 'compute')
        monkeypatch.setattr(imagearchive.os.path, 'ismount', lambda asked: asked == path)
    monkeypatch.setattr(imagearchive, 'unpack_tree', lambda *argv: pytest.fail('unpacked'))
    monkeypatch.setattr(shutil, 'rmtree', lambda *argv, **kwargs: None)
    _rewritten(archive, record={**STORED, 'path': path})
    with pytest.raises(SystemExit) as stop:
        controller.run('import', archive=archive, force=force)
    assert stop.value.code == 1
    assert [call for call in controller.calls if call != ('get', 'whoami')] == [], 'refused before the daemon is asked'
    assert _tree(controller.images) == ['compute/etc/release']


def test_the_path_option_is_held_to_the_same_rule(controller, archive):
    with pytest.raises(SystemExit) as stop:
        controller.run('import', archive=archive, name='copy', path='/', force=True)
    assert stop.value.code == 1 and controller.posts() == []


def test_an_image_with_something_mounted_in_it_is_not_replaced(controller, archive, capsys):
    compute = controller.images / 'compute'
    controller.mounts.write_text(f'proc /proc proc rw 0 0\ndevtmpfs {compute}/dev devtmpfs rw 0 0\n')
    with pytest.raises(SystemExit) as stop:
        controller.run('import', archive=archive, force=True)
    assert stop.value.code == 1
    assert controller.posts() == []
    assert _tree(controller.images) == ['compute/etc/release'] and os.listdir(controller.images) == ['compute']
    assert f'{compute}/dev' in capsys.readouterr().err


@pytest.mark.parametrize('broken', ['truncated', 'not-there', 'hostile'])
def test_an_archive_that_cannot_be_read_changes_nothing_and_leaves_nothing_behind(controller, archive, capsys, broken):
    if broken == 'truncated':
        archive.write_bytes(archive.read_bytes()[:700])
    elif broken == 'not-there':
        archive = controller.out / 'not-there.tar'
    else:
        _rewritten(archive, record={**STORED, 'name': 'compute/_delete', 'path': '/trinity/images/x'})
    with pytest.raises(SystemExit) as stop:
        controller.run('import', archive=archive, force=True)
    assert stop.value.code == 1
    assert controller.calls == [('get', 'whoami')]
    assert _tree(controller.images) == ['compute/etc/release'] and os.listdir(controller.work) == []
    assert len(capsys.readouterr().err.strip().splitlines()) == 1


# --- what was left out on purpose --------------------------------------------

def test_the_external_record_file_of_lexport_is_not_offered():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for place in ('luna/osimage.py', 'luna/utils/imagearchive.py', 'luna/addons/bash_completion.sh'):
        with open(os.path.join(root, place), 'r', encoding='utf-8') as handle:
            assert 'matthew' not in handle.read().lower(), place


def test_the_help_of_both_verbs_says_what_the_old_tool_explained():
    import luna.osimage as osimage
    for text in (osimage.EXPORT_DESCRIPTION, osimage.IMPORT_DESCRIPTION):
        assert 'Runs as root on the controller' in text and 'luna access logout' in text
        assert '--force' in text and '--tmp' in text and 'room' in text
    assert 'luna osimage pack' in osimage.IMPORT_DESCRIPTION, 'an imported image is packed before it boots'
    assert 'mount point' in osimage.IMPORT_DESCRIPTION
    assert 'deleted' in osimage.IMPORT_DESCRIPTION and 'in place' not in osimage.IMPORT_DESCRIPTION, (
        'a forced import deletes the image and creates it again')


# --- the options of the verbs match the old tool ------------------------------

def _parsed(*words):
    from argparse import ArgumentParser
    import luna.osimage as osimage
    parser = ArgumentParser(prog='luna')
    subparsers = parser.add_subparsers(dest='command')
    osimage.OSImage(parser=parser, subparsers=subparsers)
    return vars(parser.parse_args(['osimage', *words]))


@pytest.mark.parametrize('words', [('export', 'compute'), ('import', 'compute.tar', '-n', 'copy')])
def test_force_and_tmp_are_long_only(capsys, words):
    """
    In luna osimage -f is --kernelfile and -t is --tag.
    """
    given = _parsed(*words, '--force', '--tmp', '/scratch')
    assert given['force'] is True and given['tmpdir'] == '/scratch'
    assert given['name'] == ('copy' if words[0] == 'import' else 'compute')
    for short in (['-f'], ['-t', '/scratch']):
        with pytest.raises(SystemExit) as stop:
            _parsed(*words, *short)
        assert stop.value.code == 2 and 'unrecognized arguments' in capsys.readouterr().err
