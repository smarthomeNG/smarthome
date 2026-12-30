"""The sample plugin with real items, the real plugin loader and the demo device."""

import json
import os
import tempfile
import threading
import unittest
from types import SimpleNamespace
from unittest import mock

from tests.sdp_harness import load_plugin

from dev.sample_plugin.device import DemoDevice, DeviceError
from dev.sample_plugin.webif import WebInterface

SHNG_DIR = os.path.realpath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
ITEMS = """
dev:
    switch:
        type: bool
        sample_value: switch
    temperature:
        type: num
        sample_value: temperature
    other:
        type: num
"""


class SamplePluginTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.rig = load_plugin(
            self._tmp.name, 'dev.sample_plugin', 'SamplePlugin', ITEMS, params={'host': 'demo', 'cycle': 30}
        )
        self.plugin = self.rig.plugin
        self.device: DemoDevice = self.plugin._device
        self.switch = self.rig.item('dev.switch')
        self.temperature = self.rig.item('dev.temperature')
        self.plugin.run()
        self.addCleanup(self.plugin.stop)

    def poll(self):
        self.rig.job('poll').fire()

    def device_state(self) -> dict:
        """State of the device, read past the plugin."""
        return dict(self.device._state)


class TestPolling(SamplePluginTestCase):
    def test_poll_sets_items_to_device_values(self):
        self.device._state.update(switch=True, temperature=23.5)

        self.poll()

        self.assertIs(self.switch(), True)
        self.assertEqual(23.5, self.temperature())

    def test_polled_values_are_not_sent_back(self):
        self.device._state['switch'] = True
        with mock.patch.object(self.device, 'write', wraps=self.device.write) as write:
            self.poll()

        write.assert_not_called()

    def test_items_without_attribute_are_not_registered(self):
        self.assertEqual({self.switch, self.temperature}, set(self.plugin.get_item_list()))


class TestSending(SamplePluginTestCase):
    def test_item_change_reaches_device(self):
        self.switch(True, 'test')

        self.assertIs(self.device_state()['switch'], True)

    def test_read_only_value_is_not_sent(self):
        self.device._state['temperature'] = 20.0

        self.temperature(99, 'test')

        self.assertEqual(20.0, self.device_state()['temperature'])

    def test_stopped_plugin_sends_nothing(self):
        self.plugin.stop()

        self.switch(True, 'test')

        self.assertIs(self.device_state()['switch'], False)


class TestDeviceOffline(SamplePluginTestCase):
    def warnings(self) -> list[str]:
        return [text for text in self.rig.logs.messages() if 'does not answer' in text]

    def test_items_keep_their_values(self):
        self.device._state['temperature'] = 23.5
        self.poll()
        self.device.reachable = False
        self.device._state['temperature'] = 5.0

        self.poll()

        self.assertEqual(23.5, self.temperature())

    def test_offline_is_logged_once(self):
        self.device.reachable = False

        self.poll()
        self.poll()

        self.assertEqual(1, len(self.warnings()))

    def test_plugin_recovers(self):
        self.device.reachable = False
        self.poll()
        self.device.reachable = True
        self.device._state['temperature'] = 18.0

        self.poll()

        self.assertEqual(18.0, self.temperature())
        self.assertIs(self.plugin.online, True)

    def test_writing_does_not_raise(self):
        self.device.reachable = False

        self.switch(True, 'test')

        self.assertIs(self.plugin.online, False)


class TestLifecycle(SamplePluginTestCase):
    def test_stop_removes_job_and_connection(self):
        self.poll()

        self.plugin.stop()

        self.assertEqual({}, self.rig.plugin_jobs())
        self.assertFalse(self.device.connected)

    def test_plugin_works_after_restart(self):
        self.plugin.stop()
        self.plugin.run()
        self.device._state['temperature'] = 19.0

        self.poll()

        self.assertEqual(19.0, self.temperature())

    def test_values_read_while_stopping_are_discarded(self):
        reading, stopped = threading.Event(), threading.Event()
        self.device._state['temperature'] = 30.0
        read = self.device.read

        def slow_read():
            values = read()
            reading.set()
            self.assertTrue(stopped.wait(5))
            return values

        with mock.patch.object(self.device, 'read', slow_read):
            poll = threading.Thread(target=self.poll)
            poll.start()
            self.assertTrue(reading.wait(5))
            self.plugin.alive = False
            stopped.set()
            poll.join(5)

        self.assertFalse(poll.is_alive())
        self.assertNotEqual(30.0, self.temperature())

    def test_removed_item_gets_no_values(self):
        self.plugin.remove_item(self.temperature)
        self.plugin.run()
        self.device._state['temperature'] = 12.0

        self.poll()

        self.assertNotEqual(12.0, self.temperature())


class TestWebInterface(SamplePluginTestCase):
    def setUp(self):
        super().setUp()
        http = os.path.join(SHNG_DIR, 'modules', 'http', 'webif')
        self.plugin.mod_http = SimpleNamespace(
            gtemplates_dir=os.path.join(http, 'gtemplates'), gstatic_dir=os.path.join(http, 'gstatic')
        )
        with mock.patch('lib.model.smartplugin.Modules'):
            self.webif = WebInterface(os.path.join(SHNG_DIR, 'dev/sample_plugin', 'webif'), self.plugin)

    def test_page_lists_the_items(self):
        self.temperature(21.5, 'test')

        page = self.webif.index()

        self.assertIn('id="dev.temperature_value">21.5<', page)
        self.assertNotIn('dev.other', page)

    def test_item_values_are_escaped(self):
        with mock.patch.object(self.webif, '_item_values', return_value={'dev.x': '<script>'}):
            page = self.webif.index()

        self.assertIn('&lt;script&gt;', page)

    def test_update_returns_current_values(self):
        self.poll()

        data = json.loads(self.webif.get_data_html('items'))

        self.assertIs(data['online'], True)
        self.assertEqual(self.temperature(), data['items']['dev.temperature'])


class TestDemoDevice(unittest.TestCase):
    def test_access_without_connection_fails(self):
        with self.assertRaises(DeviceError):
            DemoDevice('demo').read()

    def test_only_writable_values_can_be_written(self):
        device = DemoDevice('demo')
        device.connect()

        with self.assertRaises(DeviceError):
            device.write('temperature', 1)
