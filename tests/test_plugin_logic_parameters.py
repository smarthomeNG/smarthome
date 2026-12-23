"""Plugins.get_logic_parameters() returns the logic parameters of all loaded plugins."""

import os
import tempfile
import unittest

from tests import common
from tests.mock.core import MockSmartHome

common.register_shng_log_levels()

SECTION = {'class_path': 'tests.fixture_logic_parameter_plugin', 'class_name': 'LogicParameterPlugin'}


class TestLogicParameters(unittest.TestCase):
    def setUp(self):
        self.sh = MockSmartHome()

    def plugins_from(self, content):
        with tempfile.TemporaryDirectory() as tmpdir:
            with open(os.path.join(tmpdir, 'plugin.yaml'), 'w') as f:
                f.write(content)
            return self.sh.with_plugins_from(os.path.join(tmpdir, 'plugin'))

    def test_empty_configuration_has_no_parameters(self):
        self.assertEqual({}, self.plugins_from('').get_logic_parameters())

    def test_parameters_of_the_only_plugin(self):
        section = ''.join(f'    {key}: {value}\n' for key, value in SECTION.items())

        parameters = self.plugins_from('fixture:\n' + section).get_logic_parameters()

        self.assertEqual(['fixture_listen', 'fixture_undefined'], list(parameters))
        self.assertEqual('str', parameters['fixture_listen']['type'])
        self.assertEqual('fixture_logic_parameter_plugin', parameters['fixture_listen']['plugin'])

    def test_plugins_loaded_and_unloaded_at_runtime(self):
        plugins = self.plugins_from('')

        self.assertTrue(plugins.load_plugin('fixture', SECTION))
        self.assertIn('fixture_listen', plugins.get_logic_parameters())
        self.assertTrue(plugins.unload_plugin('fixture'))
        self.assertEqual({}, plugins.get_logic_parameters())


if __name__ == '__main__':
    unittest.main()
