#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Demo device of the sample plugin. It only exists in memory, so the plugin runs without hardware.

REPLACE this file with the code that talks to your device, or with a library that does. Keep it free of
items and other SmartHomeNG parts: the plugin class connects the two.
"""

import random
from typing import Any


class DeviceError(Exception):
    """The device does not answer or refuses a request."""


class DemoDevice:
    """
    A device with a switch and a temperature sensor.

    :param host: address of the device
    :param timeout: seconds to wait for an answer; pass a timeout to every network call of a real device
    """

    WRITABLE = ('switch',)

    def __init__(self, host: str, timeout: float = 5) -> None:
        self.host = host
        self.timeout = timeout
        self.connected = False
        self.reachable = True  # set to False to simulate a device that is offline
        self._state: dict[str, Any] = {'switch': False, 'temperature': 20.0}

    def connect(self) -> None:
        """
        Open the connection.

        :raises DeviceError: if the device does not answer
        """
        if not self.reachable:
            raise DeviceError(f'no answer within {self.timeout} s')
        self.connected = True

    def disconnect(self) -> None:
        """Close the connection; does nothing if it is not open."""
        self.connected = False

    def read(self) -> dict[str, Any]:
        """
        Return all current values by name.

        :raises DeviceError: if the device does not answer
        """
        self._check_connection()
        values = dict(self._state)
        self._state['temperature'] = round(self._state['temperature'] + random.uniform(-0.5, 0.5), 1)
        return values

    def write(self, name: str, value: Any) -> None:
        """
        Set a value of the device.

        :param name: one of :attr:`WRITABLE`
        :param value: new value
        :raises DeviceError: if the device does not answer or the value is read only
        """
        self._check_connection()
        if name not in self.WRITABLE:
            raise DeviceError(f'{name} is read only')
        self._state[name] = value

    def _check_connection(self) -> None:
        if not self.connected:
            raise DeviceError('not connected')
        if not self.reachable:
            raise DeviceError(f'no answer within {self.timeout} s')
