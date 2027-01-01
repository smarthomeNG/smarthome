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

"""Why a plugin could not be loaded or started, for the admin interface."""

import logging
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from enum import StrEnum
from typing import NamedTuple


class FailurePhase(StrEnum):
    """What a plugin failed at"""

    LOAD = 'load'
    START = 'start'


class PluginFailure(NamedTuple):
    """The last failure of a plugin section, see :meth:`lib.plugin.Plugins.get_failure`"""

    phase: FailurePhase
    """What the plugin failed at"""
    reason: str
    """Error message, empty if nothing was logged"""
    time: float
    """Time of the failure in seconds since the epoch"""


def describe_exception(exception: BaseException) -> str:
    """
    Describe an exception in one line

    :param exception: the exception to describe
    :return: type and message of the exception
    """
    return f'{type(exception).__name__}: {exception}'.rstrip(': ')


class LoadErrorCollector(logging.Handler):
    """
    Keeps the error that explains a failed load, out of all messages logged by the thread that created it

    Most failures are only logged, by the loader, the metadata check or the plugin itself. The first error is the
    cause, later ones report its consequences.
    """

    def __init__(self) -> None:
        super().__init__(logging.WARNING)
        self._thread = threading.get_ident()
        self._error = ''
        self._warning = ''

    @property
    def reason(self) -> str:
        """The first error, without an error the last warning, empty if there was neither"""
        return self._error or self._warning

    def emit(self, record: logging.LogRecord) -> None:
        """
        Take a message into account

        :param record: the logged message
        """
        if record.thread != self._thread:
            return
        exception = record.exc_info[1] if record.exc_info else None
        message = describe_exception(exception) if exception else record.getMessage()
        if record.levelno < logging.ERROR:
            self._warning = message
        elif not self._error:
            self._error = message


@contextmanager
def collect_load_errors(*logger_names: str) -> Iterator[LoadErrorCollector]:
    """
    Collect the errors logged to the given loggers and their children while the context is active

    :param logger_names: names of the loggers to listen to
    :return: context manager providing the collector
    """
    collector = LoadErrorCollector()
    loggers = [logging.getLogger(name) for name in logger_names]
    for target in loggers:
        target.addHandler(collector)
    try:
        yield collector
    finally:
        for target in loggers:
            target.removeHandler(collector)
