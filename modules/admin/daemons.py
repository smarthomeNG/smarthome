#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Status of the helper programs shown on the admin services page (KNX daemon, MQTT broker, ...).

:data:`SERVICES` is the table of known programs. A program has a row if it runs on this machine, or if a
loaded plugin or module needs it at a known address. :func:`service_status` returns the rows.
"""

import os
import re
import shutil
import socket
from collections.abc import Callable, Iterable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Literal, NamedTuple, Protocol, TypedDict, runtime_checkable
from urllib.parse import urlsplit

import psutil

from lib.utils import Utils, execute_subprocess

CONNECT_TIMEOUT = 1.0

State = Literal['running', 'reachable', 'inactive']


class ServiceStatus(TypedDict):
    """
    One row of the services page.

    ``label`` is a translation key of shngadmin. ``detail`` names the local program and its version and is
    only set for ``running``. ``address`` is the configured ``host:port`` for ``reachable`` and ``inactive``,
    empty if unknown.
    """

    id: str
    label: str
    state: State
    detail: str
    address: str


class Process(NamedTuple):
    """One entry of the process list: the process name and its command line."""

    name: str
    cmdline: str


class Metadata(Protocol):
    """The part of an addon's metadata the checks read."""

    def get_parameter_defaultvalue(self, param: str) -> object: ...


class Addon(Protocol):
    """A loaded plugin or module."""

    def get_shortname(self) -> str: ...

    def get_parameter_value(self, parameter_name: str) -> object: ...


@runtime_checkable
class Described(Protocol):
    """An addon that carries its metadata, as plugins do."""

    metadata: Metadata


class PluginRegistry(Protocol):
    """The part of :class:`lib.plugin.Plugins` read here."""

    def return_plugins(self) -> Iterable[Addon]: ...


class ModuleRegistry(Protocol):
    """The part of :class:`lib.module.Modules` read here."""

    def return_modules(self) -> list[str]: ...

    def get_module(self, name: str) -> Addon | None: ...


@runtime_checkable
class BridgeReporter(Protocol):
    """An addon that knows from its own connection whether the program it talks to is online."""

    def bridge_online(self) -> bool | None: ...


@dataclass(frozen=True)
class Target:
    """
    A helper program an addon relies on.

    :param address: ``host:port`` as configured, empty if the addon does not connect to it directly
    :param answers: tells whether the program responds, may block for :data:`CONNECT_TIMEOUT`
    """

    address: str
    answers: Callable[[], bool]


#: the target an addon needs, None if this addon's configuration does not use the program
Need = Callable[[Addon], Target | None]


@dataclass(frozen=True)
class VersionCommand:
    """
    Shell command printing a version, as word number ``word`` of its output.

    :param process: the only process name the version belongs to, empty for any
    """

    command: str
    word: int
    include_stderr: bool = False
    process: str = ''

    def run(self) -> str:
        """Return the version without a leading ``v``, empty if the command prints none."""
        words = shell_output(self.command, self.include_stderr).split()
        return words[self.word].split(':')[0].removeprefix('v') if len(words) > self.word else ''


@dataclass(frozen=True)
class Service:
    """
    One helper program.

    :param processes: process names that mean the program runs on this machine
    :param cmdline: regular expression for a program that has no process name of its own
    :param version: how to ask the local program for its version
    :param needed_by: per plugin or module short name, the target it needs
    """

    id: str
    label: str
    processes: tuple[str, ...] = ()
    cmdline: str = ''
    version: VersionCommand | None = None
    needed_by: Mapping[str, Need] = field(default_factory=dict)


def _connects(host: str, port: int) -> bool:
    """Return True if a TCP connection to ``host:port`` can be opened."""
    try:
        with socket.create_connection((host, port), CONNECT_TIMEOUT):
            return True
    except OSError:
        return False


def _tcp(host: object, port: object) -> Target | None:
    """Return the target at ``host:port``, None if either is not set."""
    if not host or not port:
        return None
    return Target(f'{host}:{port}', lambda: _connects(str(host), int(str(port))))


def tcp(host_parameter: str = 'host', port_parameter: str = 'port') -> Need:
    """Need a program listening at the address given by two parameters of the addon."""
    return lambda addon: _tcp(addon.get_parameter_value(host_parameter), addon.get_parameter_value(port_parameter))


def _knx_need(addon: Addon) -> Target | None:
    """The KNX plugin needs a daemon only with ``provider: knxd``, not with a KNX IP interface or router."""
    return tcp()(addon) if addon.get_parameter_value('provider') == 'knxd' else None


def _otbr_need(addon: Addon) -> Target | None:
    """
    The Matter plugin's server uses the border router if a REST URL other than the default is set.

    The default URL is set for every user, including those whose border router has no REST interface.
    """
    url = str(addon.get_parameter_value('server_otbr_rest_url') or '')
    if not isinstance(addon, Described) or not addon.get_parameter_value('server_enabled'):
        return None
    if url == addon.metadata.get_parameter_defaultvalue('server_otbr_rest_url'):
        return None
    parts = urlsplit(url)
    return _tcp(parts.hostname, parts.port or (443 if parts.scheme == 'https' else 80))


