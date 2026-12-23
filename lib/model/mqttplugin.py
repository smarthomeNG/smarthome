#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
#########################################################################
#  Copyright 2019-      Martin Sinn                       m.sinn@gmx.de
#########################################################################
#  This file is part of SmartHomeNG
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
#  along with SmartHomeNG  If not, see <http://www.gnu.org/licenses/>.
#########################################################################

import threading

from lib.module import Modules
from lib.model.smartplugin import SmartPlugin
from lib.shtime import Shtime
from lib.translation import translate as lib_translate

import functools
import itertools
import json
import os


DBGHIGH = 13  # numeric level of logger.dbghigh()
_NO_ITEM = '*no_item*'  # key of a topic's first subscription without item, further ones have a number appended


def compile_select(expression):
    """
    Compile a JMESPath expression for use with select_from_payload()

    :param expression: JMESPath expression, e.g. 'temp' or 'sensors[0].value'
    :type expression:  str
    :return:           compiled expression
    :raises ValueError: if the expression is not valid JMESPath
    """
    import jmespath  # only needed when a select is configured

    try:
        return jmespath.compile(expression)
    except jmespath.exceptions.JMESPathError as e:
        raise ValueError(f"invalid select expression '{expression}': {e}") from e


def select_from_payload(payload, expression):
    """
    Select a part of a parsed payload

    :param payload:    parsed payload (dict or list)
    :param expression: expression compiled by compile_select()
    :return:           the selected value, None if the expression matches nothing
    """
    return expression.search(payload)


