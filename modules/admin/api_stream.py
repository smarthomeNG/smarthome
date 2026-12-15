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

import json
import logging
import queue
import secrets
import threading
import time
import uuid
from datetime import timedelta

import cherrypy

from lib.item import Items
from .rest import ApiDoc, ApiParam, RESTResource

STREAM_TOKEN_TTL = 30  # seconds a minted stream token stays valid/unused
SERIES_POLL_INTERVAL = 1.0  # generator wakeup cadence for checking due series polls
STREAM_KEEPALIVE_INTERVAL = 15.0  # seconds of silence after which a stream writes an SSE comment
MAX_CLIENT_ID_LENGTH = 64


class StreamController(RESTResource):
    """
    Server-Sent-Events push for the admin UI: live item value changes
    and live series (history) polling, addressed to a REST client.

    ``GET /api/stream/token`` mints a short-lived, single-use token (JWT
    auth via the normal Authorization header). ``GET /api/stream?token=..``
    opens the actual SSE connection - browsers' native EventSource API
    cannot set custom headers, so the long-lived session JWT never reaches
    this request; the single-use token is the credential instead. The
    connection has no subscriptions until the client PATCHes them in via
    ``PATCH /api/stream/{connectionId}``.

    A stream only notices that its client is gone when a write fails, so idle
    streams write a keepalive comment every ``STREAM_KEEPALIVE_INTERVAL``
    seconds. A client may pass a ``client`` id when minting the token; opening
    a stream ends every older stream of the same client id.
    """

    REST_map = {'PATCH': 'edit'}

    def __init__(self, module):
        self._sh = module._sh
        self.module = module
        self.logger = logging.getLogger(
            __name__.split('.')[0] + '.' + __name__.split('.')[1] + '.' + __name__.split('.')[2][4:]
        )
        self.items = None

        self._lock = threading.Lock()
        self._streams = {}
        self._stream_tokens = {}

    def _ensure_items(self):
        """Bind ``self.items`` to the Items instance, which doesn't exist yet when the admin module is constructed."""
        if self.items is None:
            self.items = Items.get_instance()

    # GET /api/stream/token, GET /api/stream?token=<t>
    def read(self, id=None, **params):
        self._ensure_items()
        self.set_response_headers()

        if id == 'token':
            token_valid, error_text = self.REST_test_jwt_token()
            if not token_valid:
                raise cherrypy.HTTPError(401, error_text)
            client_id = str(params.get('client') or '')[:MAX_CLIENT_ID_LENGTH] or None
            return json.dumps({'token': self._mint_stream_token(client_id)})

        token_valid, client_id = self._consume_stream_token(params.get('token', ''))
        if not token_valid:
            raise cherrypy.HTTPError(401, 'Invalid or expired stream token')

        return self._stream_generator(client_id)

    read.expose_resource = True
    read.authentication_needed = False
    read.api_doc = [
        ApiDoc(
            summary='Mint a short-lived, single-use token for opening an SSE stream',
            method='get',
            path='/stream/token',
            tags=['stream'],
            params=[
                ApiParam(
                    name='client',
                    location='query',
                    required=False,
                    description='Client id; opening a stream ends all older streams of the same id',
                )
            ],
            response_example='{"token": "<stream token>"}',
        ),
        ApiDoc(
            summary='Open a live SSE stream (item value / series push)',
            method='get',
            path='/stream',
            auth=False,
            tags=['stream'],
            params=[
                ApiParam(name='token', location='query', required=True, description='Stream token from /stream/token')
            ],
            description='Not JWT-authenticated (EventSource cannot set headers) - '
            'authenticated instead by the single-use token minted via /stream/token.',
        ),
    ]

    # PATCH /api/stream/{connectionId}
    def edit(self, resource, **params):
        """
        Apply a subscription patch to the stream connection *resource*.

        Removals run before additions. ``addItems`` paths that resolve to no
        item are not subscribed and come back in ``unknownItems``, so the client
        can drop them. While ``sh.item_load_complete`` is False, ``addItems``
        paths are kept as pending instead and ``unknownItems`` stays empty; the
        stream subscribes them once loading is done (see
        :meth:`_resolve_pending_items`).

        :return: JSON ``{"result": "ok", "unknownItems": [<path>, ...]}``
        :raises cherrypy.HTTPError: 404 for an unknown connection id, 400 for an invalid JSON body
        """
        self._ensure_items()
        connection_id = resource
        with self._lock:
            entry = self._streams.get(connection_id)
        if entry is None:
            raise cherrypy.HTTPError(404, f"Stream connection '{connection_id}' not found")

        body = cherrypy.request.body.read()
        try:
            data = json.loads(body) if body else {}
        except json.JSONDecodeError as e:
            raise cherrypy.HTTPError(400, f'Invalid JSON body: {e}')

        items_loaded = self._sh.item_load_complete
        unknown_items = []
        with self._lock:
            for path in data.get('removeItems', []) or []:
                self._remove_item_subscription(entry, path)
            for path in data.get('addItems', []) or []:
                if not items_loaded:
                    entry['pending_items'].add(path)
                elif not self._add_item_subscription(entry, path):
                    unknown_items.append(path)
            for sid in data.get('removeSeries', []) or []:
                self._remove_series_subscription(entry, sid)
            for spec in data.get('addSeries', []) or []:
                self._add_series_subscription(entry, spec)

        return json.dumps({'result': 'ok', 'unknownItems': unknown_items})

    edit.expose_resource = True
    edit.authentication_needed = True
    edit.api_doc = [
        ApiDoc(
            summary='Add/remove item and series subscriptions on a live stream',
            method='patch',
            path='/stream/{connectionId}',
            tags=['stream'],
            params=[ApiParam(name='connectionId', location='path', required=True)],
            description='addItems paths that name no item are skipped and returned in unknownItems. '
            'While item definitions are still loading, addItems are kept pending (unknownItems stays empty) '
            'and subscribed once loading is done; still-unknown paths are then pushed as an SSE '
            '\'unknownItems\' event ({"type": "unknownItems", "paths": [...]}).',
            request_body='SubscriptionPatch',
            request_example=(
                '{"addItems": ["item.path"], "removeItems": [], '
                '"addSeries": [{"sid": "s1", "item": "item.path", "series": "avg", '
                '"start": "48h", "end": "now", "count": 10}], "removeSeries": []}'
            ),
            response_example='{"result": "ok", "unknownItems": ["no.such.item"]}',
        )
    ]

    # Stream tokens
    def _mint_stream_token(self, client_id=None):
        """Return a single-use token that opens a stream for *client_id* (``None``: anonymous)."""
        token = secrets.token_urlsafe(32)
        with self._lock:
            self._stream_tokens[token] = (time.time() + STREAM_TOKEN_TTL, client_id)
        return token

    def _consume_stream_token(self, token):
        """Invalidate *token*; return ``(valid, client_id)``."""
        with self._lock:
            expiry, client_id = self._stream_tokens.pop(token, (None, None))
        return (expiry is not None and expiry >= time.time()), client_id

    # Subscriptions
    def _make_item_trigger(self, q):
        def _trigger(item, caller=None, source=None, dest=None):
            prop = item.property
            q.put(
                {
                    'type': 'item',
                    'path': prop.path,
                    'value': item(),
                    'last_change': prop.last_change,
                    'last_change_by': prop.last_change_by,
                    'last_update': prop.last_update,
                    'last_update_by': prop.last_update_by,
                    'last_value': prop.last_value,
                }
            )

        return _trigger

    def _add_item_subscription(self, entry, path):
        if path in entry['triggers']:
            return True
        item = self.items.return_item(path)
        if item is None:
            self.logger.warning(f"Stream: cannot subscribe to unknown item '{path}'")
            return False
        cb = self._make_item_trigger(entry['queue'])
        item.add_method_trigger(cb)
        entry['triggers'][path] = (item, cb)
        return True

    def _remove_item_subscription(self, entry, path):
        entry['pending_items'].discard(path)
        info = entry['triggers'].pop(path, None)
        if info is None:
            return
        item, cb = info
        try:
            item.remove_method_trigger(cb)
        except ValueError:
            pass

    def _resolve_pending_items(self, connection_id):
        """
        Subscribe the paths *connection_id* requested before item definitions were loaded.

        No-op until ``sh.item_load_complete`` is True. Paths that still name no
        item are sent to the client as one ``unknownItems`` event
        (``{"type": "unknownItems", "paths": [...]}``).
        """
        if not self._sh.item_load_complete:
            return
        with self._lock:
            entry = self._streams.get(connection_id)
            if entry is None or not entry['pending_items']:
                return
            self._ensure_items()
            pending = sorted(entry['pending_items'])
            entry['pending_items'].clear()
            unknown = [path for path in pending if not self._add_item_subscription(entry, path)]
            if unknown:
                entry['queue'].put({'type': 'unknownItems', 'paths': unknown})

    def _add_series_subscription(self, entry, spec):
        sid = spec.get('sid')
        item_path = spec.get('item')
        if not sid or not item_path:
            self.logger.warning(f"Stream: ignoring series subscription without 'sid'/'item': {spec}")
            return False
        entry['series'][sid] = {
            'item': item_path,
            'series': spec.get('series'),
            'start': spec.get('start'),
            'end': spec.get('end'),
            'count': spec.get('count'),
            'next_poll': None,
        }
        return True

    def _remove_series_subscription(self, entry, sid):
        entry['series'].pop(sid, None)

    def _poll_due_series(self, connection_id, q):
        with self._lock:
            entry = self._streams.get(connection_id)
            series_items = list(entry['series'].items()) if entry else []

        now = self.module.shtime.now()
        for sid, series_params in series_items:
            if series_params['next_poll'] is not None and series_params['next_poll'] > now:
                continue
            item = self.items.return_item(series_params['item'])
            if item is None or not hasattr(item, 'series'):
                continue
            try:
                reply = item.series(
                    series_params['series'], series_params['start'], series_params['end'], series_params['count']
                )
            except Exception as e:
                self.logger.warning(f"Stream {connection_id}: series poll failed for sid='{sid}': {e}")
                continue
            if not reply:
                continue

            with self._lock:
                if sid in entry['series']:
                    entry['series'][sid]['next_poll'] = reply.get('update', now + timedelta(seconds=5))
            # only the datapoint array crosses the wire - reply's other keys are internal cadence bookkeeping
            q.put({'type': 'series', 'sid': sid, 'series': reply.get('series')})

    # The SSE connection itself
    @staticmethod
    def _new_entry(client_id=None):
        """
        Return the bookkeeping for one SSE connection.

        ``queue`` holds events for the client, ``triggers`` maps item path to
        ``(item, callback)``, ``series`` maps sid to its poll parameters,
        ``pending_items`` holds paths requested before item definitions were loaded,
        ``client_id`` groups the streams of one client and ``stop`` ends the
        stream's generator.
        """
        return {
            'queue': queue.Queue(),
            'triggers': {},
            'series': {},
            'pending_items': set(),
            'client_id': client_id,
            'stop': threading.Event(),
        }

    def _format_event(self, event_type, data):
        return f'event: {event_type}\ndata: {json.dumps(data, default=str)}\n\n'

    def _cleanup_stream(self, connection_id):
        with self._lock:
            entry = self._streams.pop(connection_id, None)
        if entry is None:
            return
        for path, (item, cb) in entry['triggers'].items():
            try:
                item.remove_method_trigger(cb)
            except ValueError:
                pass
        self.logger.info(
            f'Stream {connection_id}: closed, released {len(entry["triggers"])} item trigger(s), '
            f'{len(entry["series"])} series subscription(s)'
        )

    def _stream_generator(self, client_id=None):
        """
        Register a stream for *client_id* and return its SSE body generator.

        Older streams of the same non-``None`` *client_id* are told to stop.
        """
        cherrypy.response.headers['Content-Type'] = 'text/event-stream'
        cherrypy.response.headers['Cache-Control'] = 'no-cache'
        cherrypy.response.headers['X-Accel-Buffering'] = 'no'
        cherrypy.response.stream = True

        connection_id = str(uuid.uuid4())
        entry = self._new_entry(client_id)
        q = entry['queue']
        with self._lock:
            if client_id is not None:
                for old in self._streams.values():
                    if old['client_id'] == client_id:
                        old['stop'].set()
                        old['queue'].put(None)
            self._streams[connection_id] = entry
        self.logger.info(f'Stream {connection_id}: opened')

        def _generate():
            try:
                yield self._format_event('connection', {'connectionId': connection_id})
                last_write = time.monotonic()
                # without the alive check, only client disconnect ends the loop - cheroot's shutdown join() has no timeout.
                while self._sh.alive and not entry['stop'].is_set():
                    try:
                        event = q.get(timeout=SERIES_POLL_INTERVAL)
                    except queue.Empty:
                        event = None
                    if event is not None:
                        yield self._format_event(event['type'], event)
                        last_write = time.monotonic()
                    self._resolve_pending_items(connection_id)
                    self._poll_due_series(connection_id, q)
                    if time.monotonic() - last_write >= STREAM_KEEPALIVE_INTERVAL:
                        yield ': keepalive\n\n'
                        last_write = time.monotonic()
            finally:
                self._cleanup_stream(connection_id)

        return _generate()
