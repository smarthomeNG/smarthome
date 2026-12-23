"""
Minimal MQTT 3.1.1 broker on localhost, to run the mqtt module with its real paho client.

It accepts every connection and records the packets it receives; it does not route messages.
"""

import logging
import socket
import struct
import threading
import time

CONNECT, PUBLISH, SUBSCRIBE, UNSUBSCRIBE, PINGREQ, DISCONNECT = 1, 3, 8, 10, 12, 14

PARAMETERS = {
    'broker_host': '127.0.0.1',
    'broker_port': 1883,
    'broker_client': 'shng-test',
    'broker_monitoring': False,
    'qos': 0,
    'last_will_topic': 'test/will',
    'last_will_payload': 'offline',
    'birth_topic': '',
    'birth_payload': 'online',
    'bool_values': None,
    'user': '',
    'password': '',
}


def make_module(**parameters):
    """Return an mqtt module initialized with the default parameters, updated by `parameters`."""
    from modules.mqtt import Mqtt

    module = Mqtt.__new__(Mqtt)
    module._parameters = {**PARAMETERS, **parameters}
    module.__init__(None)
    module.logger = logging.getLogger('tests.mqtt_broker')
    return module


def wait_for(condition, timeout=5.0):
    """Return True as soon as `condition()` is true, False after `timeout` seconds."""
    end = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > end:
            return False
        time.sleep(0.01)
    return True


class Broker:
    def __init__(self):
        self.packets = []  # (packet type, topic or None, payload)
        self._server = socket.create_server(('127.0.0.1', 0))
        self.port = self._server.getsockname()[1]
        self._connections = []
        self._reset = None
        threading.Thread(target=self._accept, daemon=True).start()

    def close(self):
        self._server.close()
        self.drop_connections()

    def drop_connections(self):
        for connection in self._connections:
            try:
                connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass  # the client closed it
            connection.close()

    def reset_next_connection(self):
        """
        Reset the next connection shortly after its CONNACK

        :return: event to set when the client is ready to be answered
        """
        self._reset = threading.Event()
        return self._reset

    def topics(self, packet_type):
        return [topic for kind, topic, _ in list(self.packets) if kind == packet_type]

    def messages(self):
        return [(topic, payload) for kind, topic, payload in list(self.packets) if kind == PUBLISH]

    def received(self, packet_type):
        return any(kind == packet_type for kind, _, _ in list(self.packets))

    def _accept(self):
        while True:
            try:
                connection, _ = self._server.accept()
            except OSError:
                return
            self._connections.append(connection)
            threading.Thread(target=self._serve, args=(connection,), daemon=True).start()

    def _serve(self, connection):
        try:
            stream = connection.makefile('rb')
            while header := stream.read(1):
                length, shift = 0, 0
                while True:
                    byte = stream.read(1)[0]
                    length += (byte & 0x7F) << shift
                    shift += 7
                    if not byte & 0x80:
                        break
                if not self._handle(connection, header[0], stream.read(length)):
                    stream.close()  # the socket closes only with its last reference
                    connection.close()
                    return
        except (OSError, IndexError):
            return

    def _handle(self, connection, header, body):
        kind, topic, payload = header >> 4, None, b''
        if kind in (PUBLISH, SUBSCRIBE, UNSUBSCRIBE):
            start = 0 if kind == PUBLISH else 2
            end = start + 2 + int.from_bytes(body[start : start + 2], 'big')
            topic, payload = body[start + 2 : end].decode(), body[end:]
        self.packets.append((kind, topic, payload))
        if kind == CONNECT:
            reset, self._reset = self._reset, None
            if reset:
                reset.wait(5)
            connection.sendall(b'\x20\x02\x00\x00')
            if reset:
                time.sleep(0.1)  # the client reads the CONNACK before the reset discards it
                connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('ii', 1, 0))
                return False
        elif kind == SUBSCRIBE:
            connection.sendall(b'\x90\x03' + body[:2] + b'\x00')
        elif kind == UNSUBSCRIBE:
            connection.sendall(b'\xb0\x02' + body[:2])
        elif kind == PINGREQ:
            connection.sendall(b'\xd0\x00')
        return True
