"""
Tests for modules/admin/api_config.py's ConfigController.apply_live_params() - options of
etc/smarthome.yaml flagged `live: True` in modules/core/module.yaml take effect on the
running core when saved from the admin UI; all other options need a restart.
"""

import io
import json
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from . import common

common.register_shng_log_levels()

from lib.trustednames import NamePolicy, UnknownNames
from modules.admin.api_config import ConfigController


class _FakeSh:
    def get_basedir(self):
        return common.BASE

    def get_config_dir(self, name):
        return common.BASE + '/' + name


class _FakeShWithEtc(_FakeSh):
    def __init__(self, etc_dir):
        self._etc_dir = etc_dir

    def get_config_file(self, base):
        return os.path.join(self._etc_dir, base + '.yaml')


class _FakeModule:
    def __init__(self, sh):
        self._sh = sh


class TestApplyLiveParams(unittest.TestCase):
    def setUp(self):
        self.sh = _FakeSh()
        self.controller = ConfigController(_FakeModule(self.sh))

    def test_live_bool_is_applied(self):
        self.controller.apply_live_params({'allow_system_power': True})
        self.assertIs(self.sh._allow_system_power, True)

    def test_live_bool_given_as_text_is_converted(self):
        self.controller.apply_live_params({'allow_system_power': 'yes'})
        self.assertIs(self.sh._allow_system_power, True)

    def test_settings_for_access_by_names_are_applied_and_reset(self):
        self.controller.apply_live_params({'allowed_names': 'pi.example', 'unknown_names': 'reject'})
        self.assertEqual(NamePolicy(frozenset({'pi.example'}), UnknownNames.REJECT), self._name_policy())
        self.controller.apply_live_params({})
        self.assertEqual(NamePolicy(), self._name_policy())

    def _name_policy(self):
        settings = vars(self.sh)
        return NamePolicy.from_config(settings['_allowed_names'], settings['_unknown_names'])

    def test_live_str_and_num_are_applied(self):
        self.controller.apply_live_params({'pip_command': 'python3 -m pip', 'db_query_timeout': 30})
        self.assertEqual(self.sh._pip_command, 'python3 -m pip')
        self.assertEqual(self.sh._db_query_timeout, 30)

    def test_options_not_flagged_live_are_ignored(self):
        self.controller.apply_live_params({'use_conditional_triggers': 'true', 'tz': 'Europe/Berlin'})
        self.assertFalse(hasattr(self.sh, '_use_conditional_triggers'))
        self.assertFalse(hasattr(self.sh, '_tz'))

    def test_removed_live_option_reverts_to_its_default(self):
        self.sh._allow_system_power = True
        self.controller.apply_live_params({})
        self.assertIs(self.sh._allow_system_power, False)

    def test_removed_live_option_without_default_becomes_unset(self):
        self.sh._pip_command = 'python3 -m pip'
        self.controller.apply_live_params({})
        self.assertFalse(hasattr(self.sh, '_pip_command'))


class TestUnreadableConfigIsNotOverwritten(unittest.TestCase):
    """Saving the core configuration changes no file at all if one of them cannot be parsed."""

    FILES = {
        'smarthome.yaml': 'default_language: de\n',
        'holidays.yaml': 'location:\n    country: DE\n',
        'module.yaml': 'http:\n    module_name: http\nadmin:\n    module_name: admin\n',
    }
    HOLIDAYS = {'holidays_country': 'AT', 'holidays_province': '', 'holidays_state': None}

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.controller = ConfigController(_FakeModule(_FakeShWithEtc(self._tmp.name)))

    def _assert_nothing_saved(self, broken):
        files = {**self.FILES, broken: 'a: 1\nduplicate: 1\nduplicate: 2\n'}
        for name, text in files.items():
            with open(os.path.join(self._tmp.name, name), 'w') as f:
                f.write(text)
        holidays = {**self.HOLIDAYS, **{f'holidays_custom{i}': '' for i in range(1, 6)}}
        body = json.dumps({'common': {'data': {**holidays, 'tz': 'Europe/Vienna'}}}).encode()
        request = SimpleNamespace(headers={'Content-Length': len(body)}, body=io.BytesIO(body))

        with patch('modules.admin.api_config.cherrypy.request', request):
            with self.assertRaisesRegex(ValueError, 'duplicate'):
                self.controller.update('core')

        for name, text in files.items():
            with open(os.path.join(self._tmp.name, name)) as f:
                self.assertEqual(text, f.read(), name)

    def test_unreadable_smarthome_yaml(self):
        self._assert_nothing_saved('smarthome.yaml')

    def test_unreadable_module_yaml(self):
        self._assert_nothing_saved('module.yaml')

    def test_unreadable_holidays_yaml(self):
        self._assert_nothing_saved('holidays.yaml')


class TestReadSection(unittest.TestCase):
    """GET /api/config/<section>"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.module_yaml = os.path.join(tmp.name, 'module.yaml')
        for name in ('smarthome', 'holidays'):
            with open(os.path.join(tmp.name, name + '.yaml'), 'w') as f:
                f.write('tz: Europe/Berlin\n')
        self.controller = ConfigController(_FakeModule(_FakeShWithEtc(tmp.name)))

    def _read_mqtt(self, module_yaml):
        with open(self.module_yaml, 'w') as f:
            f.write(module_yaml)
        section = json.loads(self.controller.read('mqtt') or '{}')
        self.assertEqual(section, json.loads(self.controller.read() or '{}')['mqtt'])
        self.assertIn('parameters', section['meta'])
        return section['data']

    def test_mqtt_section(self):
        self.assertEqual(
            {'module_name': 'mqtt', 'broker_port': 1884, 'enabled': False},
            self._read_mqtt('mqtt:\n    module_name: mqtt\n    broker_port: 1884\n    enabled: false\n'),
        )

    def test_mqtt_is_enabled_by_default(self):
        self.assertEqual({'module_name': 'mqtt', 'enabled': True}, self._read_mqtt('mqtt:\n    module_name: mqtt\n'))
