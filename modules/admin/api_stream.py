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
from typing import NamedTuple

import cherrypy

from lib.item import Items
from .rest import ApiDoc, ApiParam, RESTResource

STREAM_TOKEN_TTL = 30  # seconds a minted stream token stays valid/unused
SERIES_POLL_INTERVAL = 1.0  # generator wakeup cadence for checking due series polls
SERIES_DEFAULT_DELAY = timedelta(seconds=5)  # next poll of a series whose reply names none
STREAM_KEEPALIVE_INTERVAL = 5.0  # seconds of silence after which a stream writes an SSE comment
STREAM_LEASE = 90.0  # seconds a leased stream lives after the last PATCH (or its opening)
MAX_CLIENT_ID_LENGTH = 64
MAX_STREAM_POOL_SHARE = 0.5  # part of an HTTP server's workers that live streams may hold


def _serving_server():
    """Return the cheroot server whose worker runs the current thread, ``None`` outside such a worker."""
    return getattr(threading.current_thread(), 'server', None)


class StreamGrant(NamedTuple):
    """
    What a stream token entitles to: a stream for ``client_id`` (``None``: anonymous), with a lease if ``leased``.

    ``secret`` is the JWT signing secret that was valid when the token was requested.
    """

    expiry: float
    client_id: str | None = None
    leased: bool = False
    secret: str | None = None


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
    a stream ends every older stream of the same client id. ``DELETE
    /api/stream/{connectionId}`` ends a stream at once.

    Small writes to a half-open connection succeed until the send buffer is
    full, so a client may ask for a lease (``lease=1``) when minting the token:
    the stream then ends ``STREAM_LEASE`` seconds after the last PATCH. A client
    without further changes renews it with an empty PATCH. A write that blocks
    because the buffer is full ends with the HTTP server's socket timeout.

    Stream tokens and streams are bound to the JWT signing secret: when a changed
    password replaces it, unused tokens are refused and open streams end within
    ``SERIES_POLL_INTERVAL``.

    Every open stream blocks one worker of the HTTP server it came in on, so
    each server only accepts streams up to ``MAX_STREAM_POOL_SHARE`` of its
    worker pool (at least one). Above that, the token request and the opening
    of a stream answer 503.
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
            secret = self.jwt_secret  # read before the check, so a secret replaced meanwhile invalidates the token
            token_valid, error_text = self.REST_test_jwt_token()
            if not token_valid:
                raise cherrypy.HTTPError(401, error_text)
            client_id = str(params.get('client') or '')[:MAX_CLIENT_ID_LENGTH] or None
            leased = params.get('lease') == '1'
            with self._lock:
                self._require_free_slot(_serving_server(), client_id)
            lease = {'lease': STREAM_LEASE} if leased else {}
            return json.dumps({'token': self._mint_stream_token(client_id, leased, secret), **lease})

        grant = self._consume_stream_token(params.get('token', ''))
        if grant is None:
            raise cherrypy.HTTPError(401, 'Invalid or expired stream token')

        return self._stream_generator(grant.client_id, grant.leased, grant.secret)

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
                ),
                ApiParam(
                    name='lease',
                    location='query',
                    required=False,
                    enum=['1'],
                    description='1: the stream ends unless the client renews it, see lease in the response',
                ),
            ],
            description="Answers 503 while live streams hold their share of the HTTP server's worker pool. "
            'With lease=1 the response holds the lease in seconds: the stream ends that long after its last PATCH, '
            'so the client has to send one in time, an empty one if there is nothing to change. '
            'Without lease=1 the response has no lease and the stream needs no renewal.',
            response_example='{"token": "<stream token>", "lease": 90.0}',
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
            'authenticated instead by the single-use token minted via /stream/token. '
            "Answers 503 while live streams hold their share of the HTTP server's worker pool.",
        ),
    ]

    # PATCH /api/stream/{connectionId}
    def edit(self, resource, **params):
        """
        Apply a subscription patch to the stream connection *resource* and renew its lease.

        Removals run before additions. A newly subscribed item sends its current
        value as an ``item`` event at once. ``addItems`` paths that resolve to no
        item are not subscribed and come back in ``unknownItems``, so the client
        can drop them. While ``sh.item_load_complete`` is False, ``addItems``
        paths are kept as pending instead and ``unknownItems`` stays empty; the
        stream subscribes them once loading is done (see
        :meth:`_resolve_pending_items`).

        :return: JSON ``{"result": "ok", "unknownItems": [<path>, ...]}``
        :raises cherrypy.HTTPError: 404 for an unknown or ended connection id, 400 for an invalid JSON body
        """
        self._ensure_items()
        connection_id = resource
        with self._lock:
            self._require_stream(connection_id)

        body = cherrypy.request.body.read()
        try:
            data = json.loads(body) if body else {}
        except json.JSONDecodeError as e:
            raise cherrypy.HTTPError(400, f'Invalid JSON body: {e}')

        items_loaded = self._sh.item_load_complete
        unknown_items = []
        with self._lock:
            entry = self._require_stream(connection_id)  # it may have ended while the body was read
            self._renew_lease(entry)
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
            description='Any PATCH, also an empty one, renews the lease of a stream that has one; 404 means the stream '
            'has ended. A newly subscribed item is sent at once with its current value, then on every update. '
            'A subscribed series is sent at once and then periodically, each time with the data of the whole period. '
            'addItems paths that name no item are skipped and returned in unknownItems. '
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

    # DELETE /api/stream/{connectionId}
    def delete(self, resource, **params):
        """
        End the stream connection *resource*; an unknown id is not an error.

        :return: JSON ``{"result": "ok"}``
        """
        with self._lock:
            entry = self._streams.get(resource)
            if entry is not None:
                self._stop_stream(entry)
        return json.dumps({'result': 'ok'})

    delete.expose_resource = True
    delete.authentication_needed = True
    delete.api_doc = [
        ApiDoc(
            summary='End a live stream',
            method='delete',
            path='/stream/{connectionId}',
            tags=['stream'],
            params=[ApiParam(name='connectionId', location='path', required=True)],
            description='Also answers ok for a stream that has already ended.',
            response_example='{"result": "ok"}',
        )
    ]

    def _require_stream(self, connection_id):
        """
        Return the entry of the registered stream *connection_id*; the caller holds ``self._lock``.

        :raises cherrypy.HTTPError: 404 if there is no such stream
        """
        entry = self._streams.get(connection_id)
        if entry is None:
            raise cherrypy.HTTPError(404, f"Stream connection '{connection_id}' not found")
        return entry

    # Stream tokens
    def _mint_stream_token(self, client_id=None, leased=False, secret=None):
        """
        Return a single-use token that opens a stream for *client_id* (``None``: anonymous), *leased* or not.

        It is valid as long as *secret* is the JWT signing secret.
        """
        token = secrets.token_urlsafe(32)
        now = time.time()
        with self._lock:
            self._stream_tokens = {t: grant for t, grant in self._stream_tokens.items() if grant.expiry >= now}
            self._stream_tokens[token] = StreamGrant(now + STREAM_TOKEN_TTL, client_id, leased, secret)
        return token

    def _consume_stream_token(self, token):
        """Invalidate *token*; return its :class:`StreamGrant`, ``None`` if it is unknown, expired or revoked."""
        with self._lock:
            grant = self._stream_tokens.pop(token, None)
        if grant is None or grant.expiry < time.time() or grant.secret != self.jwt_secret:
            return None
        return grant

    # Leases
    @staticmethod
    def _renew_lease(entry):
        """Let the lease of *entry* start anew; no-op for a stream without one."""
        if entry['lease_end'] is not None:
            entry['lease_end'] = time.monotonic() + STREAM_LEASE

    @staticmethod
    def _lease_expired(entry):
        """Return whether *entry* has a lease that has run out."""
        return entry['lease_end'] is not None and time.monotonic() >= entry['lease_end']

    # Subscriptions
    def _make_item_trigger(self, q):
        """Return a method trigger that puts an ``item`` event with the item's state at the time of the call into *q*."""
        in_order = threading.Lock()  # read and put as one step, else a concurrent call could queue an older state last

        def _trigger(item, caller=None, source=None, dest=None):
            prop = item.property
            with in_order:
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
        """
        Subscribe *entry* to the item *path* and send its current value; no-op if it is subscribed already.

        :return: False if *path* names no item
        """
        if path in entry['triggers']:
            return True
        item = self.items.return_item(path)
        if item is None:
            self.logger.warning(f"Stream: cannot subscribe to unknown item '{path}'")
            return False
        cb = self._make_item_trigger(entry['queue'])
        item.add_method_trigger(cb)
        entry['triggers'][path] = (item, cb)
        cb(item)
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

    def _query_series(self, connection_id, sid, params):
        """
        Return the database reply for the series subscription *params*, ``None`` if there is none.

        A missing item, an item without series support and a failing query have no reply.
        """
        item = self.items.return_item(params['item'])
        if item is None or not hasattr(item, 'series'):
            return None
        try:
            return item.series(params['series'], params['start'], params['end'], params['count'])
        except Exception as e:
            self.logger.warning(f"Stream {connection_id}: series poll failed for sid='{sid}': {e}")
            return None

    def _poll_due_series(self, connection_id, q):
        """
        Query every due series of *connection_id* and put the data of its whole period into *q*.

        Each polled series is due again at the reply's ``update`` time, or after
        ``SERIES_DEFAULT_DELAY`` if it names none or there is no reply.
        """
        with self._lock:
            entry = self._streams.get(connection_id)
            series_items = list(entry['series'].items()) if entry else []

        now = self.module.shtime.now()
        for sid, params in series_items:
            if params['next_poll'] is not None and params['next_poll'] > now:
                continue
            reply = self._query_series(connection_id, sid, params)
            params['next_poll'] = (reply or {}).get('update', now + SERIES_DEFAULT_DELAY)
            # only the datapoint array crosses the wire - reply's other keys are internal cadence bookkeeping
            if reply:
                q.put({'type': 'series', 'sid': sid, 'series': reply.get('series')})

    # The SSE connection itself
    def _require_free_slot(self, server, client_id):
        """
        Check that *server* may carry one more stream for *client_id*; the caller holds ``self._lock``.

        Streams told to stop and streams of the same non-``None`` *client_id*, which
        a new stream replaces, do not count. There is no limit for ``server=None``.

        :raises cherrypy.HTTPError: 503 if the server's share of streams is used up
        """
        if server is None:
            return
        live = sum(
            1
            for entry in self._streams.values()
            if entry['server'] is server
            and not entry['stop'].is_set()
            and (client_id is None or entry['client_id'] != client_id)
        )
        if live >= max(1, int(server.requests.min * MAX_STREAM_POOL_SHARE)):
            raise cherrypy.HTTPError(503, 'Too many live streams')

    @staticmethod
    def _new_entry(client_id=None, server=None, leased=False):
        """
        Return the bookkeeping for one SSE connection.

        ``queue`` holds events for the client, ``triggers`` maps item path to
        ``(item, callback)``, ``series`` maps sid to its poll parameters,
        ``pending_items`` holds paths requested before item definitions were loaded,
        ``client_id`` groups the streams of one client, ``server`` is the HTTP server
        whose worker the stream holds, ``stop`` ends the stream's generator and
        ``lease_end`` is the monotonic time at which it ends by itself (``None``: never).
        """
        return {
            'queue': queue.Queue(),
            'triggers': {},
            'series': {},
            'pending_items': set(),
            'client_id': client_id,
            'server': server,
            'stop': threading.Event(),
            'lease_end': time.monotonic() + STREAM_LEASE if leased else None,
        }

    @staticmethod
    def _stop_stream(entry):
        """Make the generator of *entry* return; it is woken if it waits for events."""
        entry['stop'].set()
        entry['queue'].put(None)

    def _format_event(self, event_type, data):
        return f'event: {event_type}\ndata: {json.dumps(data, default=str)}\n\n'

    def _cleanup_stream(self, connection_id):
        """Unregister the stream *connection_id* and release its item triggers."""
        # once popped, edit() no longer finds the entry, so its subscriptions cannot change anymore
        with self._lock:
            entry = self._streams.pop(connection_id, None)
        if entry is None:
            return
        paths = list(entry['triggers'])
        for path in paths:
            self._remove_item_subscription(entry, path)
        self.logger.info(
            f'Stream {connection_id}: closed, released {len(paths)} item trigger(s), '
            f'{len(entry["series"])} series subscription(s)'
        )

    def _is_over(self, entry, secret):
        """Return whether the stream *entry*, opened under the JWT signing secret *secret*, has to end."""
        # without the alive check, only client disconnect ends the stream - cheroot's shutdown join() has no timeout.
        return not self._sh.alive or entry['stop'].is_set() or self._lease_expired(entry) or secret != self.jwt_secret

    def _stream_generator(self, client_id=None, leased=False, secret=None):
        """
        Register a stream for *client_id*, *leased* or not, and return its SSE body generator.

        The stream ends when *secret* is no longer the JWT signing secret.

        Older streams of the same non-``None`` *client_id* are told to stop.

        :raises cherrypy.HTTPError: 503 if the HTTP server has no free stream slot
        """
        connection_id = str(uuid.uuid4())
        entry = self._new_entry(client_id, _serving_server(), leased)
        q = entry['queue']
        with self._lock:
            self._require_free_slot(entry['server'], client_id)
            if client_id is not None:
                for old in self._streams.values():
                    if old['client_id'] == client_id:
                        self._stop_stream(old)
            self._streams[connection_id] = entry
        self.logger.info(f'Stream {connection_id}: opened')

        cherrypy.response.headers['Content-Type'] = 'text/event-stream'
        cherrypy.response.headers['Cache-Control'] = 'no-cache'
        cherrypy.response.headers['X-Accel-Buffering'] = 'no'
        cherrypy.response.stream = True

        def _generate():
            try:
                yield self._format_event('connection', {'connectionId': connection_id})
                last_write = time.monotonic()
                while not self._is_over(entry, secret):
                    try:
                        event = q.get(timeout=SERIES_POLL_INTERVAL)
                    except queue.Empty:
                        event = None
                    if self._is_over(entry, secret):
                        break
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
