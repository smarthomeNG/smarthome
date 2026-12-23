#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
#########################################################################
#  Copyright 2018-      Martin Sinn                         m.sinn@gmx.de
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


import html
import json
import os
import logging
import secrets
import tempfile
import cherrypy

from lib.utils import Utils

from lib.model.module import Module
from lib.module import Modules
from lib.shtime import Shtime
from lib.trustednames import NamePolicy, TrustedNames

from .pullimpact import PendingReloads
from .rest import RESTResource

from .api_server import *
from .api_auth import *

from .api_config import *
from .api_database import *
from .api_files import *
from .api_items import *
from .api_functions import *
from .api_loggers import *
from .api_logs import *
from .api_scenes import *
from .api_sched import *
from .api_services import *
from .api_stream import *
from .api_system import *
from .api_threads import *

from .api_logics import *
from .api_plugins import *
from .api_plugin import *
# from .api_plginst import *

from .webif_session import WebifSession

suburl = 'admin'


class Admin(Module):
    version = '2.2.0'
    longname = 'Admin module for SmartHomeNG'
    _port = 0

    _stop_methods = []  # list of stop methods defined by the various controllers of the admin api

    def __init__(self, sh, testparam=''):
        """
        Initialization Routine for the module
        """
        # TO DO: Shortname anders setzen (oder warten bis der Plugin Loader es beim Laden setzt
        self._shortname = self.__class__.__name__
        self._shortname = self._shortname.lower()

        self.logger = logging.getLogger(__name__)
        self._sh = sh
        self.shtime = Shtime.get_instance()
        self.logger.debug("Module '{}': Initializing".format(self._shortname))

        self.logger.debug("Module '{}': Parameters = '{}'".format(self._shortname, str(self._parameters)))

        self.pending_plugin_reloads = PendingReloads()

        # for authentication
        self.activate_jwt_secret(self._load_or_create_jwt_secret())

        try:
            self.mod_http = Modules.get_instance().get_module(
                'http'
            )  # try/except to handle running in a core version that does not support modules
        except Exception:
            self.mod_http = None
        if self.mod_http is None:
            self.logger.error(
                "Module '{}': Not initializing - Module 'http' has to be loaded BEFORE this module".format(
                    self._shortname
                )
            )
            self._init_complete = False
            return

        self._showtraceback = self.mod_http._showtraceback

        self.webif_session = WebifSession(self)
        self.mod_http.set_session_check(self.webif_session.user)

        try:
            self.login_expiration = self._parameters['login_expiration']
            self.login_autorenew = self._parameters['login_autorenew']
            self.itemtree_fullpath = self._parameters['itemtree_fullpath']
            self.itemtree_searchstart = self._parameters['itemtree_searchstart']
            self.log_chunksize = self._parameters['log_chunksize']
            self.developer_mode = self._parameters['developer_mode']
            self.rest_dispatch_force_exception = self._parameters['rest_dispatch_force_exception']
            self.click_dropdown_header = self._parameters['click_dropdown_header']
            self.dark_mode = self._parameters['dark_mode']
            self.resource_graph_period = self._parameters['resource_graph_period']
            self.start_page = self._parameters['start_page']
            RESTResource.cors_origins = frozenset(self._parameters['cors_origins'] or [])
        except Exception:
            self.logger.critical(
                "Module '{}': Inconsistent module (invalid metadata definition)".format(self._shortname)
            )
            self._init_complete = False
            return

        self._trusted_names = TrustedNames(self.logger, policy=lambda: NamePolicy.of(sh))
        self.websocket_host = None
        self.websocket_port = '2424'

        mysuburl = ''
        if suburl != '':
            mysuburl = '/' + suburl
        ip = Utils.get_local_ipv4_address()
        self._port = self.mod_http._port
        # self.logger.warning('port = {}'.format(self._port))
        self.shng_url_root = 'http://' + ip + ':' + str(self._port)  # for links mto plugin webinterfaces
        # path of the admin interface on this server, for links from pages served by the same server
        self.url_path = mysuburl
        self.url_root = self.shng_url_root + self.url_path
        self.api_url_root = self.shng_url_root + 'api'

    def _load_or_create_jwt_secret(self) -> str:
        """
        Load this installation's JWT signing secret for the admin API, generating
        and persisting a new random one on first run.

        The secret has to survive restarts (issued tokens stay valid for
        ``login_expiration`` hours), but must stay unique per installation and
        never appear in the source tree. It is kept in ``var/admin/``, not
        ``etc/``: unlike ``etc/``, ``var/`` isn't config users copy into forum
        posts or their own repos when asking for help.

        :return: secret to sign/verify admin API JWTs with
        """
        secret_file = self._jwt_secret_file()

        try:
            with open(secret_file, 'r') as f:
                secret = f.read().strip()
            if secret:
                return secret
        except FileNotFoundError:
            pass
        except OSError as e:
            self.logger.warning(
                "Module '{}': Could not read jwt secret file '{}': {}".format(self._shortname, secret_file, e)
            )

        return self.create_jwt_secret()

    def _jwt_secret_file(self) -> str:
        """Return the path of the file with the JWT signing secret."""
        return os.path.join(self._sh.get_vardir(), 'admin', 'jwt_secret')

    def create_jwt_secret(self) -> str:
        """
        Generate a new JWT signing secret and store it, readable by the owner only, for the next start.

        The running module keeps using its current secret until activate_jwt_secret() is called.

        :return: the new secret
        :raises OSError: if the secret cannot be stored; the stored secret is unchanged then
        """
        secret_file = self._jwt_secret_file()
        secret = secrets.token_urlsafe(32)
        os.makedirs(os.path.dirname(secret_file), exist_ok=True)
        fd, tmp_file = tempfile.mkstemp(dir=os.path.dirname(secret_file))
        try:
            with os.fdopen(fd, 'w') as f:
                f.write(secret)
            os.replace(tmp_file, secret_file)
        except OSError:
            os.unlink(tmp_file)
            raise
        self.logger.notice(
            "Module '{}': Generated a new admin API jwt secret, stored in '{}'".format(self._shortname, secret_file)
        )
        return secret

    def activate_jwt_secret(self, secret: str) -> None:
        """
        Sign and verify admin API JWTs with ``secret`` from now on; tokens signed with another secret become invalid.

        :param secret: the new secret
        """
        self.jwt_secret = secret
        # the controllers verify against this class attribute
        RESTResource.jwt_secret = secret

    def start(self):
        """
        Start the admin module

        Initialization and startup code of the module
        """
        self.logger.dbghigh(self.translate("Methode '{method}' aufgerufen", {'method': 'start()'}))

        # Resolve websocket host/port now that all modules are started.
        try:
            mod_ws = Modules.get_instance().get_module('websocket')
            if mod_ws is not None:
                actual_port = mod_ws.get_port()
                if actual_port:
                    self.websocket_port = str(actual_port)
                # Use the websocket module's bind IP only when it is a specific
                # address; 0.0.0.0 / :: are wildcard bind addresses that the
                # browser cannot connect to.
                ws_ip = getattr(mod_ws, 'ip', None)
                if ws_ip and ws_ip not in ('0.0.0.0', '::', ''):
                    self.websocket_host = ws_ip
            else:
                self.logger.warning("Module '{}': Websocket module not found.".format(self._shortname))
        except Exception as e:
            self.logger.warning("Module '{}': Could not read websocket module config: {}".format(self._shortname, e))

        self.webif_dir = os.path.dirname(os.path.abspath(__file__)) + '/webif'

        self.logger.info("Module '{}': webif_dir = webif_dir = {}".format(self._shortname, self.webif_dir))
        # config for Angular app (special: error page)
        config = {
            '/': {
                'tools.staticdir.root': self.webif_dir,
                'tools.staticdir.on': True,
                'tools.staticdir.dir': 'static/browser',
                'tools.staticdir.index': 'index.html',
                'tools.chaching.on': False,
                'tools.caching.force': False,
                'tools.caching.delay': 6,
                'tools.expires.on': True,
                'tools.expires.secs': 0,
                # fix for path error
                'error_page.404': self._spa_index,
            }
        }

        # Register the web interface as a cherrypy app
        self.mod_http.register_webif(
            WebInterface(self.webif_dir, self, self.shng_url_root, self.url_root),
            suburl,
            config,
            'admin',
            '',
            description='Administrationsoberfläche für SmartHomeNG',
            webifname='',
            use_global_basic_auth=False,
            useprefix=False,
        )

        # Register the web interface as a cherrypy app
        self.mod_http.register_webif(
            WebApi(self.webif_dir, self, self.shng_url_root, self.api_url_root),
            'api',
            self._api_config(),
            'api',
            '',
            description='API der Administrationsoberfläche für SmartHomeNG',
            webifname='',
            use_global_basic_auth=False,
            useprefix=False,
        )

        # Angular's polyfills bundle requests /3rdpartylicenses.txt at the server
        # root (not relative to base-href), so serve it from the root app.
        license_file = os.path.join(self.webif_dir, 'static', '3rdpartylicenses.txt')
        if os.path.isfile(license_file) and '' in cherrypy.tree.apps:
            cherrypy.tree.apps[''].config['/3rdpartylicenses.txt'] = {
                'tools.staticfile.on': True,
                'tools.staticfile.filename': license_file,
            }

        # Local user documentation (doc/user/build/html), if it's been
        # built for this install — self._sh.get_basedir() so this works on
        # any install rather than a fixed path. api_system.py's info()
        # reports whether this exists, so the frontend can offer a "local
        # help" link only when it does.
        help_dir = os.path.join(self._sh.get_basedir(), 'doc', 'user', 'build', 'html')
        if os.path.isfile(os.path.join(help_dir, 'index.html')) and '' in cherrypy.tree.apps:
            cherrypy.tree.apps[''].config['/help'] = {
                'tools.staticdir.on': True,
                'tools.staticdir.dir': help_dir,
                'tools.staticdir.index': 'index.html',
            }

    def _api_config(self):
        """
        Return the cherrypy configuration of the REST API

        :rtype: dict
        """
        return {
            '/': {
                'tools.chaching.on': False,
                'tools.caching.force': False,
                'tools.caching.delay': 6,
                'tools.expires.on': True,
                'tools.expires.secs': 6,
                'hooks.on_start_resource': self._check_host,
                'request.dispatch': cherrypy.dispatch.MethodDispatcher(),
                'error_page.default': self._error_page_json,
                # the http module sets these globally, which would take precedence over 'default'
                'error_page.400': self._error_page_json,
                'error_page.404': self._error_page_json,
                'error_page.500': self._error_page_json,
            }
        }

    def _check_host(self) -> None:
        """
        Reject or log an API request that may have been sent by a foreign website, see ``unknown_names``

        :raises cherrypy.HTTPError: 403 if the request is rejected
        """
        host = cherrypy.request.headers.get('Host')
        if not self._trusted_names.admits_host(host, f'Admin API request from {cherrypy.request.remote.ip}'):
            raise cherrypy.HTTPError(
                403, 'Unknown host name. Use the IP address or add the name to allowed_names in etc/smarthome.yaml'
            )

    def stop(self):
        """ """
        self.logger.dbghigh(self.translate("Methode '{method}' aufgerufen", {'method': 'stop()'}))

        self.logger.info(f'Shutting down {self._shortname}')
        for stop_method in self._stop_methods:
            stop_method()
        self.logger.info(f'{self._shortname} shut down ')

    def add_stop_method(self, method, classname=''):
        """
        Class instances that implement their own stop() method should add those methods through this
        Method, so the stop() methods of the admin module can stop those instances too when stopping the module.

        :param method: stop-method to be added
        :param classname: Name of the class (optional)
        :type method: object
        :type classname: str
        """
        self.logger.info('Adding stop method of class {}'.format(classname))
        self._stop_methods.append(method)

    def error_page(self, status, message, traceback, version):
        """
        Error 404 page, that redirects to index.html of Angular application

        :param status:
        :param message:
        :param traceback:
        :param version:

        :return: page to display (a redirect)
        :rtype: str
        """
        # ip = Utils.get_local_ipv4_address()
        # mysuburl = ''
        # if suburl != '':
        #     mysuburl = '/' + suburl

        # page = '<meta http-equiv="refresh" content="0; url=http://' + ip + ':' + str(self._port) + mysuburl + '/" />'
        # page = '<meta http-equiv="refresh" content="0; url=' + self.url_root + '/" />'
        page = '404: Page not found!<br>' + message
        self.logger.warning('error_page: status = {}, message = {}'.format(status, message))
        return page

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
        # show_traceback = True
        errno = status.split()[0]
        result = '<link rel="stylesheet" href="/gstatic/bootstrap/css/bootstrap.min.css" type="text/css"/>'
        result += '<link rel="stylesheet" href="/gstatic/css/smarthomeng.css" type="text/css"/>'
        result += (
            '<div class="container mt-4 ml-0">'
            '<h1 class="margin-base-vertical">'
            '<img src="/gstatic/img/logo_small_120x120.png" width="40" height="40" style="vertical-align:top">'
        )
        result += ' Oops, Error ' + errno + ':'
        result += '</h1><br/>'
        result += '<h3>' + message + '</h3><br/>'

        if not self._showtraceback or (errno == '404'):
            traceback = ''
        else:
            traceback = traceback.replace('\n', '<br>&nbsp;&nbsp;')
            traceback = traceback.replace(' ', '&nbsp;&nbsp;')
            traceback = '&nbsp;&nbsp;' + traceback

            result += (
                '<div class="card">'
                '<div class="card-header"><strong>Traceback</strong></div>'
                '<div class="card-body text-shng">'
            )
            result += traceback
            result += '</div></div>'

        result += '</div>'

        return result

    def _error_page_json(self, status, message, traceback, version):
        """
        JSON error body for the /api tree, used in place of _error_page()'s
        HTML.  The shngadmin frontend reads the message via
        ``err.error.error`` (see e.g. ItemTreeComponent) — until this
        existed, that field was always undefined for every API error
        (the response body was an HTML page, not JSON), silently breaking
        every error-message-driven flow (cycle/collision wording,
        offering to auto-create missing parent items on rename, etc.) —
        callers always fell through to a generic fallback string instead.

        :param status: error number and description, e.g. "400 Bad Request"
        :param message: detailed error description
        :param traceback: traceback that lead to the error
        :param version: CherryPy version
        :type status: str
        :type message: str
        :type traceback: str
        :type version: str

        :return: JSON-encoded error body
        :rtype: str
        """
        cherrypy.response.headers['Content-Type'] = 'application/json'
        errno = status.split()[0]
        if errno == '401':
            cherrypy.response.headers['WWW-Authenticate'] = 'Bearer'
        # CherryPy passes HTML-escaped texts
        body = {'error': html.unescape(message), 'status': errno}
        if self._showtraceback and errno == '500':
            body['traceback'] = html.unescape(traceback)
        return json.dumps(body)

    def _spa_index(self, status, message, traceback, version):
        cherrypy.response.status = 200
        cherrypy.response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate'
        cherrypy.response.headers['Pragma'] = 'no-cache'
        cherrypy.response.headers['Expires'] = '0'
        index_path = os.path.join(self.webif_dir, 'static', 'browser', 'index.html')
        with open(index_path, 'r', encoding='utf-8') as f:
            return f.read()


