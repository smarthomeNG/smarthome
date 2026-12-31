#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""Tests for modules/admin/daemons.py: status of the helper programs shown on the admin services page."""

import json
import os
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from tests import common

common.register_shng_log_levels()

import lib.module
import lib.plugin
from modules.admin import daemons
from modules.admin.api_server import ServerController


class FakeMetadata:
    def __init__(self, defaults):
        self.defaults = defaults

    def get_parameter_defaultvalue(self, name):
        return self.defaults.get(name)


class FakeAddon:
    """A configured plugin or module: a short name and parameter values."""

    def __init__(self, shortname, defaults=None, **parameters):
        self.shortname = shortname
        self.parameters = parameters
        self.metadata = FakeMetadata(defaults or {})

    def get_shortname(self):
        return self.shortname

    def get_parameter_value(self, parameter_name):
        return self.parameters.get(parameter_name)


class FakeZ2m(FakeAddon):
    def __init__(self, online):
        super().__init__('zigbee2mqtt')
        self.online = online

    def bridge_online(self):
        return self.online


def process(name, cmdline=None):
    return daemons.Process(name, cmdline or name)


class ServicesTestCase(unittest.TestCase):
    """Fakes the process list and the version commands; the network is real (loopback)."""

    def status(self, addons=(), processes=(), outputs=None):
        outputs = outputs or {}
        with (
            patch.object(daemons, 'list_processes', lambda: list(processes)),
            patch.object(daemons, 'shell_output', lambda cmd, include_stderr=False: outputs.get(cmd, '')),
        ):
            return {entry['id']: entry for entry in daemons.service_status(addons)}

    def listening_port(self):
        server = socket.create_server(('127.0.0.1', 0))
        self.addCleanup(server.close)
        return server.getsockname()[1]

    def closed_port(self):
        with socket.create_server(('127.0.0.1', 0)) as server:
            return server.getsockname()[1]


class TestShellOutput(unittest.TestCase):
    """Runs a real command."""

    def run_capturing_stderr(self, command):
        """Return the output and what the shell wrote to this process' stderr."""
        saved = os.dup(2)
        with tempfile.TemporaryFile() as captured:
            os.dup2(captured.fileno(), 2)
            try:
                output = daemons.shell_output(command)
            finally:
                os.dup2(saved, 2)
                os.close(saved)
            captured.seek(0)
            return output, captured.read()

    def test_missing_program_leaves_no_shell_error(self):
        self.assertEqual(('', b''), self.run_capturing_stderr('shng-no-such-program -V'))


class TestVisibility(ServicesTestCase):
    def test_nothing_configured_and_nothing_running_shows_no_row(self):
        self.assertEqual({}, self.status())

    def test_addon_without_need_shows_no_row(self):
        addons = [FakeAddon('knx', provider='IP Router', host='127.0.0.1', port=3671)]
        self.assertEqual({}, self.status(addons))

    def test_otbr_url_left_at_default_shows_no_row(self):
        url = 'http://localhost:8081'
        addons = [FakeAddon('matter', {'server_otbr_rest_url': url}, server_enabled=True, server_otbr_rest_url=url)]
        self.assertEqual({}, self.status(addons))

    def test_otbr_url_without_matter_server_shows_no_row(self):
        addons = [FakeAddon('matter', server_enabled=False, server_otbr_rest_url='http://127.0.0.1:1')]
        self.assertEqual({}, self.status(addons))

    def test_empty_otbr_url_shows_no_row(self):
        addons = [FakeAddon('matter', server_enabled=True, server_otbr_rest_url='')]
        self.assertEqual({}, self.status(addons))


class TestRunningLocally(ServicesTestCase):
    def test_running_without_any_addon_shows_row_with_version(self):
        entry = self.status(
            processes=[process('mosquitto')],
            outputs={'/usr/sbin/mosquitto -h|grep version': 'mosquitto version 2.0.18'},
        )['mqtt']
        self.assertEqual(('running', 'mosquitto v2.0.18', ''), (entry['state'], entry['detail'], entry['address']))
        self.assertEqual('SERVICES.MQTT_SUPPORT', entry['label'])

    def test_knxd_version(self):
        outputs = {'knxd -l?V|grep knxd': 'knxd 0.14.30:abc'}
        self.assertEqual('knxd v0.14.30', self.status(processes=[process('knxd')], outputs=outputs)['knx']['detail'])

    def test_eibd_and_knxd(self):
        entry = self.status(processes=[process('eibd'), process('knxd')])['knx']
        self.assertEqual('eibd and knxd', entry['detail'])

    def test_eibd_is_not_given_the_knxd_version(self):
        outputs = {'knxd -l?V|grep knxd': 'knxd 0.14.30:abc'}
        self.assertEqual('eibd', self.status(processes=[process('eibd')], outputs=outputs)['knx']['detail'])

    def test_without_version_output(self):
        self.assertEqual('owserver', self.status(processes=[process('owserver')])['onewire']['detail'])

    def test_version_with_leading_v_is_not_doubled(self):
        outputs = {'node-red --help|grep Node-RED': 'Node-RED v4.0.2'}
        entry = self.status(processes=[process('node-red')], outputs=outputs)['node_red']
        self.assertEqual('node-red v4.0.2', entry['detail'])

    def test_otbr_agent(self):
        self.assertEqual('running', self.status(processes=[process('otbr-agent')])['otbr']['state'])

    def test_ebusd(self):
        self.assertEqual('running', self.status(processes=[process('ebusd')])['ebus']['state'])

    def test_zigbee2mqtt_is_recognised_by_its_command_line(self):
        processes = [process('node', '/usr/bin/node /opt/zigbee2mqtt/index.js')]
        self.assertEqual('running', self.status(processes=processes)['zigbee2mqtt']['state'])

    def test_a_process_merely_mentioning_zigbee2mqtt_is_ignored(self):
        processes = [process('tail', 'tail -f /var/log/zigbee2mqtt.log')]
        self.assertEqual({}, self.status(processes=processes))


