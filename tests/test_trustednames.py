#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""Tests for lib/trustednames.py: which host names and origins belong to the local network."""

import logging
import unittest

from lib.trustednames import MAX_REPORTED_NAMES, TrustedNames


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


class TestReport(_Base):
    def test_each_name_is_reported_once(self):
        with self.assertLogs(self.logger, 'WARNING') as logs:
            for _ in range(3):
                self.names.report('evil.example', 'websocket')
            self.names.report('other.example', 'websocket')

        self.assertEqual(2, len(logs.output))
        self.assertIn('evil.example', logs.output[0])
        self.assertIn('websocket', logs.output[0])

    def test_number_of_reports_is_limited(self):
        with self.assertLogs(self.logger, 'WARNING') as logs:
            for i in range(MAX_REPORTED_NAMES + 50):
                self.names.report(f'{i}.example', 'websocket')

        self.assertEqual(MAX_REPORTED_NAMES, len(logs.output))

    def test_control_characters_and_long_names_do_not_reach_the_log(self):
        with self.assertLogs(self.logger, 'WARNING') as logs:
            self.names.report('a\nb' + 'x' * 5000, 'websocket')

        self.assertNotIn('\n', logs.output[0])
        self.assertLess(len(logs.output[0]), 1000)


if __name__ == '__main__':
    unittest.main()
