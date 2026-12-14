#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# This code is part of the TrinityX software suite
# Copyright (C) 2026  ClusterVision Solutions b.v.

"""
TRIX-1447: osimage list shows when each image was last packed, as the daemon answers it,
and an image export never carries that display key back into an import.
"""

import logging
import types

import pytest

import luna.utils.log as luna_log


@pytest.fixture(autouse=True)
def _stub_logger():
    """
    A logger without Log.init_log()'s root-only file handler.
    """
    previous = luna_log.Log._Log__logger  # noqa: SLF001 - name-mangled by design
    luna_log.Log._Log__logger = logging.getLogger('luna2-cli-tests')  # noqa: SLF001
    yield
    luna_log.Log._Log__logger = previous  # noqa: SLF001


IMAGES = {
    'compute': {'name': 'compute', 'path': '/trinity/images/compute', 'lastpacked': '2023-11-14 22:13:20'},
    'fresh': {'name': 'fresh', 'path': '/trinity/images/fresh', 'lastpacked': 'never'},
    'half': {'name': 'half', 'path': '/trinity/images/half', 'lastpacked': 'incomplete'},
}


@pytest.fixture
def listed(monkeypatch):
    """Runs osimage list against a faked daemon answer; returns the table's fields and rows."""
    import luna.utils.helper as helper
    seen = {}

    class Rest():
        def get_data(self, table, *args, **kwargs):
            return types.SimpleNamespace(status_code=200, content={'config': {'osimage': seen['images']}})

    monkeypatch.setattr(helper, 'Rest', Rest)
    monkeypatch.setattr(helper.Presenter, 'show_table',
                        lambda self, title, fields, rows: seen.update(fields=fields, rows=rows), raising=False)

    def run(images=IMAGES):
        seen['images'] = images
        helper.Helper().get_list('osimage', {'raw': None})
        return seen['fields'], seen['rows']
    return run


def test_the_list_shows_when_each_image_was_packed(listed):
    fields, rows = listed()
    assert 'lastpacked' in fields
    column = [row[fields.index('lastpacked')] for row in rows]
    assert column == ['2023-11-14 22:13:20', 'never', 'incomplete']


def test_an_older_daemon_without_the_key_still_lists(listed):
    images = {name: {k: v for k, v in record.items() if k != 'lastpacked'} for name, record in IMAGES.items()}
    fields, rows = listed(images)
    assert 'lastpacked' in fields
    assert [row[fields.index('lastpacked')] for row in rows] == ['--NA--'] * len(IMAGES)


def test_an_import_does_not_send_the_pack_time_back():
    """The daemon refuses a whole record that carries a key which is not a column."""
    from luna.utils.imagearchive import plain_record
    plain = plain_record({'name': 'compute', 'imagefile': 'compute-1700000000.tar.bz2',
                          'lastpacked': '2023-11-14 22:13:20'})
    assert 'lastpacked' not in plain
    assert plain['imagefile'] == 'compute-1700000000.tar.bz2'
