#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""Tests for lib/trustednames.py: which host names and origins belong to the local network."""

import logging
import os
import unittest

from ruamel.yaml import YAML

import tests.common as common
from lib.trustednames import DEFAULT_UNKNOWN_NAMES, MAX_REPORTED_NAMES, NamePolicy, TrustedNames, UnknownNames


class _Base(unittest.TestCase):
    def setUp(self):
        self.logger = logging.getLogger('test.trustednames')
        self.names = TrustedNames(self.logger, ['Pi.example.org'])


class TestHost(_Base):
    def test_trusted(self):
        for host in (
            '192.168.1.2:8383',
            '127.0.0.1',
            '[::1]:8383',
            '[2001:4860::1]:8383',
            '203.0.113.5',
            'localhost:8383',
            'smarthome',
            'smarthome.local:8383',
            'smarthome.lan',
            'smarthome.home.arpa',
            'SmartHome.Internal.',
            'pi.example.org:8383',
            '',
            None,
        ):
            with self.subTest(host=host):
                self.assertTrue(self.names.trusts_host(host))

    def test_untrusted(self):
        for host in (
            'evil.example',
            'evil.example:8383',
            'smarthome.fritz.box',
            'local.evil.example',
            'evillan.example',
            '192.168.1.2.evil.example',
            'sub.pi.example.org',
            '[broken',
        ):
            with self.subTest(host=host):
                self.assertFalse(self.names.trusts_host(host))


class TestOrigin(_Base):
    def test_trusted(self):
        for origin in (
            None,
            'http://192.168.1.2',
            'https://10.0.0.1:8443',
            'http://[fd00::1]',
            'http://smarthome',
            'http://smarthome.local:8080',
            'https://pi.example.org',
        ):
            with self.subTest(origin=origin):
                self.assertTrue(self.names.trusts_origin(origin, '192.168.1.3:2424'))

    def test_untrusted(self):
        for origin in ('https://evil.example', 'http://8.8.8.8', 'null', 'file://', '', 'http://[broken'):
            with self.subTest(origin=origin):
                self.assertFalse(self.names.trusts_origin(origin, '192.168.1.3:2424'))

    def test_public_address_is_trusted_if_the_server_is_reached_by_it(self):
        self.assertTrue(self.names.trusts_origin('http://[2a02:db8::5]', '[2a02:db8::5]:2424'))

    def test_public_name_is_not_trusted_even_if_the_server_is_reached_by_it(self):
        self.assertFalse(self.names.trusts_origin('http://evil.example:2424', 'evil.example:2424'))


class TestConfiguredNames(unittest.TestCase):
    def setUp(self):
        self.logger = logging.getLogger('test.trustednames')

    def _names(self, allowed):
        return TrustedNames(self.logger, [], lambda: NamePolicy.from_config(allowed, 'reject'))

    def test_names_and_urls_in_any_notation_are_trusted(self):
        for allowed in (
            ['smarthome.fritz.box'],
            ['SmartHome.Fritz.Box.'],
            ['http://smarthome.fritz.box:8383/admin'],
            [None, '', 'smarthome.fritz.box:8383'],
            'other.example, smarthome.fritz.box',
            'smarthome.fritz.box',
        ):
            with self.subTest(allowed=allowed):
                names = self._names(allowed)
                self.assertTrue(names.trusts_host('smarthome.fritz.box:8383'))
                self.assertTrue(names.trusts_origin('https://smarthome.fritz.box', None))
                self.assertFalse(names.trusts_host('evil.example'))
                self.assertFalse(names.trusts_host('sub.smarthome.fritz.box'))

    def test_public_address_is_trusted_as_origin(self):
        for allowed, origin in ((['8.8.8.8'], 'http://8.8.8.8'), (['2001:4860::1'], 'http://[2001:4860::1]:80')):
            with self.subTest(allowed=allowed):
                self.assertTrue(self._names(allowed).trusts_origin(origin, '192.168.1.3'))

    def test_entries_without_a_name_allow_nothing(self):
        for allowed in (None, '', [], [None, '', 'null://'], 5):
            with self.subTest(allowed=allowed):
                names = self._names(allowed)
                self.assertFalse(names.trusts_host('evil.example'))
                self.assertFalse(names.trusts_origin('null', None))

    def test_added_names_are_trusted(self):
        names = self._names([])
        names.add_names(['wss://visu.example.org:2425', ''])
        self.assertTrue(names.trusts_origin('https://visu.example.org', None))
        self.assertFalse(names.trusts_origin('https://evil.example', None))

    def test_changed_settings_are_effective_immediately(self):
        policy = NamePolicy.from_config([], 'reject')
        names = TrustedNames(self.logger, [], lambda: policy)
        self.assertFalse(names.admits_host('pi.example', 'api'))
        policy = NamePolicy.from_config(['pi.example'], 'reject')
        self.assertTrue(names.admits_host('pi.example', 'api'))


