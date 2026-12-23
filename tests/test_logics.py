#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
#########################################################################
# Copyright 2017-       Martin Sinn                         m.sinn@gmx.de
#########################################################################
#  This file is part of SmartHomeNG
#  https://github.com/smarthomeNG/smarthome
#  http://knx-user-forum.de/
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
#  along with SmartHomeNG If not, see <http://www.gnu.org/licenses/>.
#########################################################################

from . import common
import unittest
import logging
import shutil
import os
import tempfile

from lib.model.smartplugin import SmartPlugin
from lib.logic import Logics
# import lib.logic

from tests.mock.core import MockSmartHome


logger = logging.getLogger(__name__)


class TestLogics(unittest.TestCase):
    def test_00_begin(self):
        logger.warning('')
        logger.warning('=== Begin Logic Tests:')
        shutil.copy2(self.sh._logic_conf_basename + '.yaml.orig', self.sh._logic_conf_basename + '.yaml')

    def test_99_end(self):
        logger.warning('')
        logger.warning('Tidy up')
        logger.warning("remove '{}'".format(self.sh._logic_conf_basename + '.yaml'))
        os.remove(self.sh._logic_conf_basename + '.yaml')
        logger.warning("remove '{}'".format(self.sh._logic_conf_basename + '.yaml.bak'))
        os.remove(self.sh._logic_conf_basename + '.yaml.bak')
        logger.warning('=== End Logic Tests')

    def setUp(self):
        logger.warning('')
        self.sh = MockSmartHome()
        self._logics = Logics(self.sh, self.sh._logic_conf_basename, self.sh._env_logic_conf_basename)
        self.logics = Logics.get_instance()

    def test_01_defined_logics(self):

        logger.warning('----- Logic Test: test_01_defined_logics')
        logger.warning('Defined logics = {}'.format(str(self.logics.return_defined_logics())))

        # Trest defined logics
        self.assertTrue('logic1' in self.logics.return_defined_logics())
        self.assertTrue('logic2' in self.logics.return_defined_logics())
        self.assertTrue('logic3' in self.logics.return_defined_logics())

    def test_02_loaded_logics(self):

        logger.warning('----- Logic Test: test_02_loaded_logics')
        logger.warning('Loaded logics = {}'.format(str(self.logics.return_loaded_logics())))

        # Test loaded logics
        self.assertFalse('logic1' in self.logics.return_loaded_logics())
        self.assertTrue('logic2' in self.logics.return_loaded_logics())
        self.assertTrue('logic3' in self.logics.return_loaded_logics())
        # test loaded system logics
        self.assertTrue('env_init' in self.logics.return_loaded_logics())
        self.assertTrue('env_daily' in self.logics.return_loaded_logics())
        self.assertTrue('env_loc' in self.logics.return_loaded_logics())
        self.assertTrue('env_stat' in self.logics.return_loaded_logics())

    def test_03_return_logictype(self):

        logger.warning('----- Logic Test: test_03_return_logictype')

        self.assertEqual(self.logics.return_logictype('logic1'), 'None')
        self.assertEqual(self.logics.return_logictype('logic2'), 'Python')
        self.assertEqual(self.logics.return_logictype('logic3'), 'Blockly')

    def test_04_unload_logic(self):

        logger.warning('----- Logic Test: 04_test_unload_logic')
        self.assertTrue('logic2' in self.logics.return_loaded_logics())
        self.assertTrue(self.logics.unload_logic('logic2'))
        self.assertFalse(self.logics.unload_logic('logic2'))  # trying to unload a not loaded logic shoul return false

    def test_05_load_logic(self):

        logger.warning('----- Logic Test: 05_test_load_logic')
        self.assertTrue(self.logics.unload_logic('logic2'))
        self.assertFalse('logic2' in self.logics.return_loaded_logics())
        self.assertTrue(self.logics.load_logic('logic2'))
        self.assertTrue(
            self.logics.load_logic('logic2')
        )  # A loaded Logic can be reloaded this way (it is unloaded first)

    def test_06_update_and_read_section(self):

        logger.warning('----- Logic Test: test_06_update_and_read_section')
        fn = ['filename', 'logic_up.py', 'Test for section update']
        ct = ['crontab', 'init = Init', 'Execute at initialization']
        wi = [
            'watch_item',
            ['beleuchtung.automatik_wuerfel.onoff', 'fenster.bad.fenster_nord'],
            ['Ausführen wenn sich der Würfel ändert', 'Ausführen wenn das Fenster sich ändert'],
        ]
        self.logics.update_config_section(True, 'logic_up2', [fn, ct, wi])
        readback = self.logics.read_config_section('logic_up2')
        fnb = readback[0]
        ctb = readback[1]
        self.assertEqual(fn, fnb)
        self.assertEqual(ct, ctb)
        # self.assertEqual(wi,wib)          # accept missing comments until new ruamel.yaml API is checked
        self.assertEqual(len(readback), 3)

        logger.info('----- Logic Test: test_06_update_and_read_section - test2')
        # Test: hand lists as strings to update function
        fn = ['filename', 'logic_up2.py', 'Test for section update']
        ct = ['crontab', 'init = Init', 'Execute at initialization']
        wi = [
            'watchitem',
            ['beleuchtung.automatik_wuerfel.offon', 'fenster.bad.fenster_sued'],
            ['Ausführen wenn sich der Würfel ändert', 'Ausführen wenn das Fenster sich ändert'],
        ]
        wis = [wi[0], str(wi[1]), str(wi[2])]
        self.logics.update_config_section(True, 'logic_up2', [fn, ct, wis])
        readback = self.logics.read_config_section('logic_up2')
        fnb = readback[0]
        ctb = readback[1]
        self.assertEqual(fn, fnb)
        self.assertEqual(ct, ctb)
        # self.assertEqual(wi,wib)          # accept missing comments until new ruamel.yaml API is checked
        self.assertEqual(len(readback), 3)

        logger.info('----- Logic Test: test_06_update_and_read_section - test3')
        # Test: read non-existing section
        readback = self.logics.read_config_section('logic_up3')
        self.assertEqual(len(readback), 0)

    def test_07_empty_logic_section_does_not_crash(self):
        """
        An empty logic YAML section ('mylogic:' with nothing under it)
        parses to attributes=None. Logic.__init__() must check `attributes
        is not None`, not `attributes != 'None'` (the string) - the string
        comparison is True even when attributes really is None, reaching
        `for attribute in attributes:` with attributes=None instead of the
        intended "not configured correctly" error-log branch.
        """
        logger.warning('----- Logic Test: test_07_empty_logic_section_does_not_crash')
        from lib.logic import Logic

        logic = Logic(self.sh, 'empty_test_logic', None, self._logics)
        self.assertEqual(logic.id(), 'empty_test_logic')
        # _generate_bytecode() must not have run -- this is exactly the
        # signal _load_logic() checks via hasattr() to detect a load failure
        self.assertFalse(hasattr(logic, '_bytecode'))


