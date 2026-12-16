"""Tests for the interface address list the admin system info reports, run against this host's real interfaces."""

import ipaddress
import unittest

import tests.common  # noqa: F401  # sets up sys.path

from lib.utils import Utils
from modules.admin.api_system import interface_address_list


class TestInterfaceAddressList(unittest.TestCase):
    def test_lists_every_local_address(self):
        expected = {(entry.interface, str(entry.address), entry.prefixlen) for entry in Utils.get_interface_addresses()}

        self.assertEqual(
            expected, {(entry['interface'], entry['address'], entry['prefixlen']) for entry in interface_address_list()}
        )

    def test_default_route_address_first_per_family(self):
        result = interface_address_list()
        ipv4 = [entry['address'] for entry in result if ':' not in entry['address']]

        local = Utils.get_local_ipv4_address()
        if local not in ipv4:
            self.skipTest('host has no IPv4 default route')
        self.assertEqual(local, ipv4[0])

    def test_ipv4_before_ipv6(self):
        families = [':' in entry['address'] for entry in interface_address_list()]

        self.assertEqual(sorted(families), families)

    def test_global_before_private_per_family(self):
        primary = {Utils.get_local_ipv4_address(), Utils.get_local_ipv6_address()}
        for version in (4, 6):
            addresses = [
                ipaddress.ip_address(entry['address'])
                for entry in interface_address_list()
                if ipaddress.ip_address(entry['address']).version == version and entry['address'] not in primary
            ]
            private = [not address.is_global for address in addresses]

            self.assertEqual(sorted(private), private)


if __name__ == '__main__':
    unittest.main()
