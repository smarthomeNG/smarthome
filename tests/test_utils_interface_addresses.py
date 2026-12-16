"""Tests for the local interface address helpers of lib.utils, run against this host's real interfaces."""

import ipaddress
import socket
import tempfile
import unittest
import unittest.mock

import psutil

from lib.utils import Utils


def _psutil_addresses(family: socket.AddressFamily) -> set[tuple[str, str]]:
    """(interface, address) pairs psutil reports for ``family``."""
    return {
        (name, entry.address)
        for name, entries in psutil.net_if_addrs().items()
        for entry in entries
        if entry.family == family
    }


class TestGetInterfaceAddresses(unittest.TestCase):
    def test_unfiltered_lists_every_inet_address(self):
        result = Utils.get_interface_addresses(include_loopback=True, include_link_local=True, include_temporary=True)

        self.assertEqual(
            _psutil_addresses(socket.AF_INET) | _psutil_addresses(socket.AF_INET6),
            {(entry.interface, str(entry.address)) for entry in result},
        )

    def test_default_leaves_out_loopback_and_link_local(self):
        result = Utils.get_interface_addresses()

        if all(entry.address.is_loopback for entry in result):
            self.skipTest('host has no address besides loopback')
        self.assertFalse([entry for entry in result if entry.address.is_loopback or entry.address.is_link_local])

    def test_family_filter(self):
        result = Utils.get_interface_addresses(socket.AF_INET, include_loopback=True)

        self.assertTrue(result)
        self.assertTrue(all(isinstance(entry.address, ipaddress.IPv4Address) for entry in result))

    def test_loopback_prefixlen(self):
        result = Utils.get_interface_addresses(socket.AF_INET, include_loopback=True)

        self.assertIn(8, [entry.prefixlen for entry in result if str(entry.address) == '127.0.0.1'])

    def test_falls_back_to_loopback_when_nothing_else(self):
        """A host whose only other address is link-local reports its loopback address."""
        snic = type(next(iter(psutil.net_if_addrs().values()))[0])
        interfaces = {
            'lo': [snic(socket.AF_INET, '127.0.0.1', '255.0.0.0', None, None)],
            'eth0': [snic(socket.AF_INET, '169.254.3.4', '255.255.0.0', None, None)],
        }
        with unittest.mock.patch('psutil.net_if_addrs', return_value=interfaces):
            result = Utils.get_interface_addresses(socket.AF_INET)

        self.assertEqual([('lo', '127.0.0.1')], [(entry.interface, str(entry.address)) for entry in result])

    def test_link_local_ipv6_keeps_scope(self):
        result = Utils.get_interface_addresses(socket.AF_INET6, include_link_local=True)

        scoped = [entry for entry in result if entry.address.is_link_local]
        if not scoped:
            self.skipTest('host has no IPv6 link-local address')
        self.assertTrue(all(entry.address.scope_id for entry in scoped))

    def test_leaves_out_temporary_ipv6(self):
        """Linux marks privacy-extension addresses as temporary (flag 0x01) in /proc/net/if_inet6."""
        snic = type(next(iter(psutil.net_if_addrs().values()))[0])
        interfaces = {
            'eth0': [
                snic(socket.AF_INET6, '2001:db8::1', 'ffff:ffff:ffff:ffff::', None, None),
                snic(socket.AF_INET6, '2001:db8::2', 'ffff:ffff:ffff:ffff::', None, None),
            ]
        }
        if_inet6 = (
            '20010db8000000000000000000000001 02 40 00 80     eth0\n'
            '20010db8000000000000000000000002 02 40 00 01     eth0\n'
        )
        with tempfile.NamedTemporaryFile('w', suffix='if_inet6') as proc_file:
            proc_file.write(if_inet6)
            proc_file.flush()
            with (
                unittest.mock.patch('psutil.net_if_addrs', return_value=interfaces),
                unittest.mock.patch('lib.utils._PROC_IF_INET6', proc_file.name),
            ):
                default = Utils.get_interface_addresses(socket.AF_INET6)
                with_temporary = Utils.get_interface_addresses(socket.AF_INET6, include_temporary=True)

        self.assertEqual(['2001:db8::1'], [str(entry.address) for entry in default])
        self.assertEqual(['2001:db8::1', '2001:db8::2'], [str(entry.address) for entry in with_temporary])


class TestAddressListWrappers(unittest.TestCase):
    def test_ipv4_list_leaves_out_loopback(self):
        addresses = Utils.get_all_local_ipv4_addresses()

        if addresses == ['127.0.0.1']:
            self.skipTest('host has no IPv4 address besides loopback')
        self.assertNotIn('127.0.0.1', addresses)

    def test_ipv4_list_with_loopback(self):
        self.assertIn('127.0.0.1', Utils.get_all_local_ipv4_addresses(include_loopback=True))

    def test_ipv6_list_with_loopback(self):
        if not _psutil_addresses(socket.AF_INET6):
            self.skipTest('host has no IPv6')
        self.assertIn('::1', Utils.get_all_local_ipv6_addresses(include_loopback=True))

    def test_addressfamily_accepts_socket_constants(self):
        self.assertEqual(
            Utils.get_all_local_ipv6_addresses(), Utils.get_all_addresses_for_addressfamily(socket.AF_INET6)
        )
        self.assertEqual(
            Utils.get_all_local_ipv4_addresses(), Utils.get_all_addresses_for_addressfamily(socket.AF_INET)
        )


class TestLocalAddress(unittest.TestCase):
    def test_ipv4_is_a_local_address(self):
        local = Utils.get_local_ipv4_address()

        self.assertIn(local, Utils.get_all_local_ipv4_addresses(include_loopback=True))

    def test_ipv6_is_a_local_address(self):
        if not _psutil_addresses(socket.AF_INET6):
            self.skipTest('host has no IPv6')
        local = Utils.get_local_ipv6_address()

        self.assertIn(local, Utils.get_all_local_ipv6_addresses(include_loopback=True))


if __name__ == '__main__':
    unittest.main()