if __name__ == '__main__':
    unittest.main(verbosity=2)


class TestLogicsWithoutConfigFile(unittest.TestCase):
    """The logic configuration can be created through the API when no logic.yaml exists yet."""

    def setUp(self):
        self.sh = MockSmartHome()
        self._tmp = tempfile.TemporaryDirectory(prefix='SHNG_logics.')
        self.addCleanup(self._tmp.cleanup)
        self.logics = Logics(self.sh, os.path.join(self._tmp.name, 'logic'), self.sh._env_logic_conf_basename)
        self.logics._logic_conf = os.path.join(self._tmp.name, 'logic.yaml')

    def test_first_section_can_be_written_and_read(self):
        entries = [['filename', 'first.py', 'comment'], ['crontab', 'init = Init', 'comment']]

        self.logics.update_config_section(True, 'first', entries)

        self.assertEqual(entries, self.logics.read_config_section('first'))

    def test_unreadable_config_is_not_overwritten(self):
        content = 'first:\n    filename: a.py\n    cycle: 1\n    cycle: 2\nsecond:\n    filename: b.py\n'
        with open(self.logics._logic_conf, 'w') as f:
            f.write(content)

        for change in (
            lambda: self.logics.update_config_section(True, 'third', [['filename', 'c.py', '']]),
            lambda: self.logics.set_config_section_key('second', 'enabled', False),
            lambda: self.logics.delete_logic('second'),
        ):
            with self.assertRaisesRegex(ValueError, 'cycle'):
                change()
            with open(self.logics._logic_conf) as f:
                self.assertEqual(content, f.read())
