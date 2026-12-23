#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
#########################################################################
#  This file is part of SmartHomeNG.
#  https://www.smarthomeNG.de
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
#  along with SmartHomeNG.  If not, see <http://www.gnu.org/licenses/>.
#########################################################################

"""
Recognizes requests that a browser sends on behalf of a foreign website

A browser puts the name of the server it talks to into the ``Host`` header, and the website that opened a
websocket into the ``Origin`` header. A website cannot change either of them. Requests are trusted if these
names cannot belong to a website on the internet:

- IP addresses (as origin: only non-public ones, or the address the server itself is reached by)
- names without a dot, and names below the domains in LOCAL_DOMAINS
- explicitly given names, e.g. the host name of this computer or ``allowed_names`` in etc/smarthome.yaml

What happens to other requests is set by ``unknown_names`` in etc/smarthome.yaml, see UnknownNames.
"""

import ipaddress
import logging
import re
import socket
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Self
from urllib.parse import urlsplit

if TYPE_CHECKING:
    from lib.smarthome import SmartHome

LOCAL_DOMAINS = ('localhost', 'local', 'lan', 'internal', 'home.arpa')  # not available in the public DNS

MAX_REPORTED_NAMES = 50
_MAX_NAME_LENGTH = 253


def _hostname(url: str) -> str | None:
    """
    Return the normalized host name or IP address of a URL

    :param url: URL or, for a ``Host`` header, ``//`` followed by its value
    :return: name in lower case without port and trailing dot, None if there is none
    """
    try:
        name = urlsplit(url).hostname
    except ValueError:
        return None
    return name.rstrip('.') or None if name else None


def _configured_name(entry: object) -> str | None:
    """
    Return the normalized host name or IP address of a configured name

    :param entry: name, optionally with port, or URL
    :return: normalized name, None if there is none
    """
    text = str(entry).strip()
    address = _ip_address(text)
    if address is not None:
        return str(address)
    return _hostname(text if '://' in text else '//' + text)


def _configured_names(entries: Iterable[object]) -> frozenset[str]:
    """Return the normalized names of *entries*, leaving out entries without a name"""
    return frozenset(name for name in map(_configured_name, entries) if name)


