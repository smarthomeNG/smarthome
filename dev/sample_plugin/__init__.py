#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
#########################################################################
#  Copyright 2020-      <AUTHOR>                                  <EMAIL>
#########################################################################
#  This file is part of SmartHomeNG.
#  https://www.smarthomeNG.de
#  https://knx-user-forum.de/forum/supportforen/smarthome-py
#
#  Sample plugin for new plugins to run with SmartHomeNG version 2.0
#  and up.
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
#
#########################################################################

import threading
from collections.abc import Callable
from typing import Any, TypeVar

from lib.model.smartplugin import SmartPlugin

from .device import DemoDevice, DeviceError
from .webif import WebInterface

# If a needed package is imported, which might be not installed in the Python environment,
# add it to a requirements.txt file within the plugin's directory

T = TypeVar('T')

ATTR_VALUE = 'sample_value'  # REPLACE: item attribute of your plugin, as declared in plugin.yaml


class SamplePlugin(SmartPlugin):
    """
    Connects items to a device with a switch and a temperature sensor.

    The plugin works as it is, with the demo device in device.py. Places to adapt for your own device
    are marked with REPLACE, the rest can stay.

    HINT: Please have a look at the SmartPlugin class to see which
    class properties and methods (class variables and class functions)
    are already available!
    """

    PLUGIN_VERSION = '1.0.0'  # must match the version in plugin.yaml; use '1.0.0' for initial release
    ALLOW_MULTIINSTANCE = False  # set to True if the plugin can run as multiple instances simultaneously

    def __init__(self, sh=None, **kwargs):
        """
        Read the parameters and prepare the plugin, without contacting the device.

        get_parameter_value() returns the configured value of a parameter, checked and converted to the type
        declared in plugin.yaml, or its default.
        """
        # Call init code of parent class (SmartPlugin)
        super().__init__()

        self._cycle: int = self.get_parameter_value('cycle')

        # REPLACE: create the object that talks to your device
        self._device = DemoDevice(self.get_parameter_value('host'), self.get_parameter_value('timeout'))

        # poll_device() and update_item() run in different threads, only one may use the device at a time
        self._lock = threading.Lock()

        # whether the device answered last time, None: not known yet
        self.online: bool | None = None

        # On initialization error use:
        #
        # self._init_complete = False
        # return

        self.init_webinterface(WebInterface)

    def run(self):
        """
        Start the plugin. Can be called again after stop().

        If you need threads of your own, create them here and not in __init__(), as a thread can't be
        started twice.
        """
        self.logger.debug('Run method called')
        self.online = None
        self.alive = True  # if using asyncio, do not set self.alive here. Set it in the session coroutine
        self.scheduler_add('poll', self.poll_device, cycle=self._cycle)

        # If you use asyncio, enable the following line
        #
        # self.start_asyncio(self.plugin_coro())

    def stop(self):
        """
        Stop the plugin and undo everything run() has set up.
        """
        self.logger.debug('Stop method called')
        self.alive = False
        self.scheduler_remove_all()

        # If you use asyncio, enable the following line
        #
        # self.stop_asyncio()

        with self._lock:
            self._device.disconnect()

    def parse_item(self, item):
        """
        Register the items that belong to the plugin.

        Called for every item at startup, and for items that are created or changed later.

        :param item: The item to process.
        :return: update_item, if the plugin needs to be informed of changes of the item, otherwise None
        """
        if not self.has_iattr(item.conf, ATTR_VALUE):
            return None

        name = self.get_iattr_value(item.conf, ATTR_VALUE)

        # the mapping is used by poll_device() to find the items for a value of the device
        self.add_item(item, mapping=name)

        # REPLACE: decide which items send their changes to the device
        if name in DemoDevice.WRITABLE:
            return self.update_item
        return None

    def parse_logic(self, logic):
        """
        Default plugin parse_logic method
        """
        if 'xxx' in logic.conf:
            # self.function(logic['name'])
            pass

    def update_item(self, item, caller=None, source=None, dest=None):
        """
        Send the changed value of an item to the device.

        Called for every change of the items for which parse_item() returned this method. Changes made by the
        plugin itself are skipped, otherwise each value read from the device would be sent back to it.

        This method runs in the thread that changed the item and must not block it for long.

        :param item: item to be updated towards the plugin
        :param caller: if given it represents the callers name
        :param source: if given it represents the source
        :param dest: if given it represents the dest
        """
        if self.alive and caller != self.get_fullname():
            name = self.get_item_mapping(item)
            value = item()
            self.logger.info(f'{item.property.path} changed by {self.callerinfo(caller, source)}, sending {value}')

            # REPLACE: send the value to your device
            self._use_device(lambda device: device.write(name, value))

    def poll_device(self):
        """
        Read the values of the device and set the items. Called by the scheduler, see run().

        Not needed if your device reports changes on its own.
        """
        # REPLACE: read the values from your device
        values = self._use_device(lambda device: device.read())

        # without an answer the items keep their values; the plugin can have been stopped meanwhile
        if values is None or not self.alive:
            return

        for name, value in values.items():
            for item in self.get_items_for_mapping(name):
                item(value, self.get_fullname())

    def _use_device(self, action: Callable[[DemoDevice], T]) -> T | None:
        """
        Run an action on the connected device.

        :param action: function getting the device
        :return: result of the action, None if the device did not answer or the plugin is stopped
        """
        with self._lock:
            if not self.alive:
                return None
            try:
                if not self._device.connected:
                    self._device.connect()
                result = action(self._device)
            except DeviceError as e:
                self._device.disconnect()
                self._set_online(False, e)
                return None
            self._set_online(True)
            return result

    def _set_online(self, online: bool, error: Any = '') -> None:
        """
        Remember whether the device answers and log only when that changes.

        :param online: whether the device answered
        :param error: reason if it did not
        """
        if online != self.online:
            if online:
                self.logger.info(f'device {self._device.host} answers')
            else:
                self.logger.warning(f'device {self._device.host} does not answer: {error}')
        self.online = online

    # ==========================================================================
    # OPTIONAL: asyncio support
    # ==========================================================================
    # Use this block if your plugin relies on an asyncio-based device library.
    # SmartPlugin runs the plugin coroutine in a dedicated per-plugin event loop
    # inside its own thread, separate from the main shNG event loop.
    #
    # Enable by uncommenting the corresponding lines in run() and stop():
    #   run()  → self.start_asyncio(self.plugin_coro())
    #   stop() → self.stop_asyncio()
    # When using asyncio, do NOT set self.alive in run()/stop() — plugin_coro
    # manages self.alive so that the timing matches the event loop's lifecycle.
    # ==========================================================================

    async def plugin_coro(self):
        """
        Async entry point for the plugin (only needed when using asyncio).

        SmartPlugin.start_asyncio() launches this coroutine inside a dedicated
        event loop thread.  The coroutine is responsible for managing self.alive
        so the rest of shNG knows when the plugin is actually running.

        Lifecycle
        ---------
        1. One-time async setup (e.g. open a client connection).
        2. Set self.alive = True.
        3. Await wait_for_asyncio_termination() — this blocks until stop()
           calls stop_asyncio(), which puts 'STOP' on the internal run-queue.
        4. Async teardown, then self.alive = False.
        """
        self.logger.debug('plugin_coro: started')

        # --- one-time async setup (open connection, subscribe to events, …) ---
        # await self._async_connect()

        self.alive = True
        # Keep running until stop_asyncio() signals termination.
        await self.wait_for_asyncio_termination()

        # --- async teardown ---
        # await self._async_disconnect()

        self.alive = False
        self.logger.debug('plugin_coro: finished')

    async def _async_send(self, command: str, value) -> bool:
        """
        Example async helper: send a command/value to the device.

        Call this from synchronous code (e.g. update_item) via the bridge::

            result = self.run_asyncio_coro(self._async_send('power', True))

        run_asyncio_coro() submits the coroutine to the plugin event loop and
        blocks the calling thread until the coroutine returns.

        :param command: device command name
        :param value:   value to send
        :return:        True on success, False on error
        """
        self.logger.debug(f'_async_send: {command!r} = {value!r}')
        # Replace with your actual async device call, e.g.:
        #   await self._client.write(command, value)
        return True
