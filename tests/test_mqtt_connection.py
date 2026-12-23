#!/usr/bin/env python3
"""
Connection handling of the mqtt module (modules/mqtt), with its real paho client against a broker on localhost.
"""

import os
import socket
import sys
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
        steps = self.broker.reset_next_connection()
        module = make_module(broker_host='localhost', broker_port=self.broker.port)
        module._subscribed_topics[self.TOPIC] = {}  # subscribed by the connect handling only
        module.start()
        self.addCleanup(module.stop)
        log = module._client.on_log
        assert log is not None
        errors = []

        def is_reset(client):
            try:
                client.socket().getpeername()
            except OSError:
                return True
            return False

        def reset_on_connack(client, userdata, level, buf):
            if buf.startswith('Received CONNACK') and not steps.reset.is_set():
                steps.reset.set()
                if not wait_for(lambda: is_reset(client)):  # the reset arrives before on_connect runs
                    errors.append('connection has not been reset')
            log(client, userdata, level, buf)

        module._client.on_log = reset_on_connack
        with mock.patch('threading.excepthook', errors.append):
            steps.answer.set()

            def subscribed_on_the_second_connection():
                packets = [(kind, topic) for kind, topic, _ in list(self.broker.packets)]
                connects = [i for i, (kind, _) in enumerate(packets) if kind == CONNECT]
                return len(connects) > 1 and (SUBSCRIBE, self.TOPIC) in packets[connects[1] :]

            self.assertTrue(wait_for(subscribed_on_the_second_connection, timeout=8), errors)

        self.assertEqual(errors, [])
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


class TestRefusedConnection(BrokerTestCase):
    NOT_AUTHORIZED = 5

    def test_refusal_is_logged_once_and_the_module_keeps_trying(self):
        self.broker.connack = self.NOT_AUTHORIZED
        with self.assertLogs('tests.mqtt_broker', level='WARNING') as logs:
            module = self.start_module()
            self.assertTrue(wait_for(lambda: self.connects() >= 2))
            self.broker.connack = 0
            self.assertTrue(wait_for(lambda: module._connected, timeout=10))

        self.assertEqual(['ERROR'], [record.levelname for record in logs.records])
        self.assertIn('not authorised', logs.output[0])

    def connects(self):
        return [kind for kind, _, _ in list(self.broker.packets)].count(CONNECT)


class TestLostConnection(BrokerTestCase):
    def test_loss_and_reconnect_are_logged(self):
        module = self.start_module()
        self.assertTrue(wait_for(lambda: self.broker.topics(SUBSCRIBE)))
        with self.assertLogs('tests.mqtt_broker', level='NOTICE') as logs:
            self.broker.drop_connections()
            self.assertTrue(wait_for(lambda: self.broker.messages().count(('test/will', b'online')) == 2))

        self.assertEqual(['WARNING', 'NOTICE'], [record.levelname for record in logs.records])
        self.assertIn('Disconnected from broker', logs.output[0])
        self.assertIn('Reconnected to broker', logs.output[1])
        self.assertTrue(module._connected)


class TestQos(BrokerTestCase):
    """A topic is subscribed with the highest QoS requested by its subscribers."""

    TOPIC = 'device/state'

    def _subscribed(self, *qos):
        return wait_for(lambda: self.broker.subscribed_qos(self.TOPIC) == list(qos))

    def _start(self):
        module = self.start_module()
        self.assertTrue(wait_for(lambda: self.broker.topics(SUBSCRIBE)))
        return module

    def test_requested_qos_is_used_again_after_a_reconnect(self):
        module = self._start()
        module.subscribe_topic('logic1', self.TOPIC, callback='logic1', qos=2)
        module.subscribe_topic('logic2', self.TOPIC, callback='logic2')
        self.assertTrue(self._subscribed(2))

        self.broker.drop_connections()

        self.assertTrue(self._subscribed(2, 2), self.broker.subscribed_qos(self.TOPIC))

    def test_later_subscriber_raises_the_qos(self):
        module = self._start()
        module.subscribe_topic('logic1', self.TOPIC, callback='logic1')
        module.subscribe_topic('logic2', self.TOPIC, callback='logic2', qos=1)

        self.assertTrue(self._subscribed(0, 1), self.broker.subscribed_qos(self.TOPIC))

    def test_invalid_qos_falls_back_to_the_default(self):
        module = self._start()
        module.subscribe_topic('logic1', self.TOPIC, callback='logic1', qos='high')

        self.assertTrue(self._subscribed(0), self.broker.subscribed_qos(self.TOPIC))


if __name__ == '__main__':
    unittest.main(verbosity=2)
