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
First use of the CLI on a machine without its configuration file.
"""

import os
import runpy
import shutil

PACKAGE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), 'luna')


def test_package_carries_no_file_named_as_the_live_one():
    """
    The bundled default never has the name of the file the CLI reads.
    """
    assert 'luna.ini' not in os.listdir(PACKAGE_DIR)


def test_first_use_copies_a_file_the_package_carries(monkeypatch):
    """
    The default handed to the first-use copy is a file inside the package.
    """
    copies = []
    # Nothing may exist, be created or be written on the machine running the test.
    monkeypatch.setattr(os.path, 'exists', lambda path: False)
    monkeypatch.setattr(os, 'makedirs', lambda *args, **kwargs: None)
    monkeypatch.setattr(shutil, 'copy2', lambda source, target: copies.append(source))

    runpy.run_path(os.path.join(PACKAGE_DIR, '__init__.py'))

    assert len(copies) == 1
    assert os.path.dirname(copies[0]) == PACKAGE_DIR
    assert os.path.isfile(copies[0])


def test_first_use_creates_the_directory_it_copies_into(monkeypatch):
    """
    The directory made on first use is the one the default is copied into.
    """
    made = []
    targets = []
    # Nothing may exist, be created or be written on the machine running the test.
    monkeypatch.setattr(os.path, 'exists', lambda path: False)
    monkeypatch.setattr(os, 'makedirs', lambda path, *args, **kwargs: made.append(path))
    monkeypatch.setattr(shutil, 'copy2', lambda source, target: targets.append(target))

    runpy.run_path(os.path.join(PACKAGE_DIR, '__init__.py'))

    assert len(targets) == 1
    assert os.path.dirname(targets[0]) in made