def translate(s):
    # needed for Admin UI
    return s


class WebInterface:
    """
    Serves the built Angular shngadmin frontend's static assets at the admin
    suburl. Used to mix in SystemData/ItemData/PluginData, a set of
    unauthenticated pre-REST JSON/HTML endpoints (items_json,
    item_change_value_html, plugin_set_config_html, systeminfo_json,
    pypi_json, ...) fully superseded once shngadmin migrated to the
    JWT-authenticated REST API (WebApi below); removed since nothing called
    them anymore.
    """

    def __init__(self, webif_dir, module, shng_url_root, url_root):
        self._sh = module._sh
        self.logger = logging.getLogger(__name__)
        self.module = module
        self.shng_url_root = shng_url_root
        self.url_root = url_root

        return


class WebApi(RESTResource):
    """
    :param webif_dir: Directory where the files of the web interface (shngadmin) are stored
    :param module: Instance of the webif object
    :param shng_url_root: ...
    :param url_root: ...
    :type webif_dir: str
    :type module: object
    :type shng_url_root: str
    :type url_root: str
    """

    exposed = True

    def __init__(self, webif_dir, module, shng_url_root, url_root):
        self._sh = module._sh
        self.logger = logging.getLogger(__name__)
        self.module = module
        self.shng_url_root = shng_url_root
        self.url_root = url_root

        # ------------------------------
        # ---  Add REST controllers  ---
        # ------------------------------
        self.authenticate = AuthController(self.module)

        self.config = ConfigController(self.module)
        self.database = DatabaseController(self.module)
        self.files = FilesController(self.module)
        self.items = ItemsController(self.module)
        self.items.list = ItemsListController(self.module)
        self.items.sync = ItemsSyncController(self.module)
        self.functions = FunctionsController(self.module)
        self.functions.reload = FunctionsReloadController(self.module)
        self.logics = LogicsController(self.module)
        self.loggers = LoggersController(self.module)
        self.logs = LogsController(self.module)
        self.plugin = PluginController(self.module)
        self.plugins = PluginsController(self.module)
        self.plugins.api = PluginsAPIController(self.module)
        self.plugins.installed = PluginsInstalledController(self.module)
        self.plugins.config = PluginsConfigController(self.module)
        self.plugins.info = PluginsInfoController(self.module, self.shng_url_root)
        self.plugins.logicparams = PluginsLogicParametersController(self.module)
        self.scenes = ScenesController(self.module)
        self.scenes.reload = ScenesReloadController(self.module)
        self.schedulers = SchedulersController(self.module)
        self.server = ServerController(self.module)
        self.services = ServicesController(self.module)
        self.stream = StreamController(self.module)
        self.system = SystemController(self.module)
        self.threads = ThreadsController(self.module)

        return

    @cherrypy.expose(['home', ''])
    def index(self):
        return 'Give SmartHomeNG a REST.'
