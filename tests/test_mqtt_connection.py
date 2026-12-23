#!/usr/bin/env python3
"""
Connection handling of the mqtt module (modules/mqtt), with its real paho client against a broker on localhost.
"""

import os
import socket
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import tests.common as common

common.register_shng_log_levels()

from tests.mqtt_broker import CONNECT, DISCONNECT, SUBSCRIBE, Broker, make_module, wait_for


def network_thread_alive(module):
    thread = module._client._thread
    return thread is not None and thread.is_alive()


class BrokerTestCase(unittest.TestCase):
    def setUp(self):
        self.broker = Broker()
        self.addCleanup(self.broker.close)

    def start_module(self, **parameters):
        module = make_module(broker_port=self.broker.port, **parameters)
        module.start()
        self.addCleanup(module.stop)
        return module


class TestStop(BrokerTestCase):
    TOPIC = 'device/state'

    def test_stop_with_a_subscription_disconnects_cleanly(self):
        module = self.start_module()
        self.assertTrue(wait_for(lambda: module._connected))
        module.subscribe_topic('logic1', self.TOPIC, callback='logic1')
        self.assertTrue(wait_for(lambda: self.TOPIC in self.broker.topics(SUBSCRIBE)))

        module.stop()

        self.assertTrue(wait_for(lambda: self.broker.received(DISCONNECT)))
        self.assertIn(('test/will', b'offline (shutdown)'), self.broker.messages())


class TestBrokerName(BrokerTestCase):
    """The broker name is resolved on every connection attempt."""

    NAME = 'broker.test'

    def setUp(self):
        super().setUp()
        self.resolvable = False
        resolve = socket.getaddrinfo

        def getaddrinfo(host, *args, **kwargs):
            if host != self.NAME:
                return resolve(host, *args, **kwargs)
            if not self.resolvable:
                raise socket.gaierror(socket.EAI_NONAME, 'name not known')
            return resolve('127.0.0.1', *args, **kwargs)

        patcher = mock.patch('socket.getaddrinfo', getaddrinfo)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_module_connects_once_the_name_resolves(self):
        module = self.start_module(broker_host=self.NAME)
        module.subscribe_topic('logic1', 'device/state', callback='logic1')
        self.assertFalse(wait_for(lambda: module._connected, timeout=0.2))

        self.resolvable = True

        self.assertTrue(wait_for(lambda: 'device/state' in self.broker.topics(SUBSCRIBE)))
        self.assertIn(('test/will', b'online'), self.broker.messages())
        self.assertEqual(module.get_broker_config()['host'], self.NAME)
        self.assertEqual(module.broker_ip, '127.0.0.1')

    def test_stop_while_the_name_does_not_resolve(self):
        module = self.start_module(broker_host=self.NAME)

        module.stop()

        self.assertIsNone(module._client._thread)
        self.assertFalse(self.broker.received(CONNECT))


class TestBirthMessage(BrokerTestCase):
    def test_birth_message_is_sent_again_after_a_reconnect(self):
        self.start_module()
        self.assertTrue(wait_for(lambda: ('test/will', b'online') in self.broker.messages()))

        self.broker.drop_connections()

        self.assertTrue(wait_for(lambda: self.broker.messages().count(('test/will', b'online')) == 2))


class TestConnectHandling(BrokerTestCase):
    """A failing step of the connect handling neither ends the network thread nor skips the other steps."""

    TOPIC = 'device/state'

    def test_connection_reset_right_after_connack(self):
        ready = self.broker.reset_next_connection()
        module = make_module(broker_host='localhost', broker_port=self.broker.port)
        module._subscribed_topics[self.TOPIC] = {}  # subscribed by the connect handling only
        module.start()
        self.addCleanup(module.stop)
        log = module._client.on_log
        assert log is not None
        errors = []

        def delay_on_connack(client, userdata, level, buf):
            if buf.startswith('Received CONNACK'):
                time.sleep(0.3)  # the reset arrives before on_connect runs
            log(client, userdata, level, buf)

        module._client.on_log = delay_on_connack
        with mock.patch('threading.excepthook', errors.append):
            ready.set()

            def subscribed_on_the_second_connection():
                packets = [(kind, topic) for kind, topic, _ in list(self.broker.packets)]
                connects = [i for i, (kind, _) in enumerate(packets) if kind == CONNECT]
                return len(connects) > 1 and (SUBSCRIBE, self.TOPIC) in packets[connects[1] :]

            self.assertTrue(wait_for(subscribed_on_the_second_connection, timeout=8), errors)

        self.assertEqual(module.broker_ip, '127.0.0.1')

    def test_birth_topic_the_client_rejects(self):
        module = self.start_module(birth_topic='test/#')
        module.subscribe_topic('logic1', self.TOPIC, callback='logic1')

        self.assertTrue(wait_for(lambda: self.TOPIC in self.broker.topics(SUBSCRIBE)))
        self.assertTrue(wait_for(lambda: module._connected))
        self.assertTrue(network_thread_alive(module))

    def test_subscription_the_client_rejects(self):
        module = make_module(broker_port=self.broker.port)
        module._subscribed_topics[''] = {}
        module._subscribed_topics[self.TOPIC] = {}
        module.start()
        self.addCleanup(module.stop)

        self.assertTrue(wait_for(lambda: self.TOPIC in self.broker.topics(SUBSCRIBE)))
        self.assertTrue(network_thread_alive(module))


if __name__ == '__main__':
    unittest.main(verbosity=2)