class MqttPlugin(SmartPlugin):
    # TODO/FIXME: _item_values is a class-level mutable default, kept (not
    # switched to a None sentinel) so plugins that skip super().__init__()
    # keep working - they just still share this single dict across every
    # MqttPlugin instance/subclass that doesn't set its own (confirmed
    # happening today between mqtt/shelly/tasmota/zigbee2mqtt). __init__
    # below sets the instance-level dict for every plugin that *does* call
    # super().__init__(), covering the common case. Revisit once the
    # 3rd-party plugin fleet has been audited for super().__init__()
    # compliance, then this can become _item_values = None to fail loudly
    # instead of sharing state.
    _item_values = {}  # dict of dicts

    # the mqtt module identifies a subscriber by name, so the numbers are unique across all plugin instances
    _subscription_numbers = itertools.count(1)

    # Initialization of SmartPlugin class called by super().__init__() from the plugin's __init__() method
    def __init__(self):
        """
        Initialization Routine for the mqtt extension class to SmartPlugin
        """
        super().__init__()

        self._item_values = {}  # dict of dicts; instance-specific, see TODO/FIXME above the class attribute

        self._subscribed_topics_lock = threading.Lock()
        self._subscribed_topics = {}  # subscribed topics (a dict of dicts)

        # get instance of MQTT module
        try:
            self.mod_mqtt = Modules.get_instance().get_module(
                'mqtt'
            )  # try/except to handle running in a core version that does not support modules
        except Exception:
            self.mod_mqtt = None
        if self.mod_mqtt is None:
            self.logger.error("Module 'mqtt' not loaded. The plugin is not starting")
            self._init_complete = False
            return

        self._subscriptions_started = False

        # get broker configuration (for display in web interface)
        self.broker_config = self.mod_mqtt.get_broker_config()

    def translate(self, txt, vars=None, block=None):
        """
        Returns translated text for class SmartPlugin
        """
        txt = str(txt)
        if block:
            self.logger.warning(f"unsuported 3. parameter '{block}' used in translation function _( ... )")

        if self._add_translation is None:
            # test initially, if plugin has additional translations
            translation_fn = os.path.join(self._plugin_dir, 'locale.yaml')
            self._add_translation = os.path.isfile(translation_fn)

        if self._add_translation:
            return lib_translate(
                txt, vars, plugin_translations='plugin/' + self.get_shortname(), additional_translations='module/mqtt'
            )
        else:
            return lib_translate(txt, vars, additional_translations='module/mqtt')

    def start_subscriptions(self):
        """
        Start subscription to all topics

        Should be called from the run method of a plugin
        """
        if self.mod_mqtt:
            with self._subscribed_topics_lock:
                for topic in self._subscribed_topics:
                    # start subscription to all items for this topic
                    for item_path in self._subscribed_topics[topic]:
                        self._start_subscription(topic, item_path)

            self._subscriptions_started = True
        return

    def stop_subscriptions(self):
        """
        Stop subscription to all topics

        Should be called from the stop method of a plugin
        """
        if self.mod_mqtt:
            with self._subscribed_topics_lock:
                for topic in self._subscribed_topics:
                    # stop subscription to all items for this topic
                    for item_path, subscription in self._subscribed_topics[topic].items():
                        if subscription['item'] is None:
                            self.logger.info(f'Unsubscribing from topic {topic}')
                        else:
                            self.logger.info(f'Unsubscribing from topic {topic} for item {item_path}')
                        self.mod_mqtt.unsubscribe_topic(self._subscriber_name(topic, item_path), topic)
            self._subscriptions_started = False
        return

    def _subscriber_name(self, topic: str, item_path: str) -> str:
        """
        Return the name under which a subscription is registered in the mqtt module

        :param topic:     subscribed topic
        :param item_path: key of the subscription for this topic
        :return:          name, unique across all plugin instances
        """
        return f'{self.get_shortname()}-{self._subscribed_topics[topic][item_path]["current"]}'

    def remove_item(self, item) -> bool:
        """
        Remove an item and its subscriptions

        A topic is unsubscribed at the broker when no other subscription uses it.

        :param item: item to remove
        :return:     True, if the plugin had stored anything for the item
        """
        unsubscribe = []
        with self._subscribed_topics_lock:
            for topic, subscriptions in list(self._subscribed_topics.items()):
                for item_path, subscription in list(subscriptions.items()):
                    if subscription['item'] is item:
                        unsubscribe.append((self._subscriber_name(topic, item_path), topic))
                        del subscriptions[item_path]
                if not subscriptions:
                    del self._subscribed_topics[topic]
        if self.mod_mqtt:
            for subscriber, topic in unsubscribe:
                self.mod_mqtt.unsubscribe_topic(subscriber, topic)
        self._item_values.pop(item.property.path, None)

        # items without an update trigger are unknown to SmartPlugin
        removed = super().remove_item(item)
        return removed or bool(unsubscribe)

    def rename_item(self, item, old_path: str, new_path: str) -> bool:
        """
        Move the data of a renamed item to its new path

        :param item:     the renamed item
        :param old_path: path before the rename
        :param new_path: path after the rename
        :return:         True
        """
        with self._subscribed_topics_lock:
            for subscriptions in self._subscribed_topics.values():
                if old_path in subscriptions:
                    subscriptions[new_path] = subscriptions.pop(old_path)
        if old_path in self._item_values:
            self._item_values[new_path] = self._item_values.pop(old_path)
        return super().rename_item(item, old_path, new_path)

    def _start_subscription(self, topic, item_path):

        qos = self._subscribed_topics[topic][item_path].get('qos', None)
        payload_type = self._subscribed_topics[topic][item_path].get('payload_type', None)
        callback = self._subscribed_topics[topic][item_path].get('callback', None)
        bool_values = self._subscribed_topics[topic][item_path].get('bool_values', None)
        if self._subscribed_topics[topic][item_path]['item'] is None:
            self.logger.info(f"Subscribing to topic {topic}, payload_type '{payload_type}' - callback={callback}")
        else:
            self.logger.info(f"Subscribing to topic {topic}, payload_type '{payload_type}' - for item '{item_path}'")
        self.mod_mqtt.subscribe_topic(
            self._subscriber_name(topic, item_path),
            topic,
            callback=callback,
            qos=qos,
            payload_type=payload_type,
            bool_values=bool_values,
        )
        return

    def add_subscription(self, topic, payload_type, bool_values=None, item=None, callback=None, select=None):
        """
        Add mqtt subscription to subscribed_topics list

        subscribing is done directly, if subscriptions have been started by self.start_subscriptions()

        An item has one subscription per topic, adding it again replaces the earlier one. Without item, a topic can
        have several subscriptions, which differ in callback, payload_type or bool_values.

        :param topic:        topic to subscribe to
        :param payload_type: payload type of the topic (for this subscription to the topic)
        :param bool_values:  bool values (for this subscription to the topic)
        :param item:         item that should receive the payload as value. Used by the standard handler (if no callback function is specified)
        :param callback:     a plugin can provide an own callback function, if special handling of the payload is needed
        :param select:       JMESPath expression. The standard handler parses the payload as dict and gives the item
                             only the selected part; nothing is written if the expression matches nothing.
                             Overrides payload_type.
        :return:
        """
        compiled_select = None
        if select is not None:
            try:
                compiled_select = compile_select(select)
            except ValueError as e:
                self.logger.error(f"add_subscription: topic '{topic}', not subscribing: {e}")
                return
            payload_type = 'dict'

        with self._subscribed_topics_lock:
            subscriptions = self._subscribed_topics.setdefault(topic, {})
            if callback is None:
                if item is None:
                    callback = self._on_mqtt_message
                else:
                    callback = functools.partial(self._on_mqtt_item_message, item, select=compiled_select)
            subscription = {
                'item': item,
                'qos': None,
                'payload_type': payload_type,
                'callback': callback,
                'bool_values': bool_values,
            }
            if item is None:
                item_path = self._no_item_key(subscriptions, subscription)
            else:
                item_path = item.property.path
            # a repeated subscription keeps its number, so the mqtt module replaces the earlier one
            previous = subscriptions.get(item_path)
            subscription['current'] = previous['current'] if previous else next(self._subscription_numbers)
            subscriptions[item_path] = subscription

        if self._subscriptions_started:
            # directly subscribe to added subscription, if subscribtions are started
            self._start_subscription(topic, item_path)
        return

    def _no_item_key(self, subscriptions: dict, subscription: dict) -> str:
        """
        Return the key under which a subscription without item is stored

        :param subscriptions: subscriptions of the topic
        :param subscription:  subscription to store
        :return:              key of the equal subscription if there is one, otherwise an unused key
        """
        for key, existing in subscriptions.items():
            if all(
                existing[name] == subscription[name] for name in ('item', 'callback', 'payload_type', 'bool_values')
            ):
                return key
        if _NO_ITEM not in subscriptions:
            return _NO_ITEM
        return f'{_NO_ITEM}{next(self._subscription_numbers)}'

    def publish_topic(self, topic, payload, item=None, qos=None, retain=False, bool_values=None):
        """
        Publish a topic to mqtt

        :param topic:        topic to publish
        :param payload:      payload to publish
        :param item:         item (if relevant)
        :param qos:          qos for this message (optional)
        :param retain:       retain flag for this message (optional)
        :param bool_values:  bool values (for publishing this topic, optional)
        :return:
        """
        self.mod_mqtt.publish_topic(self.get_shortname(), topic, payload, qos, retain, bool_values)
        if item is not None:
            self.logger.dbghigh(
                f"publish_topic: Item '{item.property.path}' -> topic '{topic}', payload '{payload}', QoS '{qos}', retain '{retain}'"
            )
            # Update dict for periodic updates of the web interface
            self._update_item_values(item, payload)
        else:
            self.logger.dbghigh(f"publish_topic: topic '{topic}', payload '{payload}', QoS '{qos}', retain '{retain}'")
        return

    # ----------------------------------------------------------------------------------------
    #  methods to handle the broker connection
    # ----------------------------------------------------------------------------------------

    _broker_version = '?'
    _broker = {}
    broker_config = {}
    broker_monitoring = False

    def get_broker_info(self):
        if self.mod_mqtt:
            (self._broker, self.broker_monitoring) = self.mod_mqtt.get_broker_info()

    def broker_uptime(self):
        """
        Return formatted uptime of broker
        """
        if self.shtime is None:
            self.shtime = Shtime.get_instance()
        try:
            return self.shtime.seconds_to_displaystring(int(self._broker['uptime']))
        except Exception:
            return '-'

    def mqtt_init(self):
        """
        Dummy method - should not be called any more
        :return: Bool value True
        :rtype: bool
        """
        self.logger.warning(
            "'mqtt_init()' method called. it is not used anymore. The Plugin should remove the call to mqtt_init(), use 'super.__init__()' instead"
        )
        pass
        return True

    # -----------------------------------------------------------------------

    def _on_mqtt_message(self, topic, payload, qos=None, retain=None):
        """
        Callback function to handle received messages

        :param topic:
        :param payload:
        :param qos:
        :param retain:
        """
        self.logger.debug(
            f"_on_mqtt_message: Received topic '{topic}', payload '{payload} (type {type(payload)})', QoS '{qos}', retain '{retain}' "
        )

        # get item for topic
        if self._subscribed_topics.get(topic, None):
            # at least 1 item has subscribed to this topic
            for subscription in list(self._subscribed_topics[topic].values()):
                item = subscription.get('item', None)
                if item is not None:
                    self._on_mqtt_item_message(item, topic, payload, qos, retain)
        else:
            self.logger.error(f"_on_mqtt_message: No definition found for subscribed topic '{topic}'")
        return

    def _on_mqtt_item_message(self, item, topic, payload, qos=None, retain=None, select=None):
        """
        Default callback of an item subscription: deliver the payload to this item only

        :param item:    item that receives the payload
        :param topic:   topic of the received message
        :param payload: payload, cast to the payload type of the item's subscription
        :param qos:
        :param retain:
        :param select:  expression compiled by compile_select(); the item receives only the selected part of the payload
        """
        if select is not None:
            payload = select_from_payload(payload, select)
            if payload is None:
                return
        if self.logger.isEnabledFor(DBGHIGH):
            self._log_item_message(item, topic, payload, qos, retain)
        item(payload, self.get_shortname())
        # Update dict for periodic updates of the web interface
        self._update_item_values(item, payload)

    def _log_item_message(self, item, topic, payload, qos, retain):
        """Log a message delivered to an item; changes of the item value are logged at dbghigh, repeats at debug level"""
        try:
            log_info = float(payload) != float(item())
        except (ValueError, TypeError):
            log_info = str(payload) != str(item())
        log = self.logger.dbghigh if log_info else self.logger.debug
        log(
            f"_on_mqtt_message: Received topic '{topic}', payload '{payload}' (item-type {item.type()}), QoS '{qos}', retain '{retain}' for item '{item.property.path}' (value={item()})"
        )

    def _update_item_values(self, item, payload):
        """
        Update dict for periodic updates of the web interface

        :param item:
        :param payload:
        """
        if not self._item_values.get(item.property.path):
            self._item_values[item.property.path] = {}
        if isinstance(payload, bool):
            self._item_values[item.property.path]['value'] = str(payload)
        elif isinstance(payload, (dict, list)):
            self._item_values[item.property.path]['value'] = json.dumps(payload)
        else:
            self._item_values[item.property.path]['value'] = payload
        self._item_values[item.property.path]['last_update'] = item.last_update().strftime('%d.%m.%Y %H:%M:%S')
        self._item_values[item.property.path]['last_change'] = item.last_change().strftime('%d.%m.%Y %H:%M:%S')
        return


from lib.model.smartplugin import SmartPluginWebIf
# try:
#     from jinja2 import Environment, FileSystemLoader
# except:
#     pass
# from lib.module import Modules


class MqttPluginWebIf(SmartPluginWebIf):
    def translate(self, txt, vars=None):
        """
        Returns translated text for class SmartPluginWebIf

        This method extends the jinja2 template engine _( ... ) -> translate( ... )
        """
        txt = str(txt)

        if self.plugin._add_translation is None:
            # test initially, if plugin has additional translations
            translation_fn = os.path.join(self.plugin._plugin_dir, 'locale.yaml')
            self.plugin._add_translation = os.path.isfile(translation_fn)

        if self.plugin._add_translation:
            return lib_translate(
                txt,
                vars,
                plugin_translations='plugin/' + self.plugin.get_shortname(),
                module_translations='module/http',
                additional_translations='module/mqtt',
            )
        else:
            return lib_translate(txt, vars, module_translations='module/http', additional_translations='module/mqtt')