def _bridge_need(addon: Addon) -> Target | None:
    """Ask the addon itself, for a program it only reaches through a broker."""
    if not isinstance(addon, BridgeReporter):
        return None
    return Target('', lambda: addon.bridge_online() is True)


# fmt: off
SERVICES: tuple[Service, ...] = (
    Service('knx', 'SERVICES.KNX_SUPPORT', ('eibd', 'knxd'), version=VersionCommand('knxd -l?V|grep knxd', 1, True, 'knxd'), needed_by={'knx': _knx_need}),
    Service('onewire', 'SERVICES.OW_SUPPORT', ('owserver',), version=VersionCommand("owserver -V|grep 'owserver version'", 2, True), needed_by={'onewire': tcp()}),
    Service('mqtt', 'SERVICES.MQTT_SUPPORT', ('mosquitto',), version=VersionCommand('/usr/sbin/mosquitto -h|grep version', 2), needed_by={'mqtt': tcp('broker_host', 'broker_port')}),
    Service('node_red', 'SERVICES.NODE_RED_SUPPORT', ('node-red',), version=VersionCommand('node-red --help|grep Node-RED', 1)),
    Service('otbr', 'SERVICES.OTBR_SUPPORT', ('otbr-agent',), version=VersionCommand('otbr-agent -V', 0), needed_by={'matter': _otbr_need}),
    Service('ebus', 'SERVICES.EBUS_SUPPORT', ('ebusd',), version=VersionCommand('ebusd -V', 1), needed_by={'ebus': tcp()}),
    Service('zigbee2mqtt', 'SERVICES.ZIGBEE2MQTT_SUPPORT', cmdline=r'^(\S*/)?node(js)? .*zigbee2mqtt', needed_by={'zigbee2mqtt': _bridge_need}),
)
# fmt: on


def shell_output(command: str, include_stderr: bool = False) -> str:
    """
    Run ``command`` through the shell and return its output, empty if its program is not installed here.

    A program running in a container is in the process list, but the host cannot start it.

    :param include_stderr: append the output written to stderr (some daemons print their version there)
    """
    if shutil.which(command.split()[0]) is None:
        return ''
    if include_stderr:
        stdout, stderr = Utils.execute_subprocess(command)
        return stdout + stderr
    return execute_subprocess(command)


def list_processes() -> list[Process]:
    """Return the processes running on this machine."""
    processes = []
    for proc in psutil.process_iter(['name', 'cmdline']):
        cmdline = proc.info['cmdline'] or []
        processes.append(Process(proc.info['name'] or '', ' '.join(cmdline)))
    return processes


def _local_names(service: Service, processes: list[Process]) -> list[str]:
    """Return the names of ``service`` found in the process list, empty if it does not run here."""
    names = {p.name for p in processes} | {os.path.basename(p.cmdline.split(' ')[0]) for p in processes}
    found = [name for name in service.processes if name in names]
    if not found and service.cmdline and any(re.search(service.cmdline, p.cmdline) for p in processes):
        found = [service.id]
    return found


def _describe(service: Service, names: list[str]) -> str:
    """Return the running program's name, with its version if only one program runs and tells it."""
    if len(names) > 1:
        return ' and '.join(names)
    command = service.version
    version = command.run() if command and command.process in ('', names[0]) else ''
    return f'{names[0]} v{version}' if version else names[0]


def _check(service: Service, processes: list[Process], addons: list[Addon]) -> ServiceStatus | None:
    """Return the row of ``service``, None if it has none."""
    status = ServiceStatus(id=service.id, label=service.label, state='running', detail='', address='')
    if names := _local_names(service, processes):
        status['detail'] = _describe(service, names)
        return status
    needs = ((service.needed_by.get(addon.get_shortname()), addon) for addon in addons)
    targets = {target.address: target for need, addon in needs if need and (target := need(addon))}
    if not targets:
        return None
    silent = [address for address, target in targets.items() if not target.answers()]
    status['state'] = 'inactive' if silent else 'reachable'
    status['address'] = ', '.join(silent or targets)
    return status


def loaded_addons(plugins: PluginRegistry | None, modules: ModuleRegistry | None) -> list[Addon]:
    """Return the loaded plugins and modules, skipping a registry that does not exist."""
    addons = list(plugins.return_plugins()) if plugins else []
    if modules:
        addons += [module for name in modules.return_modules() if (module := modules.get_module(name))]
    return addons


def service_status(addons: Iterable[Addon]) -> list[ServiceStatus]:
    """
    Return the rows of the services page, in table order.

    Programs are checked in parallel, so the call takes about as long as its slowest check.

    :param addons: the loaded plugins and modules
    """
    addons = list(addons)
    processes = list_processes()
    with ThreadPoolExecutor(max_workers=len(SERVICES)) as pool:
        rows = pool.map(lambda service: _check(service, processes, addons), SERVICES)
        return [row for row in rows if row]
