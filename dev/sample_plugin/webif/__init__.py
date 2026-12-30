#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
#########################################################################
#  Copyright 2023-     <AUTHOR>                                   <EMAIL>
#########################################################################
#  This file is part of SmartHomeNG.
#  https://www.smarthomeNG.de
#  https://knx-user-forum.de/forum/supportforen/smarthome-py
#
#  This file implements the web interface for the Sample plugin.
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
#  along with SmartHomeNG. If not, see <http://www.gnu.org/licenses/>.
#
#########################################################################

import json
from typing import Any

import cherrypy

from lib.model.smartplugin import SmartPluginWebIf


class WebInterface(SmartPluginWebIf):
    """Web interface of the plugin: shows its items and whether the device answers."""

    def __init__(self, webif_dir, plugin):
        """
        Initialization of instance of class WebInterface

        :param webif_dir: directory where the webinterface of the plugin resides
        :param plugin: instance of the plugin
        :type webif_dir: str
        :type plugin: object
        """
        self.logger = plugin.logger
        self.webif_dir = webif_dir
        self.plugin = plugin

        # item values come from the device: let the template escape them
        self.tplenv = self.init_template_environment(autoescape_templates=('index.html',))

    @cherrypy.expose
    def index(self, reload=None):
        """
        Build index.html for cherrypy

        Render the template and return the html file to be delivered to the browser

        :return: contents of the template after being rendered
        """
        tmpl = self.tplenv.get_template('index.html')
        # add values to be passed to the Jinja2 template eg: tmpl.render(p=self.plugin, interface=interface, ...)
        return tmpl.render(
            p=self.plugin,
            webif_pagelength=self.plugin.get_parameter_value('webif_pagelength'),
            item_values=self._item_values(),
        )

    @cherrypy.expose
    def get_data_html(self, dataSet=None):
        """
        Return data to update the webpage

        :param dataSet: Dataset for which the data should be returned, as set in the template
        :return: JSON text with the data needed to update the web page.
        """
        if dataSet == 'items':
            return json.dumps({'online': self.plugin.online, 'items': self._item_values()}, default=str)
        return json.dumps({})

    def _item_values(self) -> dict[str, Any]:
        """Return the current values of the items of the plugin by item path, sorted by path."""
        items = sorted(self.plugin.get_item_list(), key=lambda item: item.property.path.lower())
        return {item.property.path: item() for item in items}
