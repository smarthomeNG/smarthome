#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""
Tests for modules/admin/api_stream.py's StreamController behind a real
CherryPy application on a real cheroot server (local port, small worker
pool), driven by real HTTP requests and JWTs.

Coverage
--------
Workers: idle streams of closed clients release their worker.
DELETE: ends a stream at once, is harmless for unknown ids, needs a JWT.
Stream cap: half the pool of the server a request came in on; token request
    and stream opening answer 503 over the cap; replaced and stopped streams
    do not count.
PATCH: a stream that ends while the request is in flight answers 404 and
    keeps no item trigger.
Lease: a stream requested with a lease ends unless PATCHes renew it, a stream
    without one stays; a write blocked by a client that stopped reading ends
    with the server's socket timeout.
Item subscriptions: the current value is sent on subscribing.
Password change: a replaced JWT secret ends open streams and voids unused tokens.
"""

import http.client
import json
import os
import sys
import threading
import time
import unittest
import urllib.parse
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import tests.common as common

common.register_shng_log_levels()

import cherrypy
import jwt
from cheroot.wsgi import Server

import lib.item.item
import modules.admin.api_stream as api_stream
from lib.item.items import Items
from modules.admin.api_stream import StreamController
from tests.mock.core import MockSmartHome
from tests.test_admin_api_stream import _item, _reset

JWT_SECRET = 'stream-test-secret-stream-test-secret'
TIMEOUT = 5


class _Ping:
    """A plain request competing with the streams for a worker."""

    @cherrypy.expose
    def index(self):
        return 'pong'


class _Root:
    def __init__(self, stream):
        self.stream = stream
        self.ping = _Ping()


class _Stream:
    """An open SSE connection as a client sees it."""

    def __init__(self, port, token):
        self.connection = http.client.HTTPConnection('127.0.0.1', port, timeout=TIMEOUT)
        self.connection.request('GET', f'/stream/?token={token}')
        self.response = self.connection.getresponse()
        self.status = self.response.status
        self.connection_id = None
        if self.status == 200:
            self.connection_id = self.read_event()[1]['connectionId']

    def read_event(self):
        """Read the next event; return ``(type, decoded data)``."""
        event_type = self.response.readline().removeprefix(b'event: ').strip().decode()
        data = json.loads(self.response.readline().removeprefix(b'data: '))
        self.response.readline()
        return event_type, data

    def read_until_end(self):
        """Read the remaining body; raises ``TimeoutError`` if the server keeps the stream open and silent."""
        return self.response.read()

    def close(self):
        self.response.close()
        self.connection.close()


class _ServerBase(unittest.TestCase):
    """A StreamController mounted at /stream on a cheroot server with POOL workers."""

    POOL = 4
    KEEPALIVE = 60.0

    def setUp(self):
        _reset()
        lib.item.item._items_instance = None
        self.sh = MockSmartHome()
        self.sh.item_load_complete = True
        module = MagicMock()
        module._sh = self.sh
        module.shtime = self.sh.shtime
        self.controller = StreamController(module)
        self.controller.items = Items.get_instance()
        self.auth = {'Authorization': 'Bearer ' + jwt.encode({'exp': time.time() + 600}, JWT_SECRET, 'HS256')}

        for patcher in (
            patch.object(api_stream, 'SERIES_POLL_INTERVAL', 0.05),
            patch.object(api_stream, 'STREAM_KEEPALIVE_INTERVAL', self.KEEPALIVE),
            patch.object(self.controller, 'jwt_secret', JWT_SECRET),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

        self.app = cherrypy.Application(_Root(self.controller), '', {'global': {'log.screen': False}})
        self.server, self.port = self.start_server(self.POOL)
        self.addCleanup(_reset)

    def start_server(self, pool):
        """Serve the application on a free local port with *pool* workers; return ``(server, port)``."""
        server = Server(('127.0.0.1', 0), self.app, numthreads=pool)
        server.prepare()
        threading.Thread(target=server.serve, daemon=True).start()
        self.addCleanup(self._stop_server, server)
        return server, server.bind_addr[1]

    def _stop_server(self, server):
        for entry in list(self.controller._streams.values()):
            entry['stop'].set()
            entry['queue'].put(None)
        server.stop()

    def request(self, method, path, port=None, headers=None, body=None):
        """Send one request; return ``(status, body)``."""
        connection = http.client.HTTPConnection('127.0.0.1', port or self.port, timeout=TIMEOUT)
        try:
            connection.request(method, path, body=body, headers=self.auth if headers is None else headers)
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    def token(self, client=None, port=None):
        """Request a stream token; return ``(status, token or None)``."""
        status, reply = self.token_reply(port=port, **({'client': client} if client else {}))
        return status, reply.get('token')

    def token_reply(self, port=None, **params):
        """Request a stream token with the query *params*; return ``(status, decoded reply)``, the reply is empty on an error."""
        status, body = self.request('GET', f'/stream/token?{urllib.parse.urlencode(params)}', port=port)
        return status, json.loads(body) if status == 200 else {}

    def open_stream(self, client=None, port=None):
        status, token = self.token(client, port)
        self.assertEqual(status, 200)
        stream = _Stream(port or self.port, token)
        self.addCleanup(stream.close)
        self.assertEqual(stream.status, 200)
        return stream

    def wait_for(self, condition, message):
        deadline = time.monotonic() + TIMEOUT
        while not condition():
            if time.monotonic() > deadline:
                self.fail(message)
            time.sleep(0.02)

    def wait_for_idle_workers(self, count):
        self.wait_for(lambda: self.server.requests.idle >= count, f'fewer than {count} idle workers')


class TestEditOfAnEndedStream(_ServerBase):
    def test_stream_ending_while_the_patch_is_in_flight_answers_404(self):
        item = _item(self.sh, 'a')
        stream = self.open_stream()
        body = json.dumps({'addItems': ['a']}).encode()
        patching = http.client.HTTPConnection('127.0.0.1', self.port, timeout=TIMEOUT)
        self.addCleanup(patching.close)
        patching.putrequest('PATCH', f'/stream/{stream.connection_id}')
        patching.putheader('Authorization', self.auth['Authorization'])
        patching.putheader('Content-Type', 'application/json')
        patching.putheader('Content-Length', str(len(body)))
        patching.endheaders()
        # the handler has looked the stream up once it blocks a second worker on the body
        self.wait_for(lambda: self.server.requests.idle == self.POOL - 2, 'PATCH not being handled')
        time.sleep(0.2)

        self.request('DELETE', f'/stream/{stream.connection_id}')
        self.wait_for(lambda: not self.controller._streams, 'stream not released')
        patching.send(body)

        self.assertEqual(patching.getresponse().status, 404)
        self.assertEqual(item.get_method_triggers(), [])


class TestStreamCap(_ServerBase):
    """POOL is 4, so two live streams per server are allowed."""

    def open_when_allowed(self, client):
        """Open a stream, retrying the token request while the server answers 503."""
        result = []
        self.wait_for(lambda: result.append(self.token(client)) or result[-1][0] == 200, 'cap never freed up')
        stream = _Stream(self.port, result[-1][1])
        self.addCleanup(stream.close)
        return stream

    def test_token_request_over_the_cap_is_rejected_and_rest_is_still_served(self):
        self.open_stream('tab-1')
        self.open_stream('tab-2')

        self.assertEqual(self.token('tab-3')[0], 503)
        self.assertEqual(self.request('GET', '/ping/'), (200, b'pong'))

    def test_opening_over_the_cap_is_rejected_for_outstanding_tokens(self):
        tokens = [self.token(f'tab-{i}')[1] for i in range(3)]

        streams = [_Stream(self.port, token) for token in tokens]
        for stream in streams:
            self.addCleanup(stream.close)

        self.assertEqual([stream.status for stream in streams], [200, 200, 503])

    def test_rejection_leaves_the_streams_of_other_clients_open(self):
        streams = [self.open_stream('tab-1'), self.open_stream('tab-2')]

        self.token('tab-3')

        self.assertEqual(len([e for e in self.controller._streams.values() if not e['stop'].is_set()]), len(streams))

    def test_a_stream_about_to_be_replaced_does_not_count(self):
        old = self.open_stream('tab-1')
        self.open_stream('tab-2')

        self.open_stream('tab-1')

        old.read_until_end()

    def test_a_stream_told_to_stop_does_not_count(self):
        first = self.open_stream('tab-1')
        self.open_stream('tab-2')
        self.request('DELETE', f'/stream/{first.connection_id}')

        self.open_stream('tab-3')

    def test_each_server_has_its_own_cap(self):
        other, other_port = self.start_server(2)
        self.open_stream('tab-1')
        self.open_stream('tab-2')

        self.open_stream('tab-3', port=other_port)

        self.assertEqual(self.token('tab-4', port=other_port)[0], 503)

    def test_a_single_worker_pool_still_allows_one_stream(self):
        _, port = self.start_server(1)

        self.open_stream('tab-1', port=port)


class TestIdleClients(_ServerBase):
    """Closed clients are only noticed when a write to them fails."""

    KEEPALIVE = 0.2
    open_when_allowed = TestStreamCap.open_when_allowed

    def test_closed_clients_release_their_workers(self):
        for visit in range(self.POOL):
            self.open_when_allowed(f'visit-{visit}').close()

        self.assertEqual(self.request('GET', '/ping/'), (200, b'pong'))
        self.wait_for_idle_workers(self.POOL)


class TestLease(_ServerBase):
    LEASE = 0.5

    def setUp(self):
        super().setUp()
        patcher = patch.object(api_stream, 'STREAM_LEASE', self.LEASE, create=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def open_leased_stream(self):
        _, reply = self.token_reply(client='tab-1', lease='1')
        stream = _Stream(self.port, reply['token'])
        self.addCleanup(stream.close)
        return stream

    def test_unrenewed_stream_ends_and_frees_its_worker_while_the_client_is_connected(self):
        stream = self.open_leased_stream()

        self.wait_for_idle_workers(self.POOL)

        self.assertEqual(self.controller._streams, {})
        self.assertIsNotNone(stream.connection.sock)
        stream.read_until_end()

    def test_patches_keep_a_leased_stream_open(self):
        stream = self.open_leased_stream()

        for _ in range(10):
            time.sleep(self.LEASE / 5)
            self.assertEqual(self.request('PATCH', f'/stream/{stream.connection_id}')[0], 200)

    def test_renewing_an_ended_stream_answers_404(self):
        stream = self.open_leased_stream()
        self.wait_for(lambda: not self.controller._streams, 'lease did not run out')

        self.assertEqual(self.request('PATCH', f'/stream/{stream.connection_id}', body='{}')[0], 404)

    def test_stream_without_a_lease_needs_no_renewal(self):
        status, reply = self.token_reply(client='tab-1')
        self.assertEqual((status, list(reply)), (200, ['token']))
        stream = _Stream(self.port, reply['token'])
        self.addCleanup(stream.close)

        time.sleep(2 * self.LEASE)

        self.assertEqual(list(self.controller._streams), [stream.connection_id])


class TestItemValues(_ServerBase):
    def test_subscribing_sends_the_current_value(self):
        item = _item(self.sh, 'a')
        item(42, 'test')
        stream = self.open_stream()

        self.request('PATCH', f'/stream/{stream.connection_id}', body=json.dumps({'addItems': ['a']}))

        event_type, data = stream.read_event()
        self.assertEqual((event_type, data['path'], data['value']), ('item', 'a', 42))
        self.assertEqual(data['last_change_by'], 'test:None')


class TestBlockedWrite(_ServerBase):
    """A client that stopped reading blocks the stream in a write, where nothing but the socket timeout ends it."""

    def test_socket_timeout_frees_the_worker(self):
        item = _item(self.sh, 'a', 'str')
        self.server.timeout = 0.5
        stream = self.open_stream()
        self.request('PATCH', f'/stream/{stream.connection_id}', body=json.dumps({'addItems': ['a']}))

        for i in range(10):
            item(str(i) * 1_000_000, 'test')

        self.wait_for_idle_workers(self.POOL)
        self.assertEqual(item.get_method_triggers(), [])


class TestDelete(_ServerBase):
    def test_delete_ends_the_stream_at_once(self):
        stream = self.open_stream()

        status, _ = self.request('DELETE', f'/stream/{stream.connection_id}')

        self.assertEqual(status, 200)
        stream.read_until_end()
        self.wait_for_idle_workers(self.POOL)

    def test_delete_of_an_unknown_stream_is_harmless(self):
        status, body = self.request('DELETE', '/stream/no-such-connection')

        self.assertEqual((status, json.loads(body)), (200, {'result': 'ok'}))

    def test_delete_without_jwt_is_rejected(self):
        stream = self.open_stream()

        status, _ = self.request('DELETE', f'/stream/{stream.connection_id}', headers={})

        self.assertEqual(status, 401)
        self.assertEqual(len(self.controller._streams), 1)


class TestPasswordChange(_ServerBase):
    """A changed password replaces the JWT signing secret."""

    def _change_password(self):
        self.controller.jwt_secret = 'another-secret-another-secret-another'

    def test_open_stream_ends(self):
        item = _item(self.sh, 'a')
        stream = self.open_stream()
        self.request('PATCH', f'/stream/{stream.connection_id}', body=json.dumps({'addItems': ['a']}))
        stream.read_event()

        self._change_password()

        stream.read_until_end()
        self.wait_for(lambda: not self.controller._streams, 'stream not released')
        self.assertEqual(item.get_method_triggers(), [])

    def test_unused_token_is_refused(self):
        _, token = self.token()

        self._change_password()

        stream = _Stream(self.port, token)
        self.addCleanup(stream.close)
        self.assertEqual(stream.status, 401)


if __name__ == '__main__':
    unittest.main()
