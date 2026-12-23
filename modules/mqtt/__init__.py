#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
#########################################################################
#  Copyright 2018-      Martin Sinn                         m.sinn@gmx.de
#########################################################################
#  This file is part of SmartHomeNG.
#
#  MQTT is a machine-to-machine (M2M)/"Internet of Things" connectivity
#  protocol. It was designed as an extremely lightweight publish/subscribe
#  messaging transport.
#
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


import threading
import logging
import json

# import os
import platform
import inspect

from importlib.metadata import version

import paho.mqtt.client as mqtt

from lib.model.module import Module
from lib.shtime import Shtime
from lib.utils import Utils


class Mqtt(Module):
    version = '1.8.3'
    longname = 'MQTT module for SmartHomeNG'

    __plugif_CallbackTopics = {}  # for plugin interface
    __plugif_Sub = None

    _parameters: dict  # set by lib.module before __init__() is called
    _broker_version = '?'
    _broker = {}

    def __init__(self, sh):
        """
        Initialization Routine for the module
        """
        # TO DO: Shortname anders setzen (oder warten bis der Modul Loader es beim Laden setzt)
        self._shortname = self.__class__.__name__
        self._shortname = self._shortname.lower()

        self.logger = logging.getLogger(__name__)
        self._sh = sh
        self.shtime = Shtime.get_instance()
        self.logger.debug("Module '{}': Initializing".format(self._shortname))

        # get the parameters for the plugin (as defined in metadata plugin.yaml):
        self.logger.debug("Module '{}': Parameters = '{}'".format(self._shortname, dict(self._parameters)))
        try:
            self.broker_hostname = self._parameters['broker_host']
            self.broker_port = self._parameters['broker_port']
            self.broker_client = self._parameters['broker_client']
            self.broker_monitoring = self._parameters['broker_monitoring']
            self.qos = self._parameters['qos']
            self.last_will_topic = self._parameters['last_will_topic']
            self.last_will_payload = self._parameters['last_will_payload']
            self.birth_topic = self._parameters['birth_topic']
            self.birth_payload = self._parameters['birth_payload']
            self.bool_values = self._parameters['bool_values']
            # self.publish_items = self._parameters['publish_items']
            # self.items_topic_prefix = self._parameters['items_topic_prefix']
            self.username = self._parameters['user']
            self.password = self._parameters['password']

            # self.tls = self._parameters['tls']
            # self.ca_certs = self._parameters['ca_certs']
            # self.acl = self._parameters['acl'].lower()
        except KeyError as e:
            self.logger.critical(
                "Module '{}': Inconsistent module (invalid metadata definition: {} not defined)".format(
                    self._shortname, e
                )
            )
            self._init_complete = False
            return

        # broker_ip of a broker given by name is known once the connection is established
        if Utils.is_ip(self.broker_hostname):
            self.broker_ip = self.broker_hostname
            self.broker_hostname = ''
        else:
            self.broker_ip = ''

        # handle last_will and birth topic configuration
        if (self.last_will_topic != '') and (self.last_will_topic[-1] == '/'):
            self.last_will_topic = self.last_will_topic[:-1]
        if self.birth_topic == '':
            self.birth_topic = self.last_will_topic
        else:
            if self.birth_topic[-1] == '/':
                self.birth_topic = self.birth_topic[:-1]

        # if self.items_topic_prefix [-1] != '/':
        #     self.items_topic_prefix = self.items_topic_prefix + '/'

        if self.password == '':
            self.password = None

        #
        # check paho.mqtt version
        #
        self.paho_ver = 0
        try:
            self.paho_ver = int(version('paho_mqtt').split('.')[0])
        except Exception as e:
            self.logger.error(f'unable to determin paho_mqtt version: {e}')
        if self.paho_ver not in (1, 2):
            self.logger.error(
                f'unsupported version of paho_mqtt installed: {version("paho_mqtt")}, module will possibly not work'
            )

        # tls ...
        # ca_certs ...

        # _subscribed_topics is a datastructure to keep track of subscribed topics
        # and the needed additional information
        #  - who subscribed to the topic
        #  - kind of subscriber (logic, plugin, ...)
        #  - datatype of payload
        #
        # <topic1>:
        #     <subscriber1_name>:
        #         subsciber_type: 'logic'
        #         callback: 'logic1name'
        #         payload_type: 'str'
        #     <subscriber2_name>:
        #         subsciber_type: 'logic'
        #         callback: 'logic2name'
        #         payload_type: 'dict'
        # <topic2>:
        #     <subscriber3_name>:
        #         subsciber_type: 'plugin'
        #         callback: obj_callback3
        #         payload_type: 'str'
        #     <subscriber4_name>:
        #

        self._subscribed_topics_lock = threading.Lock()
        self._subscribed_topics = {}  # subscribed topics

        self.logicpayloadtypes = {}  # payload types for subscribed topics for triggering logics

        # ONLY used for multiinstance handling of plugins?
        # # needed because self.set_attr_value() can only set but not add attributes
        # self.at_instance_name = self.get_instance_name()
        # if self.at_instance_name != '':
        #     self.at_instance_name = '@' + self.at_instance_name

        self._connected = False
        self._connect_failed = False
        self._got_disconnected = False
        self._refused_code = None  # CONNACK code of the last connection attempt, if the broker refused it

        # tls ...
        # ca_certs ...

    def start(self):
        """
        This method starts the mqtt module

        It is called by lib.module and should not be called otherwise.
        """
        self.logger.dbghigh(self.translate("Methode '{method}' aufgerufen", {'method': 'start()'}))

        self._connect_to_broker()

        # self.alive = True
        self._client.loop_start()
        self.logger.debug('MQTT client loop started')
        # set the name of the paho thread for this plugin instance
        try:
            self._client._thread.name = 'modules.' + self.get_fullname() + '.paho_client'
        except Exception:
            self.logger.warning('Unable to set name for paho thread')

    def stop(self):
        """
        This method stops the mqtt module

        It is called by lib.module and should not be called otherwise.
        """
        #        self.logger.debug("Module '{}': Shutting down".format(self.shortname))
        self.logger.dbghigh(self.translate("Methode '{method}' aufgerufen", {'method': 'stop()'}))

        self._disconnect_from_broker()
        # self.alive = False

    # ----------------------------------------------------------------------------------------
    #  methods to handle the broker connection
    # ----------------------------------------------------------------------------------------

    def _connect_to_broker(self):
        """
        Set up the client and request the connection to the MQTT broker

        The connection is established by paho's network thread, which resolves the broker name on every attempt
        and retries until the broker is reached.
        """
        clientname = platform.uname()[1] + '.' + self.broker_client
        self.logger.info(
            "Connecting to broker '{}:{}'. Starting mqtt client '{}'".format(
                self.broker_hostname or self.broker_ip, self.broker_port, clientname
            )
        )
        if self.paho_ver <= 1:
            self.logger.info('starting mqtt client with API version 1')
            self._client = mqtt.Client(client_id=clientname)
        else:
            self.logger.info('starting mqtt client with API version 2')
            self._client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1, client_id=clientname)

        # set testament, if configured
        if (self.last_will_topic != '') and (self.last_will_payload != ''):
            retain = False
            if (self.birth_topic != '') and (self.birth_payload != ''):
                retain = True
            self._client.will_set(self.last_will_topic, self.last_will_payload, self.qos, retain=retain)
            self.logger.debug(
                "- Last will set to topic '{}' and payload '{}' with retain set to '{}'".format(
                    self.last_will_topic, self.last_will_payload, retain
                )
            )

        if self.username != '':
            self._client.username_pw_set(self.username, self.password)
            self.logger.debug("- Using broker login information user '{}' and password".format(self.username))
        self._client.on_connect = self._on_connect
        self._client.on_connect_fail = self._on_connect_fail
        self._client.on_disconnect = self._on_disconnect
        self._client.on_log = self._on_mqtt_log
        self._client.on_message = self._on_mqtt_message

        self._client.reconnect_delay_set(min_delay=1, max_delay=10)
        self._client.connect_async(self.broker_hostname or self.broker_ip, self.broker_port, 60)

    def _on_connect_fail(self, client, userdata):
        """
        Callback function called, if the broker can not be reached
        """
        log = self.logger.debug if self._connect_failed else self.logger.warning
        log('MQTT broker can not be reached. No messages are sent/received until the broker can be reached')
        self._connect_failed = True

    def _disconnect_from_broker(self):
        """
        Stop all communication with MQTT broker

        Subscriptions are not removed one by one: the client uses a clean session, so the broker drops them
        with the connection.
        """
        self.logger.info(
            "Stopping mqtt client '{}'. Disconnecting from broker.".format(self._client._client_id.decode('utf-8'))
        )
        if (self.last_will_topic != '') and (self.last_will_payload != ''):
            if (self.birth_topic != '') and (self.birth_payload != ''):
                self._client.publish(
                    self.last_will_topic, self.last_will_payload + ' (shutdown)', self.qos, retain=True
                )
                self.logger.debug(
                    "- Disconnect: Last will sent with topic '{}' and payload '{}' and retain set to '{}'".format(
                        self.last_will_topic, self.last_will_payload, True
                    )
                )

        self._connected = False
        self._client.disconnect()
        self._client.loop_stop()
        self.logger.debug('MQTT client loop stopped')

    def _log_brokerinfo(self, payload):
        """
        Log info about broker connection
        """
        payload = self.cast_from_mqtt('str', payload)
        if self.broker_hostname == '':
            address = str(self.broker_ip) + ':' + str(self.broker_port)
        else:
            address = self.broker_hostname + ' (' + str(self.broker_ip) + ':' + str(self.broker_port) + ')'
        self.logger.info("Connected to broker '{}' at address {}".format(str(payload), address))

    def broker_uptime(self):
        """
        Return formatted uptime of broker
        """
        try:
            return self.shtime.seconds_to_displaysting(int(self._broker['uptime']))
        except (ValueError, TypeError, ZeroDivisionError):
            return '-'

    def get_broker_info(self):
        """
        Return the collected broker information

        :return: Broker information
        :rtype: dict
        """
        return (self._broker, self.broker_monitoring)

    def get_broker_config(self):
        """
        Return the configuration of the broker connection

        :return: Broker configuration
        :rtype: dict
        """
        broker_config = {}
        if self.broker_hostname:
            broker_config['host'] = self.broker_hostname
        elif self.broker_ip == '127.0.0.1':
            broker_config['host'] = 'localhost'
        else:
            broker_config['host'] = self.broker_ip
        broker_config['port'] = self.broker_port
        broker_config['user'] = self.username
        broker_config['password'] = '-'
        broker_config['qos'] = self.qos
        # broker_config['acl'] = self.acl
        return broker_config

    # ----------------------------------------------------------------------------------------
    #  methods to handle mqtt
    # ----------------------------------------------------------------------------------------

    def _add_subscription_definition(
        self, topic, subscription_source, subscriber_type, callback, payload_type, bool_values, qos=None
    ):
        """
        Add a subscription definition to a defined topic in the _subscribed_topics data

        :param topic:
        :param subscription_source:
        :param subscriber_type:
        :param callback:
        :param payload_type:
        :param bool_values:
        :param qos:          quality of service requested by this subscriber, None for the default of the module
        """
        if self._subscribed_topics[topic].get(subscription_source, None):
            self.logger.warning(
                "_add_subscription_definition: Subscription to topic '{}' from subscription_source '{}' already exisis, overwriting it".format(
                    topic, subscription_source
                )
            )
        self._subscribed_topics[topic][subscription_source] = {}
        self._subscribed_topics[topic][subscription_source]['subscriber_type'] = subscriber_type.lower()
        self._subscribed_topics[topic][subscription_source]['callback'] = callback
        self._subscribed_topics[topic][subscription_source]['payload_type'] = payload_type
        self._subscribed_topics[topic][subscription_source]['bool_values'] = bool_values
        self._subscribed_topics[topic][subscription_source]['qos'] = qos
        self.logger.info(
            "_add_subscription_definition: {} '{}' is subscribing to topic '{}'".format(
                subscriber_type, subscription_source, topic
            )
        )
        return

    def subscribe_topic(
        self, source, topic, callback=None, qos=None, payload_type='str', item_type=None, bool_values=None
    ):
        """
        method to subscribe to a topic

        this function is to be called from plugins, which are utilizing the mqtt module

        :param source:       name of plugin or logic which want's to publish a topic
        :param topic:        topic to subscribe to
        :param callback:     plugin callback function or name of logic for logics-callbacks
        :param qos:          Optional: quality of service (0-2) otherwise the default of the mqtt plugin will be used.
                             With several subscribers, the broker delivers the topic with the highest one
        :param payload_type: Optional: 'str', 'num', 'bool', 'list', 'dict', 'scene', 'bytes'
        :param item_type:    Type of item (used for casting)
        :param bool_values:  List with values used for representation of bool items
        :type source:        str
        :type topic:         str
        :type callback:      str (if logic) or function (if called from MqttPlugin class)
        :type qos:           int
        :type payload_type:  str
        :type item_type:     str or None
        :type bool_values:   list or None
        """
        if bool_values is None:
            bool_values = self.bool_values

        source_type = self._get_caller_type()
        self.logger.debug(
            "'{}()' - called from {} by '{}()'".format(inspect.stack()[0][3], source_type, inspect.stack()[1][3])
        )
        # self.logger.debug("subscribe_topic: inspect.stack()[2][3] = '{}', inspect.stack()[3][3] = '{}'".format(inspect.stack()[2][3], inspect.stack()[3][3]))

        if qos is not None and qos not in (0, 1, 2):
            self.logger.warning(
                f"subscribe_topic: topic '{topic}', source '{source}': Invalid qos '{qos}', using default"
            )
            qos = None

        if bool_values:
            if not (isinstance(bool_values, list) and len(bool_values) == 2):
                self.logger.warning(
                    "subscribe_topic: topic '{}', source '{}': Invalid bool_values specified ('{}') - Ignoring bool_values".format(
                        topic, source, bool_values
                    )
                )

        if payload_type.lower() not in ['str', 'num', 'bool', 'list', 'dict', 'scene', 'bytes', 'dict/str']:
            self.logger.warning(
                "Invalid payload-datatype '{}' specified for {} '{}', ignored".format(
                    payload_type, source_type, callback
                )
            )
            payload_type = 'str'

        with self._subscribed_topics_lock:
            known_topic = bool(self._subscribed_topics.get(topic))
            previous_qos = self._topic_qos(topic)
            if not known_topic:
                self.logger.info(f"subscribe_topic: Adding topic '{topic}'")
                self._subscribed_topics[topic] = {}
            self._add_subscription_definition(topic, source, source_type, callback, payload_type, bool_values, qos)
            topic_qos = self._topic_qos(topic)

        if known_topic and topic_qos <= previous_qos:
            self.logger.info(f"subscribe_topic: A MQTT Subscription to topic '{topic}' already exists")
            return

        try:
            result, mid = self._client.subscribe(topic, qos=topic_qos)
            self.logger.info(
                f"subscribe_topic: mqtt module is subscribing to topic '{topic}' with qos={topic_qos} at broker (result={result}, mid={mid})"
            )
        except Exception as e:
            self.logger.critical(
                f"subscribe_topic: mqtt module tried to subscribe to topic '{topic}' for callback {callback}, exception: {e}"
            )

    def unsubscribe_topic(self, source, topic):
        """
        method to unsubscribe from a topic

        this function is to be called from plugins, which are utilizing the mqtt module

        :param source:       name of logic which want's to publish a topic
        :param topic:        topic to unsubscribe from
        """
        source_type = self._get_caller_type()
        self.logger.debug(
            "'{}()' - called from {} by '{}()'".format(inspect.stack()[0][3], source_type, inspect.stack()[1][3])
        )

        if not self._subscribed_topics.get(topic, None):
            # the topic is not subscribed
            self.logger.info("unsubscribe_topic: NO MQTT Subscription to topic '{}' exists".format(topic))
            return

        if not self._subscribed_topics[topic].get(source, None):
            # the topic is not subscribed by this source
            self.logger.info("unsubscribe_topic: Topic '{}' is not subscribed by '{}'".format(topic, source))
            return

        self.logger.info("unsubscribe_topic: Subscription to topic '{}' for '{}' is removed".format(topic, source))
        needUnsubscribe = False
        with self._subscribed_topics_lock:
            # delete subscription-source for this topic
            del self._subscribed_topics[topic][source]
            if self._subscribed_topics[topic] == {}:
                # unsubscribe on broker needed, if no source is subscribing the topic any more
                del self._subscribed_topics[topic]
                needUnsubscribe = True
        if needUnsubscribe:
            # Unsubscribe without lock (to avoid deadlock)
            self._client.unsubscribe(topic)

        return

    def _topics(self) -> list[str]:
        """
        Return a snapshot of the subscribed topics

        :return: subscribed topics
        """
        with self._subscribed_topics_lock:
            return list(self._subscribed_topics)

    def _trigger_logic(self, subscription_dict, topic, payload):
        """
        This method is called by on_mqtt_message to trigger the right logic

        :param subscription_dict:
        :param topic:             Topic of message received via mqtt
        :param payload:           Payload of message received via mqtt

        :return:
        :rtype: bool
        """
        datatype = subscription_dict.get('payload_type', 'foo')
        bool_values = subscription_dict.get('bool_values', None)
        payload = self.cast_from_mqtt(datatype, payload, bool_values)
        logic = subscription_dict.get('callback', None)

        subscription_found = False
        if logic:
            self.logger.info(
                "_trigger_logic: Using topic '%s', payload '%s (type %s)' for triggering logic '%s'",
                topic,
                payload,
                datatype,
                logic,
            )
            self._sh.logics.trigger_logic(logic, source='mqtt', by=topic, value=payload)
            subscription_found = True

        return subscription_found

    def _callback_to_plugin(self, plugin_name, subscription_dict, topic, payload, qos, retain):
        """
        This method is called by on_mqtt_message to callback the right plugin

        :param plugin_name:       Name of the plugin with the callback function
        :param subscription_dict:
        :param topic:             Topic of message received via mqtt
        :param payload:           Payload of message received via mqtt
        :param qos:
        :param retain:

        :return:
        :rtype: bool
        """
        datatype = subscription_dict.get('payload_type', 'foo')
        bool_values = subscription_dict.get('bool_values', None)
        payload = self.cast_from_mqtt(datatype, payload, bool_values)

        plugin = subscription_dict.get('callback', None)

        subscription_found = False
        if plugin:
            self.logger.info(
                "_callback_to_plugin: Using topic '%s', payload '%s' (type %s) for callback to plugin '%s' %s",
                topic,
                payload,
                datatype,
                plugin_name,
                plugin,
            )

            # s elf._sh.logics.trigger_logic(logic, source='mqtt', by=topic, value=payload)
            plugin(topic, payload, qos, retain)
            subscription_found = True
        else:
            self.logger.error("_callback_to_plugin: callback for plugin '{}' not defined".format(plugin_name))

        return subscription_found

    def _on_mqtt_message(self, client, userdata, message):
        """
        Callback function to handle received messages for items and logics

        An exception raised by a subscriber is logged; the remaining subscribers still get the message.

        :param client:    the client instance for this callback
        :param userdata:  the private user data as set in Client() or userdata_set()
        :param message:   an instance of MQTTMessage.
                          This is a class with members topic, payload, qos, retain.
        """
        self.logger.debug(
            "_on_mqtt_message: RECEIVED topic '%s', payload '%s, QoS '%s', retain '%s'",
            message.topic,
            message.payload,
            message.qos,
            message.retain,
        )

        subscibed_topics = self._topics()

        # look for subscriptions to the received topic
        subscription_found = False
        for topic in subscibed_topics:
            topics_equal = False
            if (topic.find('+') != -1) or (topic.find('#') != -1):
                topics_equal = False
                wc_topic = topic.split('/')
                msg_topic = message.topic.split('/')

                equal = False
                if (len(wc_topic) == len(msg_topic)) or (
                    wc_topic[len(wc_topic) - 1] == '#' and (len(wc_topic) <= len(msg_topic))
                ):
                    equal = True
                    for i in range(len(wc_topic)):
                        if not (wc_topic[i] == msg_topic[i] or wc_topic[i] == '+' or wc_topic[i] == '#'):
                            equal = False
                    if equal:
                        topics_equal = True

            if (topic == message.topic) or topics_equal:
                # a subscriber can be removed while the message is delivered
                with self._subscribed_topics_lock:
                    subscriptions = list(self._subscribed_topics.get(topic, {}).items())

                for subscription, definition in subscriptions:
                    self.logger.debug("_on_mqtt_message: subscription '%s': %s", subscription, definition)
                    subscriber_type = definition.get('subscriber_type', None)
                    try:
                        if subscriber_type == 'plugin':
                            subscription_found = self._callback_to_plugin(
                                subscription, definition, message.topic, message.payload, message.qos, message.retain
                            )
                        elif subscriber_type == 'logic':
                            subscription_found = self._trigger_logic(definition, message.topic, message.payload)
                        else:
                            self.logger.error(
                                "_on_mqtt_message: received topic for unknown subscriber_type '{}'".format(
                                    subscriber_type
                                )
                            )
                    except UnicodeDecodeError:
                        self.logger.warning(
                            f"_on_mqtt_message: received ill-formed message with topic '{message.topic}', payload '{message.payload}', discarding"
                        )
                        return
                    except Exception as e:
                        # paho ends its network thread on an exception leaving this callback
                        subscription_found = True
                        self.logger.exception(
                            f"_on_mqtt_message: {subscriber_type} '{subscription}' failed to process topic '{message.topic}': {e.__class__.__name__}: {e}"
                        )

        if not subscription_found:
            if not self._handle_broker_infos(message):
                self.logger.error(
                    "_on_mqtt_message: Received topic '{}', payload '{}', QoS '{}', retain '{}' WITHOUT matching item/logic".format(
                        message.topic, message.payload, message.qos, message.retain
                    )
                )

    # ----------------------------------------------------------------------------------------

    def _topic_qos(self, topic: str) -> int:
        """
        Return the QoS to subscribe a topic with; the caller holds ``self._subscribed_topics_lock``

        :param topic: topic to get the QoS for
        :return:      highest QoS (0..2) of the topic's subscribers, the default of the module if there are none
        """
        requested = [definition.get('qos') for definition in self._subscribed_topics.get(topic, {}).values()]
        return max((int(self.qos if qos is None else qos) for qos in requested), default=int(self.qos))

    def _on_mqtt_log(self, client, userdata, level, buf):
        if str(buf).startswith('Caught exception'):
            self.logger.error(f'_on_log: {buf} - client={client}, userdata={userdata}, level={level}')
        else:
            self.logger.debug(
                f'_on_log: {buf} - client={client}, userdata={userdata}, level={level} - dir(client)={dir(client)}'
            )
            self.logger.debug(
                f'_on_log: {buf} - client={client}, userdata={userdata}, level={level} - dir(client.__class__)={dir(client.__class__)}'
            )
        return

    def _subscribe_broker_infos(self):
        """
        Subscribe to broker's infos

        This method is called from on_connect
        """
        self._client.subscribe('$SYS/broker/version', qos=0)
        self._client.subscribe('$SYS/broker/clients/active', qos=0)
        self._client.subscribe('$SYS/broker/subscriptions/count', qos=0)
        self._client.subscribe('$SYS/broker/messages/stored', qos=0)

        if self.broker_monitoring:
            self._client.subscribe('$SYS/broker/uptime', qos=0)
            self._client.subscribe('$SYS/broker/retained messages/count', qos=0)
            self._client.subscribe('$SYS/broker/load/messages/received/1min', qos=0)
            self._client.subscribe('$SYS/broker/load/messages/received/5min', qos=0)
            self._client.subscribe('$SYS/broker/load/messages/received/15min', qos=0)
            self._client.subscribe('$SYS/broker/load/messages/sent/1min', qos=0)
            self._client.subscribe('$SYS/broker/load/messages/sent/5min', qos=0)
            self._client.subscribe('$SYS/broker/load/messages/sent/15min', qos=0)
        return

    def _handle_broker_infos(self, message):

        if message.topic == '$SYS/broker/clients/active':
            self._broker['active_clients'] = message.payload.decode('utf-8')
        elif message.topic == '$SYS/broker/subscriptions/count':
            self._broker['subscriptions'] = message.payload.decode('utf-8')
        elif message.topic == '$SYS/broker/messages/stored':
            self._broker['stored_messages'] = message.payload.decode('utf-8')
        elif message.topic == '$SYS/broker/retained messages/count':
            self._broker['retained_messages'] = message.payload.decode('utf-8')
        elif message.topic == '$SYS/broker/uptime':
            self._broker['uptime'] = message.payload.decode('utf-8').split(' ')[0]
        elif message.topic == '$SYS/broker/load/messages/received/1min':
            self._broker['msg_rcv_1min'] = message.payload.decode('utf-8')
        elif message.topic == '$SYS/broker/load/messages/received/5min':
            self._broker['msg_rcv_5min'] = message.payload.decode('utf-8')
        elif message.topic == '$SYS/broker/load/messages/received/15min':
            self._broker['msg_rcv_15min'] = message.payload.decode('utf-8')
        elif message.topic == '$SYS/broker/load/messages/sent/1min':
            self._broker['msg_snt_1min'] = message.payload.decode('utf-8')
        elif message.topic == '$SYS/broker/load/messages/sent/5min':
            self._broker['msg_snt_5min'] = message.payload.decode('utf-8')
        elif message.topic == '$SYS/broker/load/messages/sent/15min':
            self._broker['msg_snt_15min'] = message.payload.decode('utf-8')
        elif message.topic == '$SYS/broker/version':
            self._log_brokerinfo(message.payload)
            self._broker['version'] = message.payload.decode('utf-8')
            # self._client.unsubscribe('$SYS/broker/version')
        else:
            return False

        self.logger.debug("_handle_broker_infos: $SYS/broker info = '{}'".format(self._broker))
        return True

    def _on_connect(self, client, userdata, flags, reason_code, properties=None):
        """
        Callback function called when the broker has answered a connection request

        :param reason_code: CONNACK code as integer, 0 if the connection is accepted

        An exception leaving this callback ends paho's network thread.
        """
        if reason_code == 0:
            if self._got_disconnected:
                self.logger.notice('Reconnected to broker')
                self._got_disconnected = False
            else:
                self.logger.info(f"Connection returned result '{str(reason_code)}' (userdata={userdata})")
            self._connected = True
            self._refused_code = None
            if self._connect_failed:
                self.logger.warning('MQTT broker has been reached')
                self._connect_failed = False
            self._update_broker_ip(client)

            # sent on every connect: the broker publishes the last will when a connection is lost
            if (self.birth_topic != '') and (self.birth_payload != ''):
                try:
                    client.publish(self.birth_topic, self.birth_payload, self.qos, retain=True)
                except ValueError as e:
                    self.logger.error(f"Unable to publish the birth message to topic '{self.birth_topic}': {e}")

            self._subscribe_broker_infos()

            # subscribe to topics to listen for items
            for topic in self._topics():
                with self._subscribed_topics_lock:
                    qos = self._topic_qos(topic)
                try:
                    self._client.subscribe(topic, qos=qos)
                except ValueError as e:
                    self.logger.error(f"Unable to subscribe to topic '{topic}': {e}")

            self.logger.info(f'subscribed topics: {self._topics()}')

            return

        # paho keeps trying to connect, so only the first of equal refusals is logged above debug level
        if reason_code == self._refused_code:
            log = self.logger.debug
        elif reason_code in (mqtt.CONNACK_REFUSED_BAD_USERNAME_PASSWORD, mqtt.CONNACK_REFUSED_NOT_AUTHORIZED):
            log = self.logger.error
        else:
            log = self.logger.warning
        self._refused_code = reason_code
        log(
            f"MQTT broker refused the connection: {mqtt.connack_string(reason_code)} (code {reason_code}, user '{self.username}')"
        )

    def _update_broker_ip(self, client):
        """
        Read the address of a broker given by name from the connection, keeping the previous one if it can't be read

        :param client: connected paho client
        """
        sock = client.socket()
        if not self.broker_hostname or sock is None:
            return
        try:
            self.broker_ip = sock.getpeername()[0]
        except OSError as e:  # the broker has already reset the connection
            self.logger.debug(f'Unable to read the address of the broker: {e}')

    def _on_disconnect(self, client, userdata, reason_code, properties=None):
        """
        Callback function called on disconnect

        :param reason_code: error code of the paho client as integer, 0 if the module has requested the disconnect
        """
        if reason_code == 0:
            self.logger.info(f'Disconnection was successful ({reason_code})')
        elif self._refused_code is not None:
            self.logger.debug(f'Refused connection has been closed ({reason_code})')
        else:
            self.logger.warning(f'Disconnected from broker: {mqtt.error_string(reason_code)} (code {reason_code})')
            self._got_disconnected = True

    # ---------------------------------------------------------------------------------
    # Following functions build the interface for other plugins which want to use MQTT
    #

    def _get_caller_type(self):
        """
        determine if called from logic or plugin

        :return: caller type ('Plugin' | 'Logic' | 'Unknown')
        :rtype: str
        """
        caller = inspect.stack()[2][1]
        split = caller.split('/')
        self.logger.debug("_get_caller_type: inspect.stack()[2][1] = '{}', split = {}".format(caller, split))
        if split[-3] == 'lib' and split[-2] == 'model':
            source_type = 'Plugin'
        elif split[-3] == 'plugins':
            source_type = 'Plugin'
        elif split[-2] == 'logics':
            source_type = 'Logic'
        else:
            source_type = 'Unknown'
            self.logger.info("_get_caller_type: inspect.stack()[2][1] = '{}', split = {}".format(caller, split))

        return source_type

    def publish_topic(self, source, topic, payload, qos=None, retain=False, bool_values=None):
        """
        method to publish a topic

        this method is to be called from plugins or logics

        :param source:     name of plugin or logic which want's to publish a topic
        :param topic:      topic to publish to
        :param payload:    payload to publish
        :param qos:        quality of service (optional) otherwise the default of the mqtt plugin will be used
        :param retain:     retain flag (optional)
        """
        if bool_values is None:
            bool_values = self.bool_values

        source_type = self._get_caller_type()
        self.logger.info(
            "'{}()' - called from {} by '{}()'".format(inspect.stack()[0][3], source_type, inspect.stack()[1][3])
        )
        # self.logger.info("inspect.stack()[1][1] = '{}', split = {}".format(inspect.stack()[1][1], inspect.stack()[1][1].split('/')))

        if not self._connected:
            return False

        if qos is None:
            qos = self.qos
        self.logger.info(
            "{} '{}' is publishing topic '{}' with payload '{}' (qos={}, retain={})".format(
                source_type, source, topic, payload, qos, retain
            )
        )
        payload = self.cast_to_mqtt(payload, bool_values)
        try:
            self._client.publish(topic=topic, payload=payload, qos=qos, retain=retain)
            self.logger.info(
                "{} '{}' has published topic '{}' with payload '{}'".format(source_type, source, topic, payload)
            )
        except Exception as e:
            self.logger.error("{}: Publish exception '{}'".format(inspect.stack()[0][3], e))
            return False
        return True

    # ----------------------------------------------------------------------------------------
    #  casting methods
    # ----------------------------------------------------------------------------------------

    def cast_from_mqtt(self, datatype, raw_data, bool_values=None):
        """
        Cast payload data to SmartHomeNG datatypes

        :param datatype:  datatype to which the data should be casted to
        :param raw_data:  data as received from the mqtt broker
        :type datatype:   str
        :type raw_data:   str

        :return:          data casted to the datatype of the item it should be written to
        :rtype:           str | bool | list | dict
        """
        if bool_values is None:
            bool_values = self.bool_values
        if isinstance(raw_data, bytes):
            str_data = raw_data.decode('utf-8')
        else:
            self.logger.info('cast_from_mqtt: type(raw_data)={}'.format(type(raw_data)))
            str_data = str(raw_data)
        if datatype == 'bytes':
            data = raw_data
        if datatype == 'str':
            data = str(str_data)
        elif datatype == 'num':
            data = str_data
        elif datatype == 'bool':
            self.logger.debug(
                "cast_from_mqtt: datatype 'bool', str_data = '{}', bool_values = ‘{}‘".format(str_data, bool_values)
            )
            if bool_values:
                try:
                    data = bool(bool_values.index(str_data.strip()))
                except ValueError:
                    data = Utils.to_bool(str_data, default=False)
            else:
                data = Utils.to_bool(str_data, default=False)
        elif datatype == 'list':
            if not ((len(str_data) > 0) and (str_data[0] == '[')):
                str_data = '[' + str_data + ']'
            try:
                data = json.loads(str_data)
            except Exception as e:
                self.logger.error("cast_from_mqtt: datatype 'list', error '{}', data = ‘{}‘".format(e, str_data))
                data = str_data
        elif datatype == 'dict':
            try:
                if str_data == '':
                    data = {}
                else:
                    data = json.loads(str_data)
            except Exception as e:
                self.logger.error("cast_from_mqtt: datatype 'dict', error '{}', data = ‘{}‘".format(e, str_data))
                data = {}
        elif datatype == 'scene':
            data = '0'
            if Utils.is_int(str_data):
                if (int(str_data) >= 0) and (int(str_data) < 0):
                    data = str_data
        elif datatype == 'foo':
            data = raw_data
        elif datatype == 'dict/str':
            try:
                if str_data == '':
                    data = {}
                else:
                    data = json.loads(str_data)
            except Exception:
                data = str_data
        else:
            self.logger.warning("cast_from_mqtt: Casting '{}' to '{}' is not implemented".format(raw_data, datatype))
            data = raw_data
        return data

    def cast_to_mqtt(self, data, bool_values=None):
        """
        Cast SmartHomeNG datatypes to payload data

        :param data:  data which should be casted to a payload compatible format
        :type data:   str | bool | int | float | list | dict | bytes

        :return:      data casted from the SmartHomeNG datatype to str to be written to payload
        :rtype:       str
        """
        if bool_values is None:
            bool_values = self.bool_values
        try:
            self.logger.debug(
                "cast_to_mqtt: data = '{}', type(data) = '{}', bool_values ='{}'".format(data, type(data), bool_values)
            )
            if isinstance(data, bytes):
                payload_data = data
            elif isinstance(data, str):
                payload_data = data
            elif isinstance(data, bool):
                self.logger.info(
                    "            : data = '{}', type(data) = '{}', bool_values ='{}'".format(
                        data, type(data), bool_values
                    )
                )
                if bool_values:
                    payload_data = str(bool_values[data])
                else:
                    payload_data = 'true' if data else 'false'
                self.logger.info(
                    "            : payload_data = '{}', type(payload_data) = '{}', bool_values ='{}'".format(
                        payload_data, type(payload_data), bool_values
                    )
                )
            elif isinstance(data, int):
                payload_data = str(data)
            elif isinstance(data, float):
                payload_data = str(data)
            elif isinstance(data, list):
                payload_data = json.dumps(data)
            elif isinstance(data, dict):
                payload_data = json.dumps(data)
            else:
                self.logger.warning(
                    "cast_to_mqtt: Casting '{}' type = '{}' to payload fat is not implemented".format(data, type(data))
                )
                payload_data = str(data)
        except Exception as e:
            self.logger.error("cast_to_mqtt: Cast exception'{}'".format(e))
        return payload_data