class TestConfiguredAddress(ServicesTestCase):
    def test_answering_address_is_reachable(self):
        port = self.listening_port()
        cases = {
            'knx': FakeAddon('knx', provider='knxd', host='127.0.0.1', port=port),
            'onewire': FakeAddon('onewire', host='127.0.0.1', port=port),
            'mqtt': FakeAddon('mqtt', broker_host='127.0.0.1', broker_port=port),
            'ebus': FakeAddon('ebus', host='127.0.0.1', port=port),
            'otbr': FakeAddon('matter', server_enabled=True, server_otbr_rest_url=f'http://127.0.0.1:{port}'),
        }
        for service, addon in cases.items():
            with self.subTest(service):
                entry = self.status([addon])[service]
                self.assertEqual(('reachable', f'127.0.0.1:{port}'), (entry['state'], entry['address']))

    def test_silent_address_is_inactive(self):
        port = self.closed_port()
        entry = self.status([FakeAddon('onewire', host='127.0.0.1', port=port)])['onewire']
        self.assertEqual(('inactive', f'127.0.0.1:{port}', ''), (entry['state'], entry['address'], entry['detail']))

    def test_one_silent_instance_makes_the_row_inactive(self):
        up, down = self.listening_port(), self.closed_port()
        addons = [FakeAddon('onewire', host='127.0.0.1', port=p) for p in (up, down)]
        entry = self.status(addons)['onewire']
        self.assertEqual(('inactive', f'127.0.0.1:{down}'), (entry['state'], entry['address']))

    def test_local_process_wins_over_a_silent_address(self):
        addon = FakeAddon('onewire', host='127.0.0.1', port=self.closed_port())
        self.assertEqual('running', self.status([addon], [process('owserver')])['onewire']['state'])


class TestReportedByPlugin(ServicesTestCase):
    def test_bridge_online_is_reachable(self):
        entry = self.status([FakeZ2m(True)])['zigbee2mqtt']
        self.assertEqual(('reachable', ''), (entry['state'], entry['address']))

    def test_bridge_offline_or_unheard_is_inactive(self):
        for online in (False, None):
            with self.subTest(online=online):
                self.assertEqual('inactive', self.status([FakeZ2m(online)])['zigbee2mqtt']['state'])


class TestLoadedAddons(unittest.TestCase):
    def test_plugins_and_modules_are_collected(self):
        plugin, module = FakeAddon('knx'), FakeAddon('mqtt')

        class Plugins:
            def return_plugins(self):
                return [plugin]

        class Modules:
            def return_modules(self):
                return ['mqtt', 'gone']

            def get_module(self, name: str):
                return module if name == 'mqtt' else None

        self.assertEqual([plugin, module], daemons.loaded_addons(Plugins(), Modules()))

    def test_missing_registries(self):
        self.assertEqual([], daemons.loaded_addons(None, None))


class TestEndpoint(ServicesTestCase):
    def test_services_returns_the_rows(self):
        class Sh:
            def get_basedir(self):
                return '.'

            def get_config_dir(self, name):
                return name

        class Module:
            _sh = Sh()

        with (
            patch.object(lib.plugin, '_plugins_instance', None),
            patch.object(lib.module, '_modules_instance', None),
            patch.object(daemons, 'list_processes', lambda: [process('ebusd')]),
            patch.object(daemons, 'shell_output', lambda cmd, include_stderr=False: ''),
        ):
            response = json.loads(str(ServerController(Module()).read('services')))
        self.assertEqual(['ebus'], [row['id'] for row in response['services']])


class TestSystemAccess(unittest.TestCase):
    def test_list_processes_contains_this_process(self):
        self.assertTrue(any('python' in p.cmdline.lower() or 'pytest' in p.cmdline for p in daemons.list_processes()))

    def test_shell_output_returns_stdout(self):
        self.assertEqual('hi\n', daemons.shell_output('echo hi'))

    def test_shell_output_can_include_stderr(self):
        self.assertIn('err', daemons.shell_output('echo err 1>&2', include_stderr=True))


if __name__ == '__main__':
    unittest.main(verbosity=2)
