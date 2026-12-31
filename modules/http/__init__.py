#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
#########################################################################
#  Copyright 2016-2017  Martin Sinn                       m.sinn@gmx.de
#########################################################################
#  This file is part of SmartHomeNG.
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
#  along with SmartHomeNG.  If not, see <http://www.gnu.org/licenses/>.
#########################################################################


import datetime
import ipaddress
import logging
import os
import time
import threading
from collections import OrderedDict
from collections.abc import Callable

import cherrypy
from cherrypy.lib.auth_basic import basic_auth
from jinja2 import Environment, FileSystemLoader
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from lib.utils import Utils
from lib.model.module import Module


class CherryPyFilter(logging.Filter):
    """
    This class builds a filter to be used in logging.yaml to configure logging

    Returning True tells logging to suppress this logentry,
    whereas False will include the record into further processing and eventual output
    """

    def __init__(self, name=''):
        pass

    def filter(self, record):

        if record.name != 'cherrypy.error':
            return True

        if record.msg[0] == '[':
            record.msg = 'CherryPy ' + record.msg[22:].strip()

        if record.msg.startswith('CherryPy ENGINE Error in HTTPServer.tick') and record.msg.endswith(
            'OSError: [Errno 0] Error'
        ):
            return False

        return True


def login(
    realm: str, checkpassword: Callable[[str, str, str], bool], session_user: Callable[[], str | None] | None = None
) -> None:
    """
    CherryPy tool: let a request pass that belongs to a session or has valid basic auth credentials

    :param realm: basic auth realm
    :param checkpassword: called with realm, user and password; returns True if they are valid
    :param session_user: returns the user of the request's session, None if there is none
    :raises cherrypy.HTTPError: 401 if the request has neither
    """
    user = session_user() if session_user else None
    if user:
        cherrypy.serving.request.login = user
        return
    basic_auth(realm, checkpassword)


cherrypy.tools.shng_login = cherrypy.Tool('before_handler', login, priority=1)


