#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""Tests for the redirection of '/' in modules/http, driven by real requests on the http, https and services ports."""

import http.client
import logging
import os
import ssl
import sys
import tempfile
import threading
import unittest
from collections import OrderedDict

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import tests.common as common

common.register_shng_log_levels()

import cherrypy
from cheroot.ssl.builtin import BuiltinSSLAdapter
from cheroot.wsgi import Server

from modules.http import Http, ModuleApp

TIMEOUT = 5


class TestStartUrl(unittest.TestCase):
    """ModuleApp behind one server each for http, https and services."""

    def setUp(self):
        self.http = object.__new__(Http)
        self.http.logger = logging.getLogger('modules.http.test')
        self.http._applications = OrderedDict(admin={})
        self.http._showpluginlist = True
        self.http._showservicelist = True

        cert_dir = tempfile.TemporaryDirectory()
        self.addCleanup(cert_dir.cleanup)
        cert_file = os.path.join(cert_dir.name, 'shng.cer')
        key_file = os.path.join(cert_dir.name, 'shng.key')
        self.http.get_local_hostname = lambda: 'localhost'
        self.http.get_local_ip_address = lambda: '127.0.0.1'
        self.http._generate_self_signed_cert(cert_file, key_file)

        app = cherrypy.Application(ModuleApp(self.http, 'admin'), '')
        self.http._port = self.start_server(app)
        self.http._tls_port = self.start_server(app, BuiltinSSLAdapter(cert_file, key_file))
        self.http._servicesport = self.start_server(app)

    def start_server(self, app, ssl_adapter=None):
        """Serve ``app`` on a free local port until the test ends; return the port."""
        server = Server(('127.0.0.1', 0), app, numthreads=1)
        server.ssl_adapter = ssl_adapter
        server.prepare()
        thread = threading.Thread(target=server.serve, daemon=True)
        thread.start()
        self.addCleanup(thread.join, TIMEOUT)
        self.addCleanup(server.stop)
        return server.bind_addr[1]

    def get_root(self, port, tls=False):
        """Return the body of '/' on ``port``."""
        if tls:
            context = ssl._create_unverified_context()
            connection = http.client.HTTPSConnection('127.0.0.1', port, timeout=TIMEOUT, context=context)
        else:
            connection = http.client.HTTPConnection('127.0.0.1', port, timeout=TIMEOUT)
        self.addCleanup(connection.close)
        connection.request('GET', '/', headers={'Connection': 'close'})
        response = connection.getresponse()
        self.assertEqual(200, response.status)
        return response.read().decode()

    def test_http_port_leads_to_starturl(self):
        self.assertIn('URL=/admin"', self.get_root(self.http._port))

    def test_https_port_leads_to_starturl(self):
        self.assertIn('URL=/admin"', self.get_root(self.http._tls_port, tls=True))

    def test_services_port_leads_to_service_list(self):
        self.assertIn('URL=/services"', self.get_root(self.http._servicesport))

    def test_services_port_is_empty_without_service_list(self):
        self.http._showservicelist = False
        self.assertEqual('', self.get_root(self.http._servicesport))

    def test_shared_port_leads_to_starturl(self):
        self.http._servicesport = self.http._port
        self.assertIn('URL=/admin"', self.get_root(self.http._port))


if __name__ == '__main__':
    unittest.main()
