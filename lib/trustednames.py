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
- explicitly given names, e.g. the host name of this computer
"""

import ipaddress
import logging
import socket
from collections.abc import Iterable
from urllib.parse import urlsplit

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


def _ip_address(name: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    """Return *name* as an IP address, None if it is not one"""
    try:
        return ipaddress.ip_address(name)
    except ValueError:
        return None


class TrustedNames:
    """
    Decides whether ``Host`` and ``Origin`` headers belong to the local network

    :param logger: logger for report()
    :param names: names to trust in addition to IP addresses and local names; default: this computer's host name
    """

    def __init__(self, logger: logging.Logger, names: Iterable[str] | None = None) -> None:
        self._logger = logger
        self._names = {name.lower().rstrip('.') for name in (names if names is not None else [socket.gethostname()])}
        self._reported: set[str] = set()

    def _trusts_name(self, name: str) -> bool:
        """Return True if *name* (normalized, not an IP address) is known or cannot exist in the public DNS"""
        return '.' not in name or name in self._names or name.endswith(tuple('.' + d for d in LOCAL_DOMAINS))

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
        return not address.is_global or name == _hostname('//' + (host or ''))

    def report(self, name: str, access: str) -> None:
        """
        Log an untrusted name, once per name and for at most MAX_REPORTED_NAMES names

        :param name: value of the header
        :param access: what was accessed, for the log message
        """
        name = name[:_MAX_NAME_LENGTH]
        if name in self._reported or len(self._reported) >= MAX_REPORTED_NAMES:
            return
        self._reported.add(name)
        self._logger.warning(
            f'{access}: accessed by the unknown name {name!r}. SmartHomeNG 2.1 will reject this unless the name is '
            f'allowed in the configuration. If you do not know the name, a foreign website may have sent the request'
        )
