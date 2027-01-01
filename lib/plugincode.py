#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
#########################################################################
#  Copyright 2026-       SmartHomeNG Contributors    https://smarthomeng.de
#########################################################################
#  This file is part of SmartHomeNG
#
#  SmartHomeNG is free software: you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation, either version 3 of the License, or
#  (at your option) any later version.
#
#  SmartHomeNG is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License
#  along with SmartHomeNG. If not, see <http://www.gnu.org/licenses/>.
#########################################################################

"""Which files the imported code of the plugins comes from, and whether they changed since."""

import os
import sys

FileStamp = tuple[int, ...]


def file_stamp(filename: str) -> FileStamp | None:
    """
    Return a value that changes when a file is edited or replaced

    :param filename: path of the file
    :return: the value, None if there is no such file
    """
    try:
        stat = os.stat(filename)
    except OSError:
        return None
    return (stat.st_dev, stat.st_ino, stat.st_mtime_ns, stat.st_size)


class ImportedCode:
    """
    Remembers the files of the imported modules of each plugin

    Modules are imported once per process. Code that changed on disk is only used after they were forgotten, but
    forgetting unchanged ones would leave two versions of the same classes to whoever imported them before.
    """

    def __init__(self) -> None:
        self._files: dict[str, dict[str, FileStamp | None]] = {}

    def remember(self, package: str) -> None:
        """
        Remember the files of all imported modules of a plugin

        :param package: package of the plugin (e.g. 'plugins.hue2')
        """
        files = [
            getattr(module, '__file__', None)
            for name, module in list(sys.modules.items())
            if name == package or name.startswith(package + '.')
        ]
        self._files[package] = {filename: file_stamp(filename) for filename in files if filename}

    def is_changed(self, package: str) -> bool:
        """
        Tell whether a file changed since it was remembered

        :param package: package of the plugin
        :return: True if a file was edited, replaced or removed; False also if nothing was remembered
        """
        return any(file_stamp(filename) != stamp for filename, stamp in self._files.get(package, {}).items())
