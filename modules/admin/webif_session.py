#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
#########################################################################
#  Copyright 2026-      SmartHomeNG contributors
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

"""
Login of the admin interface for the web interfaces of the plugins

The admin interface sends its token itself with every API request, which a page opened by a link cannot do.
On login it therefore also gets a cookie, which the http module accepts instead of asking for the password.
"""

import cherrypy
import jwt

COOKIE_NAME = 'shng_webif_session'
AUDIENCE = 'shng_webif'  # tells the cookie's token apart from API tokens, neither is accepted in place of the other


class WebifSession:
    """
    Issues, checks and removes the session cookie for the web interfaces.

    The cookie holds a JWT signed with the secret of the API tokens, so a password change ends the session, too.

    :param module: instance of the admin module
    """

    def __init__(self, module) -> None:
        self._module = module

    def start(self, token: dict, secret: str) -> None:
        """
        Set the cookie in the current response, valid as long as an API token

        :param token: decoded API token
        :param secret: secret to sign the session with
        """
        payload = {'aud': AUDIENCE, 'exp': token['exp'], 'name': token['name']}
        session = jwt.encode(payload, secret, algorithm='HS256')
        self._set_cookie(session.decode('utf-8') if isinstance(session, bytes) else session)

    def end(self) -> None:
        """Remove the cookie with the current response"""
        self._set_cookie('')
        cherrypy.response.cookie[COOKIE_NAME]['max-age'] = 0

    def user(self) -> str | None:
        """
        Return the name of the user whose session the current request belongs to

        :return: name of the user, None if the request has no valid session cookie
        """
        cookie = cherrypy.request.cookie.get(COOKIE_NAME)
        if cookie is None or not self._module.jwt_secret:
            return None
        try:
            return jwt.decode(cookie.value, self._module.jwt_secret, algorithms=['HS256'], audience=AUDIENCE)['name']
        except jwt.InvalidTokenError:
            return None

    @staticmethod
    def _set_cookie(value: str) -> None:
        """Put the cookie into the current response; scripts cannot read it and other sites cannot make use of it"""
        cookie = cherrypy.response.cookie
        cookie[COOKIE_NAME] = value
        cookie[COOKIE_NAME]['path'] = '/'
        cookie[COOKIE_NAME]['httponly'] = True
        cookie[COOKIE_NAME]['samesite'] = 'Strict'
        if cherrypy.url().startswith('https:'):
            cookie[COOKIE_NAME]['secure'] = True
