#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""Tests for local address reporting by modules/http."""

import os
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import tests.common as common

common.register_shng_log_levels()

from modules.http import Http


class TestLocalIPAddress(unittest.TestCase):
    def make_http(self, ip):
        http = object.__new__(Http)
        http._ip = ip
        http._local_ip = None
        http._get_local_ip_address = Mock(return_value='192.0.2.10')
        return http

    def test_wildcard_bind_reports_and_caches_interface_ip(self):
        http = self.make_http('0.0.0.0')

        self.assertEqual('192.0.2.10', http.get_local_ip_address())
        self.assertEqual('192.0.2.10', http.get_local_ip_address())
        self.assertEqual('0.0.0.0', http._ip)
        http._get_local_ip_address.assert_called_once_with()

    def test_explicit_bind_ip_is_returned_without_lookup(self):
        http = self.make_http('192.0.2.20')

        self.assertEqual('192.0.2.20', http.get_local_ip_address())
        http._get_local_ip_address.assert_not_called()

    def test_wildcard_bind_falls_back_to_loopback_if_lookup_fails(self):
        http = self.make_http('0.0.0.0')
        http._get_local_ip_address.return_value = None

        self.assertEqual('127.0.0.1', http.get_local_ip_address())


if __name__ == '__main__':
    unittest.main()