class TestUnknownNames(unittest.TestCase):
    def setUp(self):
        self.logger = logging.getLogger('test.trustednames')

    def _names(self, unknown):
        return TrustedNames(self.logger, [], lambda: NamePolicy.from_config([], unknown))

    def test_reject(self):
        names = self._names('reject')
        with self.assertLogs(self.logger, 'WARNING') as logs:
            self.assertFalse(names.admits_host('smarthome.fritz.box:8383', 'api'))
            self.assertFalse(names.admits_origin('null', None, 'websocket'))
        self.assertIn('rejected', logs.output[0])
        self.assertIn("add 'smarthome.fritz.box' to allowed_names", logs.output[0])
        self.assertNotIn('allowed_names', logs.output[1])

    def test_reject_admits_trusted_and_missing_names(self):
        names = self._names('reject')
        with self.assertNoLogs(self.logger, 'WARNING'):
            for host in ('192.168.1.2:8383', '203.0.113.5', '[::1]', 'smarthome', None):
                self.assertTrue(names.admits_host(host, 'api'))
            for origin in ('http://192.168.1.2', 'http://smarthome.local', None):
                self.assertTrue(names.admits_origin(origin, None, 'websocket'))

    def test_warn(self):
        names = self._names('warn')
        with self.assertLogs(self.logger, 'WARNING'):
            self.assertTrue(names.admits_host('evil.example', 'api'))

    def test_ignore(self):
        names = self._names('ignore')
        with self.assertNoLogs(self.logger, 'WARNING'):
            self.assertTrue(names.admits_host('evil.example', 'api'))

    def test_invalid_value_uses_the_default(self):
        for value in ('block', None, False):
            with self.subTest(value=value):
                self.assertIs(DEFAULT_UNKNOWN_NAMES, NamePolicy.from_config([], value).unknown)

    def test_rejection_is_logged_after_a_warning_for_the_same_name(self):
        unknown = 'warn'
        names = TrustedNames(self.logger, [], lambda: NamePolicy.from_config([], unknown))
        with self.assertLogs(self.logger, 'WARNING') as logs:
            names.admits_host('evil.example', 'api')
            unknown = 'reject'
            names.admits_host('evil.example', 'api')
        self.assertEqual(2, len(logs.output))

    def test_module_yaml_declares_the_same_values_and_default(self):
        with open(os.path.join(common.BASE, 'modules', 'core', 'module.yaml')) as f:
            declared = YAML(typ='safe').load(f)['parameters']['unknown_names']
        self.assertEqual(sorted(UnknownNames), sorted(declared['valid_list']))
        self.assertEqual(DEFAULT_UNKNOWN_NAMES, declared['default'])


class TestReport(_Base):
    def test_each_name_is_reported_once(self):
        with self.assertLogs(self.logger, 'WARNING') as logs:
            for _ in range(3):
                self.names.admits_host('evil.example', 'websocket')
            self.names.admits_host('other.example', 'websocket')

        self.assertEqual(2, len(logs.output))
        self.assertIn('evil.example', logs.output[0])
        self.assertIn('websocket', logs.output[0])

    def test_number_of_reports_is_limited(self):
        with self.assertLogs(self.logger, 'WARNING') as logs:
            for i in range(MAX_REPORTED_NAMES + 50):
                self.names.admits_host(f'{i}.example', 'websocket')

        self.assertEqual(MAX_REPORTED_NAMES, len(logs.output))

    def test_control_characters_and_long_names_do_not_reach_the_log(self):
        with self.assertLogs(self.logger, 'WARNING') as logs:
            self.names.admits_host('a\nb.' + 'x' * 5000, 'websocket')

        self.assertNotIn('\n', logs.output[0])
        self.assertLess(len(logs.output[0]), 1000)


if __name__ == '__main__':
    unittest.main()