class Http(Module):
    version = '1.9.1'
    _shortname = ''
    _longname = 'CherryPy http module for SmartHomeNG'

    _applications = OrderedDict()
    _services = OrderedDict()
    _session_check: Callable[[], str | None] | None = None  # see set_session_check()
    _webif_mounts: set[str] = set()  # mount points of the web interfaces that use the global login
    _service_mounts: set[str] = set()  # mount points of the services that use the global service login

    _port = None
    _servicesport = None

    _visu_plugin = None
    _visuport = None

    _hostmap = {}
    _hostmap_webifs = {}
    _hostmap_services = {}
    _hostmap_visu = {}

    _gstatic_dir = ''
    gtemplates_dir = ''
    gstatic_dir = ''

    _server1 = None  # cherrypy server object for web interfaces of plugins
    _server2 = None  # cherrypy server object for services of plugins

    webif_mount_prefix = '/plugin'  # changes <ip>:<port>/<plugin_name> to <ip>:<port>/plugin/<plugin_name>

    # def __init__(self, sh, port=None, servicesport=None, ip='', threads=8, starturl='',
    #                    showpluginlist='True', showservicelist='False', showtraceback='False',
    #                    user='', password='', hashed_password=''):
    def __init__(self, sh):
        """
        Initialization Routine for the module
        """
        # TO DO: Shortname anders setzen (oder warten bis der Plugin Loader es beim Laden setzt
        self._shortname = self.__class__.__name__
        self._shortname = self._shortname.lower()

        self.logger = logging.getLogger(__name__)
        self._sh = sh
        self.logger.debug('Initializing...')
        logged_parameters = {name: value for name, value in self._parameters.items() if 'password' not in name}
        self.logger.debug(f"Parameters = '{logged_parameters}'")

        # ================================================================================
        # Checking and converting parameters
        #
        try:
            self._user = self._parameters['user']
            self._password = self._parameters['password']
            self._hashed_password = self._parameters['hashed_password']
            self._realm = 'shng_http_webif'
            self._ip = self._parameters['ip']
            self._port = self._parameters['port']
            self._tls_port = self._parameters['tls_port']

            self._use_tls = self._parameters['use_tls']
            self._cert_name = self._parameters['tls_cert']
            self._privkey_name = self._parameters['tls_key']

            self._service_user = self._parameters['service_user']
            self._service_password = self._parameters['service_password']
            self._service_hashed_password = self._parameters['service_hashed_password']
            self._service_realm = 'shng_http_service'
            self._servicesport = self._parameters['servicesport']

            # self._visuport = self._parameters['visuport']

            self.threads = self._parameters['threads']
            self._showpluginlist = self._parameters['showpluginlist']
            self._showservicelist = self._parameters['showservicelist']
            self._showtraceback = self._parameters['showtraceback']

            self._starturl = self._parameters['starturl']
            self._connectionretries = self._parameters['connectionretries']
            self._webif_pagelength = self._parameters['webif_pagelength']
        except Exception:
            self.logger.critical('Inconsistent module (invalid metadata definition)')
            self._init_complete = False
            return

        self._cert_dir = self._sh._etc_dir
        self._cert_file = os.path.join(self._cert_dir, self._cert_name)
        self._privkey_file = os.path.join(self._cert_dir, self._privkey_name)

        # don't disallow binding on all interfaces
        # if self._ip == '0.0.0.0':
        #     self._ip = self._get_local_ip_address()

        if self.is_port_in_use(int(self._port)):
            self.logger.critical('Error starting http module: port {} is already in use'.format(self._port))
            self._init_complete = False
            return

        # test if tls and certificate configuration is correct, otherwise https is not possible
        if self._use_tls:
            if self._port == self._tls_port:
                self.logger.error("'tls_port' can't be the same value as 'port' - https not activated")
                self._use_tls = False
            elif not os.path.isfile(self._cert_file) and not os.path.isfile(self._privkey_file):
                # neither file present - generate a self-signed certificate unique to this installation
                try:
                    self._generate_self_signed_cert(self._cert_file, self._privkey_file)
                except Exception as e:
                    self.logger.error('Could not generate self-signed certificate - https not activated: {}'.format(e))
                    self._use_tls = False
            elif not os.path.isfile(self._cert_file):
                self.logger.error("Certificate '{}' is not installed - https not activated".format(self._cert_name))
                self._use_tls = False
            elif not os.path.isfile(self._privkey_file):
                self.logger.error("Private key '{}' is not installed - https not activated".format(self._privkey_name))
                self._use_tls = False
        if self._use_tls:
            if self.is_port_in_use(int(self._tls_port)):
                self.logger.critical('Error starting http module: TLS-port {} is already in use'.format(self._tls_port))
                self._init_complete = False
                return

        # Check user information and fill _user_dict
        self._user_dict = {}

        self._hashed_password = self._resolve_password_hash(
            'Webinterfaces', 'password', self._password, 'hashed_password', self._hashed_password
        )
        self._password = None

        self._basic_auth = self._is_set(self._hashed_password)
        self._user_dict[self._user] = {
            'password_hash': self._hashed_password,
            'name': 'Administrator',
            'groups': ['admin'],
        }

        # Check service-user information and fill _serviceuser_dict
        self._serviceuser_dict = {}

        self._service_hashed_password = self._resolve_password_hash(
            'Services',
            'service_password',
            self._service_password,
            'service_hashed_password',
            self._service_hashed_password,
        )
        self._service_password = None

        self._service_basic_auth = self._is_set(self._service_hashed_password)
        self._serviceuser_dict[self._service_user] = {
            'password_hash': self._service_hashed_password,
            'groups': ['user'],
        }

        if self._servicesport == 0:
            self._servicesport = self._port

        # don't disallow binding on all interfaces
        # if self._ip == '0.0.0.0':
        #     self._ip = self._get_local_ip_address()

        if self.is_port_in_use(int(self._servicesport)):
            self.logger.critical(
                'Error starting http module: servicesport {} is already in use'.format(self._servicesport)
            )
            self._init_complete = False
            return

        # ------------------------------------------------------------------------
        # Setting up webinterface environment
        #
        self.webif_dir = os.path.dirname(os.path.abspath(__file__)) + '/webif'
        self.gtemplates_dir = self.webif_dir + '/gtemplates'
        self.gstatic_dir = self.webif_dir + '/gstatic'

        self.logger.info(
            "Module 'http': ip address = {}, hostname = '{}'".format(
                self.get_local_ip_address(), self.get_local_hostname()
            )
        )

        self.root = ModuleApp(self, self._starturl)

        if self._use_tls:
            global_conf = {
                'global': {
                    'engine.autoreload.on': False,
                    'error_page.404': self._error_page,
                    'error_page.400': self._error_page,
                    'error_page.500': self._error_page,
                    'server.socket_host': self._ip,
                    'server.socket_port': int(self._tls_port),
                    'server.ssl_module': 'builtin',
                    #                    'server.ssl_module': 'pyOpenSSL',
                    'server.ssl_certificate': self._cert_file,
                    'server.ssl_private_key': self._privkey_file,
                    #                    'tools.force_tls.on': True,
                }
            }
        else:
            global_conf = {
                'global': {
                    'engine.autoreload.on': False,
                    'error_page.404': self._error_page,
                    'error_page.400': self._error_page,
                    'error_page.500': self._error_page,
                    'server.socket_host': self._ip,
                    'server.socket_port': int(self._port),
                }
            }

        # Update the global CherryPy configuration
        cherrypy.config.update(global_conf)
        cherrypy.config.update(
            {
                'log.screen': False,
                'log.access_file': '',
                'log.error_file': '',
                'webif_pagelength': self._webif_pagelength,
            }
        )
        if self._use_tls:
            self._server1 = cherrypy._cpserver.Server()
            self._server1.socket_port = int(self._port)
            self._server1.socket_host = self._ip
            self._server1.thread_pool = self.threads
            self._server1.subscribe()

        if self._port != self._servicesport:
            self._server2 = cherrypy._cpserver.Server()
            self._server2.socket_port = int(self._servicesport)
            self._server2.socket_host = self._ip
            self._server2.thread_pool = self.threads
            self._server2.subscribe()

        self._build_hostmaps()

        # self.tplenv = Environment(loader=FileSystemLoader([os.path.join( self.webif_dir, 'templates' ), globaltemplates] ))
        self.tplenv = self.init_template_environment()

        self._gstatic_dir = self.webif_dir + '/gstatic'

        # self.module_conf = {
        #     '/': {
        #         'tools.staticdir.root': self.webif_dir,
        #         'tools.staticdir.debug': True,
        #         'tools.trailing_slash.on': False,
        #         'log.screen': False,
        #         'request.dispatch': cherrypy.dispatch.VirtualHost(**self._hostmap),
        #     },
        #     '/gstatic': {
        #         'tools.staticdir.on': True,
        #         'tools.staticdir.dir': 'gstatic',
        #     },
        #     '/static': {
        #         'tools.staticdir.on': True,
        #         'tools.staticdir.dir': 'static',
        #     },
        # }

        self.msg_conf = {
            '/': {'tools.staticdir.root': self.webif_dir},
            '/favicon.ico': {
                'tools.staticfile.on': True,
                'tools.staticfile.filename': self.webif_dir + '/gstatic/img/favicon.ico',
            },
            '/gstatic': {'tools.staticdir.on': True, 'tools.staticdir.dir': 'gstatic'},
            '/static': {'tools.staticdir.on': True, 'tools.staticdir.dir': 'static'},
        }

        # mount the application on the '/' base path (Creating an app-instance on the way)
        self.root = ModuleApp(self, self._starturl)

        #        self.logger.info("module_conf = {}".format(self.module_conf))
        cherrypy.tree.mount(self.root, '/', config=self.msg_conf)

        # Start the CherryPy HTTP server engine
        #        if self._use_tls:
        #            self.logger.error("PLEASE: Ignore the following cherrypy.error: 'ENGINE Error in HTTPServer.tick' with the exception ending in 'OSError: [Errno 0] Error' (until the CherryPy / Python ssl / openssl v1.1.0 incompatibility is fixed)")
        cherrypy.engine.start()

        self._mount_lists()

    def _mount_lists(self) -> None:
        """
        Mount the list of web interfaces at '/plugins' and the list of services at '/services', if configured

        The lists ask for the login of the web interfaces and of the services. They must not be attributes of the
        root application, which would serve them without login.
        """
        self.logger.info("mount '/plugins' - webif_dir = '{}'".format(self.webif_dir))
        config = {
            '/': {'tools.staticdir.root': self.webif_dir},
            '/static': {'tools.staticdir.on': True, 'tools.staticdir.dir': 'static'},
            '/gstatic': {'tools.staticdir.on': True, 'tools.staticdir.dir': 'gstatic'},
        }
        config_services = {
            '/': {'tools.staticdir.root': self.webif_dir},
            '/static': {'tools.staticdir.on': True, 'tools.staticdir.dir': 'static'},
        }
        self.logger.info("Module http: config dict: '{}'".format(config))
        self.logger.info(f" - user '{self._user}', password set: {self._basic_auth}")

        if self._showpluginlist:
            # Register the plugin-list as a cherrypy app
            self.register_webif(_PluginsApp(self), 'plugins', config, useprefix=False)
        #                               pluginclass='', instance='', description='', webifname='')

        if self._showservicelist:
            # Register the service-list as a cherrypy app
            self.register_service(_ServicesApp(self), 'services', config_services)
        #                                  pluginclass='', instance='', description='', servicename='')

    def init_template_environment(self):
        """
        Initialize the Jinja2 template engine environment

        :return: Jinja2 template engine environment
        :rtype: object
        """
        mytemplates = os.path.join(self.webif_dir, 'templates')
        globaltemplates = self.gtemplates_dir
        tplenv = Environment(loader=FileSystemLoader([mytemplates, globaltemplates]))

        tplenv.globals['isfile'] = self.is_staticfile
        tplenv.globals['_'] = self.translate  # use translate method of webinterface class
        tplenv.globals['len'] = len
        return tplenv

    def is_staticfile(self, path):
        """
        Method tests, if the given pathname points to an existing file in the webif's static
        directory or the global static directory gstatic in the http module

        This method extends the jinja2 template engine

        :param path: path to test
        :param type: str

        :return: True if the file exists
        :rtype: bool
        """
        if path.startswith('/gstatic/'):
            complete_path = os.path.join(self.gstatic_dir, path[len('/gstatic/') :])
        else:
            complete_path = os.path.join(self.webif_dir, path)
        from os.path import isfile as isfile

        return isfile(complete_path)

    def is_port_in_use(self, port):
        import socket

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            return s.connect_ex((self._ip, port)) == 0

    def _generate_self_signed_cert(self, cert_file, privkey_file):
        """
        Generate a self-signed TLS certificate and private key unique to this
        installation and write them to the given paths.

        Called only when neither file is present. No certificate or key material
        ships in the source: a certificate baked into the repo would be identical
        (and its private key public) on every installation, which lets anyone
        holding the source decrypt or impersonate any instance - TLS in name only.
        A per-installation certificate still triggers a browser's
        untrusted-certificate warning on first visit (accepted once), but protects
        the connection against passive eavesdropping from then on.

        :param cert_file: path to write the PEM-encoded certificate to
        :param privkey_file: path to write the PEM-encoded private key to
        """
        hostname = self.get_local_hostname()
        local_ip = self.get_local_ip_address()

        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, hostname)])
        san_entries = [x509.DNSName(hostname), x509.DNSName('localhost')]
        for candidate_ip in {local_ip, '127.0.0.1'}:
            try:
                san_entries.append(x509.IPAddress(ipaddress.ip_address(candidate_ip)))
            except ValueError:
                pass

        now = datetime.datetime.now(datetime.timezone.utc)
        cert = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=3650))
            .add_extension(x509.SubjectAlternativeName(san_entries), critical=False)
            .sign(key, hashes.SHA256())
        )

        with open(cert_file, 'wb') as f:
            f.write(cert.public_bytes(serialization.Encoding.PEM))

        fd = os.open(privkey_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'wb') as f:
            f.write(
                key.private_bytes(
                    encoding=serialization.Encoding.PEM,
                    format=serialization.PrivateFormat.PKCS8,
                    encryption_algorithm=serialization.NoEncryption(),
                )
            )

        self.logger.notice(
            "Module 'http': Generated self-signed TLS certificate '{}' for this installation".format(cert_file)
        )

    def _is_set(self, password):
        """
        Check if a password is set

        :param password: (hashed-)password string from parameters
        :rtype: bool
        """
        return password is not None and password != ''

    def _resolve_password_hash(self, area, password_param, password, hash_param, hashed_password):
        """
        Return the password hash to check logins of ``area`` against (unset if no password is configured).

        A plaintext password is hashed (``hash_param`` wins if both are set); a warning is logged for a
        plaintext password and for a legacy (unsalted sha512) hash.

        :param area: 'Webinterfaces' or 'Services', for the log messages
        :param password_param: name of the plaintext password parameter
        :param password: value of the plaintext password parameter
        :param hash_param: name of the hashed password parameter
        :param hashed_password: value of the hashed password parameter
        """
        if self._is_set(password) and self._is_set(hashed_password):
            self.logger.warning(
                f"http: {area}: Both '{password_param}' and '{hash_param}' given. Ignoring '{password_param}' and using '{hash_param}'!"
            )
        elif self._is_set(password):
            self.logger.warning(
                f"http: {area}: Giving plaintext {password_param} in configuration is insecure. Consider using '{hash_param}' instead!"
            )
            return Utils.hash_password(password)
        if Utils.is_legacy_password_hash(hashed_password):
            self.logger.warning(
                f"http: {area}: '{hash_param}' is an unsalted sha512 hash. Convert it with "
                "'tools/upgrade_check.py --fix --only password-hash' (the password stays the same)"
            )
        return hashed_password

    def get_user_dict(self):
        """
        Returns the user(s) defined in ../etc/module.yaml (section http) as a dict

        The information is a dict containing the hashed_password and a list of groups for each user

        :return: Information of defined users
        :rtype: dict
        """
        # ensure that actual value of password_hash is used
        self._user_dict[self._user] = {
            'password_hash': self._hashed_password,
            'name': 'Administrator',
            'groups': ['admin'],
        }
        return self._user_dict

    def set_login(self, user: str, hashed_password: str) -> None:
        """
        Replace the login of the web interfaces in the running module; the configuration file is not changed.

        Basic auth of the mounted web interfaces that use the global login is switched on or off accordingly.

        :param user: user name
        :param hashed_password: password hash, empty if no login is needed
        """
        self._user = user
        self._hashed_password = hashed_password
        self._user_dict = {}
        self.get_user_dict()
        self._basic_auth = self._is_set(hashed_password)
        self._switch_basic_auth(self._webif_mounts, self._basic_auth)

    def set_service_login(self, user: str, hashed_password: str) -> None:
        """
        Replace the login of the services in the running module; the configuration file is not changed.

        Basic auth of the mounted services that use the global login is switched on or off accordingly.

        :param user: user name
        :param hashed_password: password hash, empty if no login is needed
        """
        self._service_user = user
        self._service_hashed_password = hashed_password
        self._serviceuser_dict = {user: {'password_hash': hashed_password, 'groups': ['user']}}
        self._service_basic_auth = self._is_set(hashed_password)
        self._switch_basic_auth(self._service_mounts, self._service_basic_auth)

    def set_session_check(self, check: Callable[[], str | None]) -> None:
        """
        Let another module log users in to the web interfaces that use the global login

        Requests without a session are asked for user and password as usual. Services do not accept sessions.

        :param check: called while a request is handled; returns the name of the logged in user, None if the
                      request does not belong to a session
        """
        self._session_check = check

    def _session_user(self) -> str | None:
        """Return the user whose session the current request belongs to, None if there is none"""
        return self._session_check() if self._session_check else None

    @staticmethod
    def _switch_basic_auth(mounts: set[str], enabled: bool) -> None:
        """
        Switch basic auth of mounted applications on or off

        :param mounts: mount points of the applications; those not mounted anymore are skipped
        :param enabled: True to ask for a login
        """
        for mount in list(mounts):
            app = cherrypy.tree.apps.get(mount)
            if app is not None:
                app.config['/']['tools.shng_login.on'] = enabled

    def validate_password(self, realm, username, password):
        """
        Validate a given user/password combination

        :param realm:
        :param username:
        :param password:
        :return:
        """
        user = self._user_dict.get(username, None)
        if user is None:
            return False
        return Utils.check_hashed_password(password, user.get('password_hash', ''))

    def validate_service_password(self, realm, username, password):
        """ """
        if username != self._service_user or password is None or password == '':
            return False

        if self._service_hashed_password is not None:
            return Utils.check_hashed_password(password, self._service_hashed_password)
        elif self._service_password is not None:
            return password == self._service_password

        return False

    def _error_page(self, status, message, traceback, version):
        """
        Generate html page for errors

        :param status: error number and description
        :param message: detailed error description
        :param traceback: traceback that lead to the error
        :param version: CherryPy version
        :type status: str
        :type message: str
        :type traceback: str
        :type version: str

        :return: html error page
        :rtype: str

        """
        tmpl = self.tplenv.get_template('error_page.html')
        errno = status.split()[0]
        if (not self._showtraceback) or (errno == '404'):
            traceback = ''
        else:
            traceback = traceback.replace('\n', '<br>&nbsp;&nbsp;')
            traceback = traceback.replace(' ', '&nbsp;&nbsp;')
            traceback = '&nbsp;&nbsp;' + traceback
        return tmpl.render(errno=errno, errmsg=message, traceback=traceback, cpversion=version)

    def _get_local_ip_address(self):
        """
        Detemine the local ip address used for the network connection

        :return: ip address
        :rtype: str
        """
        import socket

        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        connected = False
        count = 0
        while (not connected) and (count < self._connectionretries):
            try:
                s.connect(('10.10.10.10', 80))
                connected = True
            except OSError:
                count += 1
                self.logger.debug(f'Network access issue. Retry {count}/{self._connectionretries}')
                time.sleep(5)
        if connected:
            return s.getsockname()[0]
        else:
            try:
                s.connect(('127.0.0.1', 80))
                self.logger.info('Network access not possible, using local ip 127.0.0.1')
                return '127.0.0.1'
            except Exception:
                try:
                    s.connect(('127.0.1.1', 80))
                    self.logger.info('Network access not possible, using local ip 127.0.1.1')
                    return '127.0.1.1'
                except Exception as e:
                    self.logger.info('Problem determining local ip address: {}'.format(e))
                    return None

    def get_local_ip_address(self):
        """
        Returns the local ip address under which the webinterface can be reached

        :return: ip address
        :rtype: str
        """
        return self._ip

    def get_local_hostname(self):
        """
        Returns the local hostname under which the webinterface can be reached

        :return: fully qualified hostname
        :rtype: str
        """
        import socket

        try:
            return socket.gethostbyaddr(self.get_local_ip_address())[0]  # can fail with default /etc/hosts
        except socket.herror:
            try:
                return socket.gethostbyaddr('127.0.1.1')[
                    0
                ]  # in debian based systems hostname is assigned to "127.0.1.1" by default
            except socket.herror:
                try:
                    return socket.gethostbyaddr('127.0.0.1')[0]  # 'localhost' in most cases
                except socket.herror:
                    return 'localhost'  # should not happen

    def get_local_port(self):
        """
        Returns the local port under which the webinterface can be reached

        :return: port number
        :rtype: int
        """
        return self._port

    def get_local_servicesport(self):
        """
        Returns the local port under which the webservices can be reached

        :return: port number
        :rtype: int
        """
        return self._servicesport

    def get_service_user(self):
        """
        Returns the user with which the webservices can be reached

        :return: user
        :rtype: str
        """
        return self._service_user

    def get_service_password(self):
        """
        Returns the hashed password with which the webservices can be reached

        :return: hashed password
        :rtype: str
        """
        return self._service_hashed_password

    def _build_hostmaps(self):
        """
        Build hostmaps for working with two different ports for web interfaces and services
        """
        self.dom1 = self.get_local_ip_address() + ':' + str(self._port)
        self.dom2 = self.get_local_hostname() + ':' + str(self._port)
        self.dom3 = self.get_local_hostname().split('.')[0] + '.local' + ':' + str(self._port)

        self.dom4 = self.get_local_ip_address() + ':' + str(self._servicesport)
        self.dom5 = self.get_local_hostname() + ':' + str(self._servicesport)
        self.dom6 = self.get_local_hostname().split('.')[0] + '.local' + ':' + str(self._servicesport)

        self._hostmap = {}
        self._hostmap[self.dom1] = '/plugins'
        self._hostmap[self.dom2] = '/plugins'
        self._hostmap[self.dom3] = '/plugins'

        #        self.logger.info("_hostmap = {}".format(self._hostmap))

        self._hostmap_webifs = {}
        self._hostmap_webifs[self.dom1] = ''  # früher: '/msg'
        self._hostmap_webifs[self.dom2] = ''
        self._hostmap_webifs[self.dom3] = ''

        self._hostmap_services = {}
        if self._port != self._servicesport:
            self._hostmap_services[self.dom4] = ''
            self._hostmap_services[self.dom5] = ''
            self._hostmap_services[self.dom6] = ''

        self.logger.info(f'_hostmap = {self._hostmap}')
        self.logger.info(f'_hostmap_webifs = {self._hostmap_webifs}')
        self.logger.info(f'_hostmap_services = {self._hostmap_services}')

    def get_webifs_for_plugin(self, pluginname):
        """
        Returns infos about the registered webinterfaces for a plugin (specified by shortname)

        The information is returned as a list of dicts. One listentry for each registered webinterface.
        The dict for each registered webinterface has the following structure:

        webif_dict = {'Mount': mount,
                      'Pluginclass': pluginclass,
                      'Webifname': webifname,
                      'Pluginname': pluginname,
                      'Instance': instance,
                      'Conf': conf,
                      'Description': description}


        :param pluginname: Shortname of the plugin
        :type pluginname: str

        :return: Tnfos about the registered webinterfaces
        :rtype: list of dicts
        """
        result_list = []
        for webif in self._applications.keys():
            if self._applications[webif]['Pluginname'] == pluginname:
                result_list.append(self._applications[webif])
        return result_list

    def get_services_for_plugin(self, pluginname):
        """
        Returns infos about the registered webservices for a plugin (specified by shortname)

        The information is returned as a list of dicts. One listentry for each registered webservice.
        The dict for each registered webinterface has the following structure:

        service_dict = {'mount': mount,
                        'pluginclass': pluginclass,
                        'servicename': servicename,
                        'pluginname': pluginname,
                        'instance': instance,
                        'conf': conf,
                        'description': description}


        :param pluginname: Shortname of the plugin
        :type pluginname: str

        :return: Tnfos about the registered webservices
        :rtype: list of dicts
        """
        result_list = []
        for service in self._services.keys():
            if self._services[service]['Pluginname'] == pluginname:
                result_list.append(self._services[service])
        return result_list

    def register_webif(
        self,
        app,
        pluginname,
        conf,
        pluginclass='',
        instance='',
        description='',
        webifname='',
        use_global_basic_auth=True,
        useprefix=True,
    ):
        """
        Register an application for CherryPy

        This method is called by a plugin to register a webinterface

        It should be called like this:

            self.mod_http.register_webif(WebInterface( ... ),
                               self.get_shortname(),
                               config,
                               self.get_classname(), self.get_instance_name(),
                               description,
                               webifname,
                               use_global_basic_auth,
                               useprefix)


        :param app: Instance of the application object
        :param pluginname: Mount point for the application
        :param conf: Cherrypy application configuration dictionary
        :param pluginclass: Name of the plugin's class
        :param instance: Instance of the plugin (if multi-instance)
        :param description: Description of the functionallity of the webif. If left empty, a generic description will be generated
        :param webifname: Name of the webinterface. If left empty, the pluginname is used
        :param use_global_basic_auth: if True, global basic_auth settings from the http module are used. If False, registering plugin provides its own basic_auth
        :param useprefix: if False, no webif_mount_prefix is added to the turl
        :type app: object
        :type pluginname: str
        :type conf: dict
        :type pluginclass: str
        :type istance: str
        :type description: str
        :type webifname: str
        :type use_global_basic_auth: bool
        :type useprefix: bool

        """
        pluginname = pluginname.lower()
        instance = instance.lower()
        if webifname == '':
            webifname = pluginname
        if instance != '':
            webifname = webifname + '_' + instance

        mount = '/' + webifname
        if useprefix:
            mount = self.webif_mount_prefix + mount
        if description == '':
            description = 'Webinterface {} of plugin {}'.format(webifname, pluginname)

        if use_global_basic_auth:
            conf['/']['tools.auth_basic.on'] = False
            conf['/']['tools.shng_login.on'] = self._basic_auth
            conf['/']['tools.shng_login.realm'] = self._realm
            conf['/']['tools.shng_login.checkpassword'] = self.validate_password
            conf['/']['tools.shng_login.session_user'] = self._session_user
            self._webif_mounts.add(mount)
        else:
            self._webif_mounts.discard(mount)

        conf['/gstatic'] = {}
        conf['/gstatic']['tools.staticdir.on'] = True
        conf['/gstatic']['tools.staticdir.dir'] = self._gstatic_dir

        plugin_fullname = pluginname
        if instance != '':
            plugin_fullname += '_' + instance
        self.logger.info(
            f"Registering webinterface '{webifname}' of plugin '{plugin_fullname}'  -  conf dict: '{conf}'"
        )
        if pluginclass != '':
            webif_key = webifname
            # statt:
            #            if instance == '':
            #                webif_key = webifname
            #            else:
            #                webif_key = instance + '@' + webifname
            self._applications[webif_key] = {
                'Mount': mount,
                'Pluginclass': pluginclass,
                'Webifname': webifname,
                'Pluginname': pluginname,
                'Instance': instance,
                'Conf': conf,
                'Description': description,
            }
            # self.logger.info("self._applications['{}'] = {}".format(webif_key, self._applications[webif_key]))
        if len(self._hostmap_webifs) > 0:
            conf['/']['request.dispatch'] = cherrypy.dispatch.VirtualHost(**self._hostmap_webifs)

        cherrypy.tree.mount(app, mount, config=conf)
        return

    def register_service(
        self,
        app,
        pluginname,
        conf,
        pluginclass='',
        instance='',
        description='',
        servicename='',
        use_global_basic_auth=True,
    ):
        """
        Register a service for CherryPy

        This method is called by a plugin to register a webservice.

        It should be called like this:

            self.mod_http.register_service(Webservice( ... ),
                                   self.get_shortname(),
                                   config,
                                   self.get_classname(), self.get_instance_name(),
                                   description,
                                   servicename,
                                   use_global_basic_auth)


        :param app: Instance of the service object
        :param pluginname: Mount point for the service
        :param conf: Cherrypy application configuration dictionary
        :param pluginclass: Name of the plugin's class
        :param instance: Instance of the plugin (if multi-instance)
        :param description: Description of the functionallity of the webif. If left empty, a generic description will be generated
        :param servicename: Name of the service. I if left empty, the pluginname is used
        :param use_global_basic_auth: if True, global basic_auth settings from the http module are used. If False, registering plugin provides its own basic_auth
        :type app: object
        :type pluginname: str
        :type conf: dict
        :type pluginclass: str
        :type istance: str
        :type description: str
        :type servicename: str
        :type: use_global_basic_auth: bool

        """
        pluginname = pluginname.lower()
        instance = instance.lower()
        if servicename == '':
            servicename = pluginname
        if instance != '':
            servicename = servicename + '_' + instance

        mount = '/' + servicename
        if description == '':
            description = 'Service {} of plugin {}'.format(servicename, pluginname)

        if use_global_basic_auth:
            conf['/']['tools.auth_basic.on'] = False
            conf['/']['tools.shng_login.on'] = self._service_basic_auth
            conf['/']['tools.shng_login.realm'] = self._service_realm
            conf['/']['tools.shng_login.checkpassword'] = self.validate_service_password
            self._service_mounts.add(mount)
        else:
            self._service_mounts.discard(mount)

        plugin_fullname = pluginname
        if instance != '':
            plugin_fullname += '_' + instance
        self.logger.info(f"Registering service '{servicename}' of plugin '{plugin_fullname}'  -  conf dict: '{conf}'")
        if pluginclass != '':
            service_key = servicename
            # statt:
            #            if instance == '':
            #                service_key = servicename
            #            else:
            #                service_key = instance + '@' + servicename
            self._services[servicename] = {
                'Mount': mount,
                'Pluginclass': pluginclass,
                'Servicename': servicename,
                'Pluginname': pluginname,
                'Instance': instance,
                'Conf': conf,
                'Description': description,
            }
            self.logger.info("self._services['{}'] = {}".format(service_key, self._services[service_key]))

        if len(self._hostmap_services) > 0:
            conf['/']['request.dispatch'] = cherrypy.dispatch.VirtualHost(**self._hostmap_services)

        cherrypy.tree.mount(app, mount, config=conf)
        return

    def register_visu(self, pluginname, conf, visu_port=None, use_global_basic_auth=True):
        """
        Register a service for CherryPy

        This method is called by a plugin to register a webservice.

        It should be called like this:

            self.mod_http.register_visu(self.get_shortname(), config, use_global_basic_auth)


        :param pluginname: Mount point for the service
        :param conf: Cherrypy application configuration dictionary
        :param use_global_basic_auth: if True, global basic_auth settings from the http module are used. If False, registering plugin provides its own basic_auth
        :type pluginname: str
        :type conf: dict
        :type: use_global_basic_auth: bool

        """
        pluginname = pluginname.lower()

        if self._visu_plugin is None:
            self._visu_plugin = pluginname
        else:
            self.logger.error(
                f"Cannot initialize visu for plugin '{pluginname}' - visu is already active for plugin '{self._visu_plugin}'"
            )

        if visu_port is None or visu_port < 1024:
            self.logger.error('Visu port is missing o given port is < 1024')
            return

        self._visu_user = 'visuuser'
        self._visu_password = ''
        self._visu_hashed_password = ''

        self._visu_basic_auth = self._is_set(self._visu_hashed_password)
        self._visu_realm = 'shng_http_visu'
        self._visuport = visu_port

        if use_global_basic_auth:
            conf['/']['tools.auth_basic.on'] = self._visu_basic_auth
            conf['/']['tools.auth_basic.realm'] = self._visu_realm
            conf['/']['tools.auth_basic.checkpassword'] = self.validate_service_password

        plugin_fullname = pluginname
        self.logger.info(f"Registering visu of plugin '{plugin_fullname}'  -  conf dict: '{conf}'")

        self._server3 = cherrypy._cpserver.Server()
        self._server3.socket_port = int(self._visuport)
        self._server3.socket_host = self._ip
        self._server3.thread_pool = self.threads
        self._server3.subscribe()

        # cherrypy.engine.start()

        # build hostmap for visu
        dom1 = self.get_local_ip_address() + ':' + str(self._visuport)
        dom2 = self.get_local_hostname() + ':' + str(self._visuport)
        dom3 = self.get_local_hostname().split('.')[0] + '.local' + ':' + str(self._visuport)
        self._hostmap_visu[dom1] = '/msgV'
        self._hostmap_visu[dom2] = '/msgV'
        self._hostmap_visu[dom3] = '/msgV'
        self.logger.info(f'_hostmap_visu = {self._hostmap_visu}')

        if len(self._hostmap_visu) > 0:
            conf['/']['request.dispatch'] = cherrypy.dispatch.VirtualHost(**self._hostmap_visu)

        cherrypy.engine.stop()
        # cherrypy.tree.mount(app, mount, config = conf)
        cherrypy.tree.mount(_PluginsApp(self), '/', config=conf)
        cherrypy.engine.start()
        return

    def start(self):
        """
        If the module needs to startup threads or uses python modules that create threads,
        put thread creation code or the module startup code here.

        Otherwise don't enter code here
        """
        self.logger.dbghigh(self.translate("Methode '{method}' aufgerufen", {'method': 'start()'}))
        pass

    def stop(self):
        """
        If the module has started threads or uses python modules that created threads,
        put cleanup code here.

        Otherwise don't enter code here
        """
        self.logger.dbghigh(self.translate("Methode '{method}' aufgerufen", {'method': 'stop()'}))

        self.logger.info('{}: Shutting down'.format(self._shortname))  # should be debug
        cherrypy.engine.exit()
        for thread in threading.enumerate():
            if thread.name == '_TimeoutMonitor':
                thread.join(2)
        self.logger.debug('{}: CherryPy engine exited'.format(self._shortname))

    def log_server_info(self, server_nr):
        """
        Log the information of a cherrypy server object

        :return:
        """
        if server_nr == 1:
            server = self._server1
        elif server_nr == 2:
            server = self._server2
        elif server_nr == 3:
            server = self._server3
        else:
            self.logger.notice(f'log_server_info: Invalid server number {server_nr} specified')
            return

        if server is None:
            self.logger.notice(f'log_server_info: Server object for server number {server_nr} does not exist')
            return

        self.logger.notice(f'log_server_info: Information for server number {server_nr}')
        self.logger.notice(f' - socket {server.socket_host}:{server.socket_port}')
        self.logger.notice(f' - httpserver {server.httpserver}  description {server.description}')
        self.logger.notice(f' - running {server.running}  description {server.wsgi_version}')
        self.logger.notice(f' - socketfile {server.socket_file}  base {server.base}')
        self.logger.notice(f' - bound_addr {server.bound_addr}  base {server.statistics}')
        return