def _ip_address(name: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    """Return *name* as an IP address, None if it is not one"""
    try:
        return ipaddress.ip_address(name)
    except ValueError:
        return None


class UnknownNames(StrEnum):
    """Values of ``unknown_names`` in etc/smarthome.yaml: what happens to requests by untrusted names"""

    REJECT = 'reject'
    WARN = 'warn'
    IGNORE = 'ignore'


DEFAULT_UNKNOWN_NAMES = UnknownNames.WARN


@dataclass(frozen=True)
class NamePolicy:
    """
    Settings for the access by names

    :ivar allowed: normalized names to trust
    :ivar unknown: what happens to requests by untrusted names
    """

    allowed: frozenset[str] = frozenset()
    unknown: UnknownNames = DEFAULT_UNKNOWN_NAMES

    @classmethod
    def from_config(cls, allowed_names: object, unknown_names: object) -> Self:
        """
        Create the policy from the values in etc/smarthome.yaml

        :param allowed_names: list of names or URLs, or a string with names separated by comma, ``|`` or blank
        :param unknown_names: value of UnknownNames; the default is used for any other value
        :return: the policy
        """
        if isinstance(allowed_names, str):
            allowed_names = re.split(r'[,|\s]+', allowed_names)
        elif not isinstance(allowed_names, (list, tuple, set)):
            allowed_names = []
        try:
            unknown = UnknownNames(str(unknown_names).strip().lower())
        except ValueError:
            unknown = DEFAULT_UNKNOWN_NAMES
        return cls(_configured_names(allowed_names), unknown)

    @classmethod
    def of(cls, sh: 'SmartHome') -> Self:
        """
        Create the policy from the current settings of the running core

        :param sh: main object of SmartHomeNG
        :return: the policy
        """
        return cls.from_config(sh._allowed_names, sh._unknown_names)


class TrustedNames:
    """
    Decides whether ``Host`` and ``Origin`` headers belong to the local network, and whether to answer if they do not

    :param logger: logger for untrusted names
    :param names: names to trust in addition to IP addresses and local names; default: this computer's host name
    :param policy: returns the current settings; called for each request, so changes are effective immediately
    """

    def __init__(
        self, logger: logging.Logger, names: Iterable[str] | None = None, policy: Callable[[], NamePolicy] = NamePolicy
    ) -> None:
        self._logger = logger
        self._names = _configured_names(names if names is not None else [socket.gethostname()])
        self._policy = policy
        self._reported: dict[UnknownNames, set[str]] = {mode: set() for mode in UnknownNames}

    def add_names(self, names: Iterable[str]) -> None:
        """
        Trust additional names

        :param names: names, optionally with port, or URLs; entries without a name are left out
        """
        self._names |= _configured_names(names)

    def _is_known(self, name: str) -> bool:
        """Return True if *name* (normalized) has been given explicitly"""
        return name in self._names or name in self._policy().allowed

    def _trusts_name(self, name: str) -> bool:
        """Return True if *name* (normalized, not an IP address) is known or cannot exist in the public DNS"""
        return '.' not in name or name.endswith(tuple('.' + d for d in LOCAL_DOMAINS)) or self._is_known(name)

    def trusts_host(self, host: str | None) -> bool:
        """
        Check the ``Host`` header of a request

        :param host: value of the header, None or empty if there is none (not sent by a browser)
        :return: False if the server was addressed by a name that may belong to a foreign website
        """
        if not host:
            return True
        name = _hostname('//' + host)
        return name is not None and (_ip_address(name) is not None or self._trusts_name(name))

    def trusts_origin(self, origin: str | None, host: str | None) -> bool:
        """
        Check the ``Origin`` header of a request

        :param origin: value of the header, None if there is none (not sent by a browser)
        :param host: value of the ``Host`` header of the same request
        :return: False if the request may have been caused by a foreign website
        """
        if origin is None:
            return True
        name = _hostname(origin)
        if name is None:
            return False
        address = _ip_address(name)
        if address is None:
            return self._trusts_name(name)
        return not address.is_global or name == _hostname('//' + (host or '')) or self._is_known(str(address))

    def admits_host(self, host: str | None, access: str) -> bool:
        """
        Decide whether to answer a request by its ``Host`` header, and log an untrusted name

        :param host: value of the header, None or empty if there is none
        :param access: what was accessed, for the log message
        :return: False if the request has to be rejected
        """
        return self.trusts_host(host) or self._admits_untrusted(host or '', _hostname('//' + (host or '')), access)

    def admits_origin(self, origin: str | None, host: str | None, access: str) -> bool:
        """
        Decide whether to answer a request by its ``Origin`` header, and log an untrusted name

        :param origin: value of the header, None if there is none
        :param host: value of the ``Host`` header of the same request
        :param access: what was accessed, for the log message
        :return: False if the request has to be rejected
        """
        return self.trusts_origin(origin, host) or self._admits_untrusted(origin or '', _hostname(origin or ''), access)

    def _admits_untrusted(self, header: str, name: str | None, access: str) -> bool:
        """
        Apply the setting for unknown names

        :param header: value of the header
        :param name: name in the header, None if there is none
        :param access: what was accessed, for the log message
        :return: False if the request has to be rejected
        """
        mode = self._policy().unknown
        if mode is not UnknownNames.IGNORE:
            self._report(header, name, access, mode)
        return mode is not UnknownNames.REJECT

    def _report(self, header: str, name: str | None, access: str, mode: UnknownNames) -> None:
        """
        Log an untrusted name, once per name and for at most MAX_REPORTED_NAMES names in each mode

        :param header: value of the header
        :param name: name in the header, None if there is none
        :param access: what was accessed
        :param mode: how the request is handled
        """
        header = header[:_MAX_NAME_LENGTH]
        reported = self._reported[mode]
        if header in reported or len(reported) >= MAX_REPORTED_NAMES:
            return
        reported.add(header)
        if mode is UnknownNames.REJECT:
            result = f'{access}: rejected, unknown name {header!r}.'
        else:
            result = f'{access}: accessed by the unknown name {header!r}. A later release will reject this by default.'
        if name:
            hint = (
                f'If the name is yours, add {name[:_MAX_NAME_LENGTH]!r} to allowed_names in etc/smarthome.yaml. '
                f'If you do not know it, a foreign website may have sent the request'
            )
        else:
            hint = 'It contains no host name that could be allowed. A foreign website may have sent the request'
        self._logger.warning(f'{result} {hint}')