class ModuleApp:
    """
    The module http implements it's own webinterface.
    This WebApp implements the entrypoint for the webinterface of the module 'http'.

    Depenting on the configuration of the 'http' module, it redirects to the webinterface of a
    specified plugin or it redirects to a chooser which allows the start of the differnt webinterfaces of the plugins.

    This webinterface is mounted to CherryPy as '/'
    """

    def __init__(self, mod, starturl):
        self.mod = mod
        self.starturl = starturl

    @cherrypy.expose
    def index(self):
        """
        This method is exposed to CherryPy. It implements the page 'index.html'

        A services port of its own leads to the list of services, every other port (http, https) to the start url.

        :return: HTML page redirecting the browser, empty if the list to show is disabled
        :rtype: str
        """
        self.mod.logger.info(
            f"ModuleApp: local.name '{cherrypy.request.local.name}', local.port '{cherrypy.request.local.port}'"
        )
        services_only = self.mod._servicesport != self.mod._port
        if services_only and cherrypy.request.local.port == self.mod._servicesport:
            if self.mod._showservicelist:
                result = 'services'
            else:
                return ''
        else:
            if self.starturl in self.mod._applications.keys():
                result = self.starturl
            else:
                if self.mod._showpluginlist:
                    result = 'plugins'
                else:
                    return ''
        result = '<html><meta http-equiv="refresh" content="0; URL=/' + result + '"></html>'
        return result


class _PluginsApp:
    """
    The module 'http' implements it's own webinterface.
    This WebApp implements the chooser which allows the start of the differnt webinterfaces of the plugins.

    This webinterface is mounted to CherryPy as '/plugins'
    """

    def __init__(self, mod):
        self.module = mod

    @cherrypy.expose
    def index(self):
        """
        This method is exposed to CherryPy. It implements the page 'plugins/index.html'
        """

        tmpl = self.module.tplenv.get_template('plugins.html')
        result = tmpl.render(webinterfaces=self.module._applications, prefix=self.module.webif_mount_prefix)
        return result


class _ServicesApp:
    """
    The module 'http' implements it's own webservice.
    This WebApp implements the chooser which allows the start of the differnt services of the plugins.

    This webinterface is mounted to CherryPy as '/services'
    """

    def __init__(self, mod):
        self.mod = mod

    @cherrypy.expose
    def index(self):
        """
        This method is exposed to CherryPy. It implements the page 'services/index.html'
        """

        tmpl = self.mod.tplenv.get_template('services.html')
        result = tmpl.render(services=self.mod._services)
        return result
