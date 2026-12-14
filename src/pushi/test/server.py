#!/usr/bin/python
# -*- coding: utf-8 -*-

# Hive Pushi System
# Copyright (c) 2008-2024 Hive Solutions Lda.
#
# This file is part of Hive Pushi System.
#
# Hive Pushi System is free software: you can redistribute it and/or modify
# it under the terms of the Apache License as published by the Apache
# Foundation, either version 2.0 of the License, or (at your option) any
# later version.
#
# Hive Pushi System is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# Apache License for more details.
#
# You should have received a copy of the Apache License along with
# Hive Pushi System. If not, see <http://www.apache.org/licenses/>.

__author__ = "João Magalhães <joamag@hive.pt>"
""" The author(s) of the module """

__copyright__ = "Copyright (c) 2008-2024 Hive Solutions Lda."
""" The copyright for the module """

__license__ = "Apache License, Version 2.0"
""" The license for the module """

import json
import unittest

try:
    from unittest import mock
except ImportError:
    import mock

import netius
import netius.common

from pushi.net import errors
from pushi.net import server


class PushiConnectionTest(unittest.TestCase):
    """
    Unit tests for the PushiConnection class.

    Tests the sending of error messages to the client and the
    accounting of the received messages against the rate limit.
    """

    def setUp(self):
        """
        Sets up test fixtures before each test method.
        """

        # creates the server and a connection for it, replacing the
        # WebSocket send method so that the sent frames are captured
        self.server = server.PushiServer()
        self.connection = self.server.build_connection(
            mock.MagicMock(), ("127.0.0.1", 8080)
        )
        self.connection.send_ws = mock.MagicMock()

    def test_add_buffer(self):
        """
        Tests that the size of the buffered data is accounted as the
        data is added to the buffer.
        """

        self.connection.add_buffer(b"GET / HTTP/1.1")
        self.connection.add_buffer(b"\r\n")

        self.assertEqual(self.connection.buffer_l, [b"GET / HTTP/1.1", b"\r\n"])
        self.assertEqual(self.connection.buffer_s, 16)

    def test_get_buffer(self):
        """
        Tests that the size of the buffered data is reset only when the
        buffer is retrieved for deletion.
        """

        self.connection.add_buffer(b"abc")
        self.connection.add_buffer(b"def")

        self.assertEqual(self.connection.get_buffer(delete=False), b"abcdef")
        self.assertEqual(self.connection.buffer_s, 6)
        self.assertEqual(self.connection.get_buffer(), b"abcdef")
        self.assertEqual(self.connection.buffer_s, 0)
        self.assertEqual(self.connection.get_buffer(), b"")

    def test_do_handshake(self):
        """
        Tests that the size of the buffered data only accounts the data
        remaining after the handshake, and that it's kept while the
        handshake is incomplete, the size of the request being kept.
        """

        self.connection.add_buffer(b"GET /app/key HTTP/1.1\r\nHost: localhost")
        self.assertRaises(netius.DataError, self.connection.do_handshake)
        self.assertEqual(self.connection.buffer_s, 38)

        self.connection.add_buffer(b"\r\n\r\nremaining")
        self.connection.do_handshake()

        self.assertEqual(self.connection.handshake, True)
        self.assertEqual(self.connection.path, "/app/key")
        self.assertEqual(self.connection.buffer_l, [b"remaining"])
        self.assertEqual(self.connection.buffer_s, 9)
        self.assertEqual(self.connection.handshake_s, 42)

    def test_do_handshake_invalid(self):
        """
        Tests that a handshake request that can't be parsed (with no valid
        request line) is refused as an error of the client, leaving the
        handshake incomplete.
        """

        self.connection.add_buffer(b"INVALID\r\nHost: localhost\r\n\r\n")

        self.assertRaises(errors.ClientError, self.connection.do_handshake)
        self.assertEqual(self.connection.handshake, False)

    def test_accept_key(self):
        """
        Tests that the accept key is computed from the socket key of the
        handshake request, and that a request without it (not a websocket
        one) is refused as an error of the client.
        """

        self.connection.headers["sec-websocket-key"] = "dGhlIHNhbXBsZSBub25jZQ=="
        self.assertEqual(self.connection.accept_key(), "s3pPLMBiTxaQ9kYGzzhZRbK+xOo=")

        self.connection.headers["sec-websocket-key"] = ""
        self.assertRaises(errors.ClientError, self.connection.accept_key)

        del self.connection.headers["sec-websocket-key"]
        self.assertRaises(errors.ClientError, self.connection.accept_key)

    def test_send_error(self):
        """
        Tests that an error is sent as a Pusher error event, with an empty
        channel in case none is provided (as clients read it for every event).
        """

        self.connection.send_error("Message rate limit exceeded")

        json_d = json.loads(self.connection.send_ws.call_args[0][0])
        self.assertEqual(json_d["event"], "pusher:error")
        self.assertEqual(
            json.loads(json_d["data"]), dict(message="Message rate limit exceeded")
        )
        self.assertEqual(json_d["channel"], "")
        self.assertEqual(self.connection.count, 1)
        self.assertEqual(self.server.count, 1)

    def test_send_error_channel(self):
        """
        Tests that an error related with a channel includes it, so that
        the client is able to associate the error with the channel, and
        that a non string channel is replaced by an empty one.
        """

        self.connection.send_error("Channel limit exceeded", channel="global")
        self.connection.send_error("Message rate limit exceeded", channel=dict())

        frames = [
            json.loads(call[0][0]) for call in self.connection.send_ws.call_args_list
        ]
        self.assertEqual(frames[0]["channel"], "global")
        self.assertEqual(frames[1]["channel"], "")

    def test_send_error_pending(self):
        """
        Tests that a connection leaving more output unread than the message
        limit is closed instead of being sent more errors.
        """

        self.server.max_message = 100
        self.connection.close = mock.MagicMock()

        self.connection.pending_s = 100
        self.connection.send_error("Invalid or missing event")
        self.assertEqual(self.connection.send_ws.call_count, 1)
        self.assertEqual(self.connection.close.called, False)

        self.connection.pending_s = 101
        self.connection.send_error("Invalid or missing event")
        self.assertEqual(self.connection.send_ws.call_count, 1)
        self.assertEqual(self.connection.close.call_count, 1)

        self.server.max_message = 0
        self.connection.send_error("Invalid or missing event")
        self.assertEqual(self.connection.send_ws.call_count, 2)

    def test_check_rate_limit(self):
        """
        Tests that the messages within the rate limit are allowed and
        that the ones over it are refused until the window elapses.
        """

        self.server.rate_limit = 3
        self.server.rate_window = 60

        # sends one message more than the allowed in the window and
        # verifies that only the last one is refused
        with mock.patch("time.time", return_value=1000.0):
            results = [self.connection.check_rate_limit() for _index in range(4)]
        self.assertEqual(results, [True, True, True, False])

        # verifies that the messages remain refused until the very
        # end of the window (just before it elapses)
        with mock.patch("time.time", return_value=1059.9):
            self.assertEqual(self.connection.check_rate_limit(), False)

        # verifies that once the window elapses the counting restarts
        # and messages are allowed once again
        with mock.patch("time.time", return_value=1060.0):
            self.assertEqual(self.connection.check_rate_limit(), True)
        self.assertEqual(self.connection.rate_count, 1)

    def test_check_rate_limit_disabled(self):
        """
        Tests that no message is refused (nor accounted) when the rate
        limit is disabled (zero value).
        """

        self.server.rate_limit = 0

        results = [self.connection.check_rate_limit() for _index in range(1000)]

        self.assertEqual(all(results), True)
        self.assertEqual(self.connection.rate_count, 0)


class PushiServerTest(unittest.TestCase):
    """
    Unit tests for the PushiServer class.

    Tests the connection limits (global, per remote address and per app),
    the buffering and message size limits, the rate limit and the validation
    of the messages received from the clients.
    """

    def setUp(self):
        """
        Sets up test fixtures before each test method.
        """

        # creates the server and the key of the app to be used by the
        # connections (64 characters, as required by the server)
        self.server = server.PushiServer()
        self.app_key = "a" * 64

    def test_init(self):
        """
        Tests that the server initializes with the default limits.
        """

        self.assertEqual(self.server.max_connections, 10000)
        self.assertEqual(self.server.max_connections_app, 0)
        self.assertEqual(self.server.max_connections_ip, 0)
        self.assertEqual(self.server.max_message, 1048576)
        self.assertEqual(self.server.max_handshake, 16384)
        self.assertEqual(self.server.max_name, 200)
        self.assertEqual(self.server.max_channels, 1000)
        self.assertEqual(self.server.rate_limit, 0)
        self.assertEqual(self.server.rate_window, 60)
        self.assertEqual(self.server.ip_count, {})
        self.assertEqual(self.server.app_key_count, {})

    def test_init_conf(self):
        """
        Tests that the limits of the server are read from configuration.
        """

        with netius.conf_override("PUSHI_MAX_CONNECTIONS_IP", "5"):
            _server = server.PushiServer()

        self.assertEqual(_server.max_connections_ip, 5)

    def test_on_socket_c(self):
        """
        Tests that a socket within the limits is handled by the base server,
        which creates the connection for it.
        """

        socket_c = mock.MagicMock()

        with mock.patch.object(netius.servers.WSServer, "on_socket_c") as on_socket_c:
            self.server.on_socket_c(socket_c, ("127.0.0.1", 8080))

        on_socket_c.assert_called_once_with(self.server, socket_c, ("127.0.0.1", 8080))
        self.assertEqual(socket_c.close.called, False)

    def test_on_socket_c_limit(self):
        """
        Tests that a socket over the global limit is closed before any
        connection is created for it, leaving the counters untouched.
        """

        self.server.max_connections = 1
        self.server.on_connection_c(self._connection())
        socket_c = mock.MagicMock()

        with mock.patch.object(netius.servers.WSServer, "on_socket_c") as on_socket_c:
            self.server.on_socket_c(socket_c, ("127.0.0.2", 8080))

        self.assertEqual(on_socket_c.called, False)
        self.assertEqual(socket_c.close.call_count, 1)
        self.assertEqual(len(self.server.sockets), 1)
        self.assertEqual(self.server.ip_count, {"127.0.0.1": 1})

    def test_on_socket_c_limit_ip(self):
        """
        Tests that the sockets over the remote address limit are closed,
        however many times they are refused, while sockets from other
        addresses are still accepted.
        """

        self.server.max_connections_ip = 1
        self.server.on_connection_c(self._connection())

        with mock.patch.object(netius.servers.WSServer, "on_socket_c") as on_socket_c:
            sockets = [mock.MagicMock() for _index in range(3)]
            for socket_c in sockets:
                self.server.on_socket_c(socket_c, ("127.0.0.1", 8080))
            other = mock.MagicMock()
            self.server.on_socket_c(other, ("127.0.0.2", 8080))

        self.assertEqual([socket_c.close.call_count for socket_c in sockets], [1] * 3)
        self.assertEqual(other.close.called, False)
        on_socket_c.assert_called_once_with(self.server, other, ("127.0.0.2", 8080))
        self.assertEqual(self.server.ip_count, {"127.0.0.1": 1})

    def test_on_socket_c_unlimited(self):
        """
        Tests that no socket is refused when the limits are disabled.
        """

        self.server.max_connections = 0
        self.server.max_connections_ip = 0
        for _index in range(5):
            self.server.on_connection_c(self._connection())
        socket_c = mock.MagicMock()

        with mock.patch.object(netius.servers.WSServer, "on_socket_c") as on_socket_c:
            self.server.on_socket_c(socket_c, ("127.0.0.1", 8080))

        self.assertEqual(on_socket_c.call_count, 1)
        self.assertEqual(socket_c.close.called, False)

    def test_on_connection_c(self):
        """
        Tests that a new connection is tracked by the server and that the
        connect event is triggered.
        """

        on_connect = mock.MagicMock(oneshot=False)
        self.server.bind("connect", on_connect)

        first = self._connection()
        second = self._connection()
        self.server.on_connection_c(first)
        self.server.on_connection_c(second)

        self.assertEqual(
            self.server.sockets, {first.socket_id: first, second.socket_id: second}
        )
        self.assertEqual(self.server.ip_count, {"127.0.0.1": 2})
        self.assertEqual(first.remote_ip, "127.0.0.1")
        self.assertEqual(on_connect.call_count, 2)

    def test_on_connection_c_no_address(self):
        """
        Tests that a connection without an address (eg: UNIX socket) is
        accounted under an empty remote address.
        """

        connection = self._connection(None)
        self.server.on_connection_c(connection)

        self.assertEqual(connection.remote_ip, "")
        self.assertEqual(self.server.ip_count, {"": 1})

    def test_on_connection_d(self):
        """
        Tests that a disconnected connection is released from the server
        counters and that the disconnect event is triggered.
        """

        on_disconnect = mock.MagicMock(oneshot=False)
        self.server.bind("disconnect", on_disconnect)

        connection = self._connection()
        self._establish(connection)
        self.server.on_connection_d(connection)

        self.assertEqual(self.server.sockets, {})
        self.assertEqual(self.server.ip_count, {})
        self.assertEqual(self.server.app_key_count, {})
        self.assertEqual(on_disconnect.call_count, 1)
        self.assertEqual(on_disconnect.call_args[1]["app_key"], self.app_key)

    def test_on_data_buffer(self):
        """
        Tests that a connection buffering more data than the handshake limit
        while waiting for the handshake is closed.
        """

        self.server.max_handshake = 100

        connection = self._connection()
        self.server.on_connection_c(connection)
        self.server.on_data(connection, b"GET /app/" + b"a" * 80)
        self.assertEqual(connection.close.called, False)

        self.server.on_data(connection, b"a" * 80)
        self.assertEqual(connection.close.call_count, 1)

    def test_on_data_frame(self):
        """
        Tests that a connection buffering an incomplete frame over the limit
        is closed, while complete frames are handled as messages.
        """

        self.server.max_message = 100
        self.server.on_data_ws = mock.MagicMock()

        connection = self._connection()
        self._establish(connection)

        # sends a complete (and valid) frame that must be handled
        # as a message and that must not close the connection
        frame = netius.common.encode_ws(b'{"event": "ping"}', mask=True)
        self.server.on_data(connection, frame)
        self.server.on_data_ws.assert_called_once_with(connection, b'{"event": "ping"}')
        self.assertEqual(connection.close.called, False)

        # sends the first part of a frame larger than the limit, which
        # remains buffered and must close the connection
        frame = netius.common.encode_ws(b"a" * 1000, mask=True)
        self.server.on_data(connection, frame[:500])
        self.assertEqual(connection.close.call_count, 1)

    def test_on_data_frame_limit(self):
        """
        Tests that a frame with a payload of exactly the size limit, when
        received in parts, is not considered over the buffer limit.
        """

        self.server.max_message = 100
        self.server.on_data_ws = mock.MagicMock()

        connection = self._connection()
        self._establish(connection)

        # sends the frame (header included) in two parts, being the
        # first one larger than the limit (because of the header)
        frame = netius.common.encode_ws(b"a" * 100, mask=True)
        self.server.on_data(connection, frame[:-1])
        self.server.on_data(connection, frame[-1:])

        self.assertEqual(connection.close.called, False)
        self.server.on_data_ws.assert_called_once_with(connection, b"a" * 100)

    def test_on_data_unlimited(self):
        """
        Tests that no connection is closed because of the buffered data
        when the handshake and message size limits are disabled.
        """

        self.server.max_handshake = 0
        self.server.max_message = 0

        connection = self._connection()
        self.server.on_connection_c(connection)
        self.server.on_data(connection, b"a" * 200000)
        self.assertEqual(connection.close.called, False)

        connection = self._connection()
        self._establish(connection)
        frame = netius.common.encode_ws(b"a" * 200000, mask=True)
        self.server.on_data(connection, frame[:100000])
        self.assertEqual(connection.close.called, False)

    def test_on_data_handshake(self):
        """
        Tests that a websocket handshake request is answered with the accept
        key of its socket key, establishing the connection for the app.
        """

        connection = self._connection()
        connection.send = mock.MagicMock()
        self.server.on_connection_c(connection)

        self.server.on_data(
            connection,
            b"GET /app/"
            + self.app_key.encode("utf-8")
            + b" HTTP/1.1\r\nHost: localhost\r\n"
            + b"Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n\r\n",
        )

        response = connection.send.call_args[0][0]
        response = response if isinstance(response, str) else response.decode("utf-8")
        self.assertEqual(response.startswith("HTTP/1.1 101 Switching Protocols"), True)
        self.assertEqual(
            "Sec-WebSocket-Accept: s3pPLMBiTxaQ9kYGzzhZRbK+xOo=" in response, True
        )
        self.assertEqual(connection.app_key, self.app_key)
        self.assertEqual(self.server.app_key_count, {self.app_key: 1})
        frames = self._frames(connection)
        self.assertEqual(frames[0]["event"], "pusher:connection_established")

    def test_on_data_handshake_key(self):
        """
        Tests that a request that is not a websocket handshake (with no
        socket key) is refused as an error of the client, before sending
        the handshake response or loading the app.
        """

        connection = self._connection()
        connection.send = mock.MagicMock()
        self.server.on_connection_c(connection)

        self.assertRaises(
            errors.ClientError,
            self.server.on_data,
            connection,
            b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n",
        )
        self.assertEqual(connection.send.called, False)
        self.assertEqual(connection.app_key, None)
        self.assertEqual(self.server.app_key_count, {})

    def test_on_exception(self):
        """
        Tests that an error of a client is handled as an expected one,
        logged at the debug level (with no stack) as the connection is
        closed, instead of as a warning.
        """

        connection = self._connection()
        exception = errors.ClientError("Invalid app key loaded")

        with mock.patch.object(self.server, "debug") as debug:
            with mock.patch.object(self.server, "warning") as warning:
                self.server.on_exception(exception, connection)

        debug.assert_called_once_with(exception)
        self.assertEqual(warning.called, False)
        self.assertEqual(connection.close.call_count, 1)
        self.assertEqual(
            connection.close.call_args[1]["error"], "Invalid app key loaded"
        )

    def test_on_exception_other(self):
        """
        Tests that any other error (not of a client) is still logged as a
        warning with its stack, as the connection is closed.
        """

        connection = self._connection()
        exception = RuntimeError("Unexpected error")

        with mock.patch.object(self.server, "debug") as debug:
            with mock.patch.object(self.server, "warning") as warning:
                with mock.patch.object(self.server, "log_stack") as log_stack:
                    self.server.on_exception(exception, connection)

        warning.assert_called_once_with(exception, stack=True)
        self.assertEqual(log_stack.call_count, 1)
        self.assertEqual(debug.called, False)
        self.assertEqual(connection.close.call_count, 1)

    def test_on_handshake(self):
        """
        Tests that a handshake loads the app key, accounts the connection
        for the app and sends the connection established event.
        """

        connection = self._connection()
        self._establish(connection)

        self.assertEqual(connection.app_key, self.app_key)
        self.assertEqual(self.server.app_key_count, {self.app_key: 1})
        frames = self._frames(connection)
        self.assertEqual(frames[0]["event"], "pusher:connection_established")
        self.assertEqual(
            json.loads(frames[0]["data"]), dict(socket_id=connection.socket_id)
        )

    def test_on_handshake_limit(self):
        """
        Tests that a connection over the app limit receives an error and
        is closed, without being accounted for the app.
        """

        self.server.max_connections_app = 1

        first = self._connection()
        second = self._connection()
        self._establish(first)
        self._establish(second)

        # verifies that the second connection was refused and closed
        # after sending the error (flushing it before closing)
        frames = self._frames(second)
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0]["event"], "pusher:error")
        second.close.assert_called_once_with(flush=True)
        self.assertEqual(second.app_key, None)
        self.assertEqual(self.server.app_key_count, {self.app_key: 1})

        # verifies that closing the refused connection keeps the app
        # counter and that closing the accepted one releases it
        self.server.on_connection_d(second)
        self.assertEqual(self.server.app_key_count, {self.app_key: 1})
        self.server.on_connection_d(first)
        self.assertEqual(self.server.app_key_count, {})

    def test_on_handshake_limit_error(self):
        """
        Tests that a connection over the app limit, closed when sent the
        error (eg: not reading its output), is not released from the app
        counter, as it was never accounted for the app.
        """

        self.server.max_connections_app = 1
        self.server.max_message = 100

        first = self._connection()
        self._establish(first)

        # makes the closing of the second connection release it (as netius
        # does), with its output unread so that the error closes it
        second = self._connection()
        closed = []

        def close(*args, **kwargs):
            if closed:
                return
            closed.append(True)
            self.server.on_connection_d(second)

        second.close = close
        second.pending_s = 1000
        self._establish(second)

        self.assertEqual(closed, [True])
        self.assertEqual(second.app_key, None)
        self.assertEqual(self.server.app_key_count, {self.app_key: 1})

    def test_on_handshake_size(self):
        """
        Tests that a connection whose handshake request is over the limit
        is closed before loading the app, even when the request was completed
        by a single read (never buffered over the limit).
        """

        self.server.max_handshake = 100

        connection = self._connection()
        self.server.on_connection_c(connection)
        connection.handshake = True
        connection.handshake_s = 101
        connection.path = "/app/" + self.app_key
        self.server.on_handshake(connection)

        self.assertEqual(connection.close.call_count, 1)
        self.assertEqual(connection.app_key, None)
        self.assertEqual(self.server.app_key_count, {})
        self.assertEqual(self._frames(connection), [])

    def test_on_handshake_invalid(self):
        """
        Tests that a handshake with an invalid (or missing) app key fails
        as an error of the client, without accounting the connection for
        any app.
        """

        for path in ("/app/invalid", "/app/"):
            connection = self._connection()
            self.server.on_connection_c(connection)
            connection.path = path

            self.assertRaises(errors.ClientError, self.server.on_handshake, connection)
            self.assertEqual(connection.app_key, None)
        self.assertEqual(self.server.app_key_count, {})

    def test_on_data_ws(self):
        """
        Tests that the messages are dispatched to the handler of the event
        or to the generic event handler for the custom events.
        """

        self.server.handle_pusher_subscribe = mock.MagicMock()
        self.server.handle_event = mock.MagicMock()

        connection = self._connection()
        self._establish(connection)

        self.server.on_data_ws(
            connection, b'{"event": "pusher:subscribe", "data": {"channel": "global"}}'
        )
        self.server.on_data_ws(
            connection, b'{"event": "order.created", "channel": "global", "data": 1}'
        )

        self.assertEqual(self.server.handle_pusher_subscribe.call_count, 1)
        self.assertEqual(self.server.handle_event.call_count, 1)
        json_d = self.server.handle_event.call_args[0][1]
        self.assertEqual(json_d["event"], "order.created")

    def test_on_data_ws_close(self):
        """
        Tests that empty messages and close frames are ignored.
        """

        self.server.handle_event = mock.MagicMock()

        connection = self._connection()
        self._establish(connection)
        self.server.on_data_ws(connection, b"")
        self.server.on_data_ws(connection, server.PushiServer.WS_CLOSE_FRAME)

        self.assertEqual(self.server.handle_event.called, False)
        self.assertEqual(len(self._frames(connection)), 1)

    def test_on_data_ws_no_app(self):
        """
        Tests that the messages of a connection without app (refused by
        the app limit) are ignored.
        """

        self.server.handle_event = mock.MagicMock()

        connection = self._connection()
        self.server.on_connection_c(connection)
        self.server.on_data_ws(connection, b'{"event": "message"}')

        self.assertEqual(self.server.handle_event.called, False)
        self.assertEqual(self._frames(connection), [])

    def test_on_data_ws_size(self):
        """
        Tests that a message over the size limit is dropped with an error.
        """

        self.server.max_message = 20
        self.server.handle_event = mock.MagicMock()

        connection = self._connection()
        self._establish(connection)
        self.server.on_data_ws(connection, b'{"event": "message", "data": 1}')

        self.assertEqual(self.server.handle_event.called, False)
        self.assertEqual(
            self._errors(connection), [dict(message="Message size limit exceeded")]
        )

    def test_on_data_ws_rate(self):
        """
        Tests that the messages over the rate limit are dropped, sending the
        error (with the channel of the message) only for the first one.
        """

        self.server.rate_limit = 2
        self.server.handle_event = mock.MagicMock()

        connection = self._connection()
        self._establish(connection)
        for _index in range(5):
            self.server.on_data_ws(
                connection, b'{"event": "message", "channel": "global", "data": 1}'
            )

        self.assertEqual(self.server.handle_event.call_count, 2)
        errors = [
            frame
            for frame in self._frames(connection)
            if frame["event"] == "pusher:error"
        ]
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0]["channel"], "global")
        self.assertEqual(
            json.loads(errors[0]["data"]), dict(message="Message rate limit exceeded")
        )

    def test_on_data_ws_rate_subscription(self):
        """
        Tests that the (un)subscription messages are not accounted in the
        rate limit (eg: re-subscription of the channels on reconnect).
        """

        self.server.rate_limit = 2
        self.server.handle_pusher_subscribe = mock.MagicMock()
        self.server.handle_pusher_unsubscribe = mock.MagicMock()

        connection = self._connection()
        self._establish(connection)
        for _index in range(5):
            self.server.on_data_ws(
                connection,
                b'{"event": "pusher:subscribe", "data": {"channel": "global"}}',
            )
            self.server.on_data_ws(
                connection,
                b'{"event": "pusher:unsubscribe", "data": {"channel": "global"}}',
            )

        self.assertEqual(self.server.handle_pusher_subscribe.call_count, 5)
        self.assertEqual(self.server.handle_pusher_unsubscribe.call_count, 5)
        self.assertEqual(connection.rate_count, 0)
        self.assertEqual(self._errors(connection), [])

    def test_on_data_ws_invalid(self):
        """
        Tests that the messages that are not objects with a valid event are
        dropped with an error, instead of failing on dispatch.
        """

        self.server.handle_event = mock.MagicMock()

        connection = self._connection()
        self._establish(connection)
        for message in (
            b"[1, 2]",
            b'"message"',
            b"{}",
            b'{"event": ""}',
            b'{"event": 1}',
        ):
            self.server.on_data_ws(connection, message)

        self.assertEqual(self.server.handle_event.called, False)
        self.assertEqual(
            self._errors(connection), [dict(message="Invalid or missing event")] * 5
        )

    def test_on_data_ws_invalid_json(self):
        """
        Tests that a message that is not valid JSON (eg: a close frame with
        the normal closure code) closes the connection, without raising.
        """

        self.server.handle_event = mock.MagicMock()

        for message in (b"invalid", b"\x03\xe8", b"\x03\xe8done"):
            connection = self._connection()
            self._establish(connection)
            self.server.on_data_ws(connection, message)

            self.assertEqual(connection.close.call_count, 1)
            self.assertEqual(len(self._frames(connection)), 1)

        self.assertEqual(self.server.handle_event.called, False)

    def test_on_data_ws_event_length(self):
        """
        Tests that a message with an event name over the length limit is
        dropped with an error.
        """

        self.server.max_name = 10
        self.server.handle_event = mock.MagicMock()

        connection = self._connection()
        self._establish(connection)
        self.server.on_data_ws(connection, b'{"event": "abcdefghijk"}')
        self.server.on_data_ws(connection, b'{"event": "abcdefghij"}')

        self.assertEqual(self.server.handle_event.call_count, 1)
        self.assertEqual(
            self._errors(connection),
            [dict(message="Event name length limit exceeded")],
        )

    def test_on_data_ws_ascii(self):
        """
        Tests that a non ASCII event name is handled as a client event,
        without looking up a handler method for it (as such attribute
        names fail in Python 2).
        """

        self.server.handle_event = mock.MagicMock()

        connection = self._connection()
        self._establish(connection)
        with mock.patch("pushi.net.server.hasattr", create=True) as mock_hasattr:
            self.server.on_data_ws(
                connection,
                b'{"event": "\\u00e9vent", "channel": "global", "data": 1}',
            )

        self.assertEqual(mock_hasattr.called, False)
        self.assertEqual(self.server.handle_event.call_count, 1)

    def test_on_data_ws_refused(self):
        """
        Tests that the operations refused by the state (eg: invalid signature)
        are answered with an error for their channel, keeping the connection
        open, while other failures are still raised.
        """

        self.server.state = mock.MagicMock()
        self.server.state.trigger.side_effect = RuntimeError("Socket is not allowed")
        self.server.bind(
            "subscribe",
            mock.MagicMock(
                side_effect=RuntimeError("Invalid signature"), oneshot=False
            ),
        )

        connection = self._connection()
        self._establish(connection)
        self.server.on_data_ws(
            connection,
            b'{"event": "pusher:subscribe", "data": {"channel": "private-room"}}',
        )
        self.server.on_data_ws(
            connection, b'{"event": "message", "channel": "global", "data": 1}'
        )

        errors = [
            frame
            for frame in self._frames(connection)
            if frame["event"] == "pusher:error"
        ]
        self.assertEqual(
            [(frame["channel"], json.loads(frame["data"])) for frame in errors],
            [
                ("private-room", dict(message="Invalid signature")),
                ("global", dict(message="Socket is not allowed")),
            ],
        )
        self.assertEqual(connection.channels, [])
        self.assertEqual(connection.close.called, False)

        self.server.state.trigger.side_effect = KeyError("channel")
        self.assertRaises(
            KeyError,
            self.server.on_data_ws,
            connection,
            b'{"event": "message", "channel": "global", "data": 1}',
        )

    def test_handle_pusher_subscribe(self):
        """
        Tests that a subscription triggers the subscribe event and tracks
        the channel as subscribed by the connection.
        """

        on_subscribe = mock.MagicMock(oneshot=False)
        self.server.bind("subscribe", on_subscribe)

        connection = self._connection()
        self._establish(connection)
        self.server.handle_pusher_subscribe(
            connection, dict(data=dict(channel="private-global", auth="auth"))
        )

        self.assertEqual(on_subscribe.call_count, 1)
        self.assertEqual(on_subscribe.call_args[1]["channel"], "private-global")
        self.assertEqual(on_subscribe.call_args[1]["auth"], "auth")
        self.assertEqual(connection.channels, ["private-global"])

    def test_handle_pusher_subscribe_state(self):
        """
        Tests that a subscription with state sends the subscription
        succeeded event with the channel information.
        """

        self.server.state = mock.MagicMock()
        self.server.state.get_channel.return_value = dict(name="global")

        connection = self._connection()
        self._establish(connection)
        self.server.handle_pusher_subscribe(
            connection, dict(data=dict(channel="global"))
        )

        frames = self._frames(connection)
        self.assertEqual(frames[-1]["event"], "pusher_internal:subscription_succeeded")
        self.assertEqual(frames[-1]["channel"], "global")
        self.assertEqual(json.loads(frames[-1]["data"]), dict(name="global"))

    def test_handle_pusher_subscribe_invalid(self):
        """
        Tests that a subscription with an invalid channel or data is
        refused with an error and without triggering the subscribe event.
        """

        on_subscribe = mock.MagicMock(oneshot=False)
        self.server.bind("subscribe", on_subscribe)

        connection = self._connection()
        self._establish(connection)
        for json_d in (
            dict(),
            dict(data="global"),
            dict(data=dict()),
            dict(data=dict(channel=1)),
        ):
            self.server.handle_pusher_subscribe(connection, json_d)

        self.assertEqual(on_subscribe.called, False)
        self.assertEqual(connection.channels, [])
        self.assertEqual(
            self._errors(connection), [dict(message="Invalid or missing channel")] * 4
        )

    def test_handle_pusher_subscribe_length(self):
        """
        Tests that a subscription to a channel with a name over the length
        limit is refused with an error, unless the limit is disabled.
        """

        self.server.max_name = 10
        on_subscribe = mock.MagicMock(oneshot=False)
        self.server.bind("subscribe", on_subscribe)

        connection = self._connection()
        self._establish(connection)
        self.server.handle_pusher_subscribe(
            connection, dict(data=dict(channel="a" * 11))
        )
        self.server.handle_pusher_subscribe(
            connection, dict(data=dict(channel="a" * 10))
        )

        self.assertEqual(on_subscribe.call_count, 1)
        self.assertEqual(connection.channels, ["a" * 10])
        errors = [
            frame
            for frame in self._frames(connection)
            if frame["event"] == "pusher:error"
        ]
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0]["channel"], "a" * 11)
        self.assertEqual(
            json.loads(errors[0]["data"]),
            dict(message="Channel name length limit exceeded"),
        )

        self.server.max_name = 0
        self.server.handle_pusher_subscribe(
            connection, dict(data=dict(channel="a" * 1000))
        )
        self.assertEqual(on_subscribe.call_count, 2)

    def test_handle_pusher_subscribe_limit(self):
        """
        Tests that a connection is not able to subscribe more channels than
        the limit, while being able to re-subscribe its channels.
        """

        self.server.max_channels = 2
        on_subscribe = mock.MagicMock(oneshot=False)
        self.server.bind("subscribe", on_subscribe)

        connection = self._connection()
        self._establish(connection)
        for channel in ("first", "second", "third", "first"):
            self.server.handle_pusher_subscribe(
                connection, dict(data=dict(channel=channel))
            )

        self.assertEqual(on_subscribe.call_count, 3)
        self.assertEqual(connection.channels, ["first", "second"])
        errors = [
            frame
            for frame in self._frames(connection)
            if frame["event"] == "pusher:error"
        ]
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0]["channel"], "third")
        self.assertEqual(
            json.loads(errors[0]["data"]), dict(message="Channel limit exceeded")
        )

    def test_handle_pusher_subscribe_unlimited(self):
        """
        Tests that the number of channels is not limited when the channel
        limit is disabled.
        """

        self.server.max_channels = 0

        connection = self._connection()
        self._establish(connection)
        for index in range(10):
            self.server.handle_pusher_subscribe(
                connection, dict(data=dict(channel="channel-%d" % index))
            )

        self.assertEqual(len(connection.channels), 10)

    def test_handle_pusher_subscribe_error(self):
        """
        Tests that a failed subscription (eg: invalid signature) does not
        track the channel as subscribed by the connection.
        """

        self.server.bind(
            "subscribe", mock.MagicMock(side_effect=RuntimeError(), oneshot=False)
        )

        connection = self._connection()
        self._establish(connection)

        self.assertRaises(
            RuntimeError,
            self.server.handle_pusher_subscribe,
            connection,
            dict(data=dict(channel="private-global")),
        )
        self.assertEqual(connection.channels, [])

    def test_handle_pusher_unsubscribe(self):
        """
        Tests that an unsubscription triggers the unsubscribe event and
        stops tracking the channel as subscribed by the connection.
        """

        on_unsubscribe = mock.MagicMock(oneshot=False)
        self.server.bind("unsubscribe", on_unsubscribe)

        connection = self._connection()
        self._establish(connection)
        self.server.handle_pusher_subscribe(
            connection, dict(data=dict(channel="global"))
        )
        self.server.handle_pusher_unsubscribe(
            connection, dict(data=dict(channel="global"))
        )
        self.server.handle_pusher_unsubscribe(
            connection, dict(data=dict(channel="other"))
        )

        self.assertEqual(on_unsubscribe.call_count, 2)
        self.assertEqual(connection.channels, [])

    def test_handle_pusher_unsubscribe_invalid(self):
        """
        Tests that an unsubscription with an invalid channel is refused
        with an error and without triggering the unsubscribe event.
        """

        on_unsubscribe = mock.MagicMock(oneshot=False)
        self.server.bind("unsubscribe", on_unsubscribe)

        connection = self._connection()
        self._establish(connection)
        self.server.handle_pusher_unsubscribe(connection, dict(data=None))

        self.assertEqual(on_unsubscribe.called, False)
        self.assertEqual(
            self._errors(connection), [dict(message="Invalid or missing channel")]
        )

    def test_handle_pusher_unsubscribe_refused(self):
        """
        Tests that a refused unsubscription (eg: of a channel already left
        through the alias of a personal channel) still releases the channel
        from the ones subscribed by the connection, answering the error.
        """

        self.server.max_channels = 1

        connection = self._connection()
        self._establish(connection)
        self.server.handle_pusher_subscribe(
            connection, dict(data=dict(channel="global"))
        )
        self.server.bind(
            "unsubscribe",
            mock.MagicMock(
                side_effect=RuntimeError("Not subscribed/eligible to channel"),
                oneshot=False,
            ),
        )
        self.server.on_data_ws(
            connection,
            b'{"event": "pusher:unsubscribe", "data": {"channel": "global"}}',
        )

        self.assertEqual(connection.channels, [])
        self.assertEqual(
            self._errors(connection),
            [dict(message="Not subscribed/eligible to channel")],
        )

        # verifies that the slot of the channel is available again
        self.server.handle_pusher_subscribe(
            connection, dict(data=dict(channel="other"))
        )
        self.assertEqual(connection.channels, ["other"])

    def test_handle_pusher_latest(self):
        """
        Tests that the latest operation validates the channel and sends
        the latest events of the channel.
        """

        on_validate = mock.MagicMock(oneshot=False)
        self.server.bind("validate", on_validate)
        self.server.state = mock.MagicMock()
        self.server.state.get_channel.return_value = dict(events=[])

        connection = self._connection()
        self._establish(connection)
        self.server.handle_pusher_latest(
            connection, dict(data=dict(channel="global", skip=5, count=2))
        )

        self.assertEqual(on_validate.call_count, 1)
        self.server.state.get_channel.assert_called_once_with(
            self.app_key, "global", skip=5, count=2, limit=False
        )
        self.assertEqual(
            self._frames(connection)[-1]["event"], "pusher_internal:latest"
        )

    def test_handle_pusher_latest_invalid(self):
        """
        Tests that the latest operation with an invalid channel is refused
        with an error and without triggering the validate event.
        """

        on_validate = mock.MagicMock(oneshot=False)
        self.server.bind("validate", on_validate)

        connection = self._connection()
        self._establish(connection)
        self.server.handle_pusher_latest(connection, dict(data=dict(channel=[])))

        self.assertEqual(on_validate.called, False)
        self.assertEqual(
            self._errors(connection), [dict(message="Invalid or missing channel")]
        )

    def test_handle_event(self):
        """
        Tests that a client event is triggered in the state for the channel.
        """

        self.server.state = mock.MagicMock()
        self.server.state.app_key_to_app_id.return_value = "app_id"

        connection = self._connection()
        self._establish(connection)
        self.server.handle_event(
            connection, dict(event="message", channel="global", data="hello")
        )

        self.server.state.trigger.assert_called_once_with(
            "app_id",
            "message",
            "hello",
            channels=("global",),
            echo=False,
            persist=True,
            owner_id=connection.socket_id,
        )

    def test_handle_event_peer(self):
        """
        Tests that a client event for a generated peer channel, with a name
        over the length limit, is still triggered in the state.
        """

        self.server.state = mock.MagicMock()
        self.server.state.app_key_to_app_id.return_value = "app_id"

        connection = self._connection()
        self._establish(connection)
        channel = "peer-" + "r" * 130 + ":" + "a" * 36 + "&" + "b" * 36
        self.server.handle_event(
            connection, dict(event="message", channel=channel, data="hello")
        )

        self.assertEqual(len(channel) > self.server.max_name, True)
        self.assertEqual(self.server.state.trigger.call_count, 1)
        self.assertEqual(self.server.state.trigger.call_args[1]["channels"], (channel,))

    def test_handle_event_invalid(self):
        """
        Tests that a client event without a valid channel or without data
        is refused with an error, instead of failing.
        """

        self.server.state = mock.MagicMock()

        connection = self._connection()
        self._establish(connection)
        self.server.handle_event(connection, dict(event="message", data="hello"))
        self.server.handle_event(connection, dict(event="message", channel="global"))

        self.assertEqual(self.server.state.trigger.called, False)
        frames = self._frames(connection)[1:]
        self.assertEqual(
            json.loads(frames[0]["data"]), dict(message="Invalid or missing channel")
        )
        self.assertEqual(json.loads(frames[1]["data"]), dict(message="Missing data"))
        self.assertEqual(frames[1]["channel"], "global")

    def test_validate_channel(self):
        """
        Tests the validation of channel names, refusing missing and non
        string names, while not limiting their length (only enforced on
        subscription, as generated peer channels may be longer).
        """

        self.server.max_name = 10

        connection = self._connection()
        connection.send_ws = mock.MagicMock()

        self.assertEqual(self.server.validate_channel(connection, "global"), True)
        self.assertEqual(self.server.validate_channel(connection, "a" * 11), True)
        self.assertEqual(self.server.validate_channel(connection, None), False)
        self.assertEqual(self.server.validate_channel(connection, ""), False)
        self.assertEqual(self.server.validate_channel(connection, 1), False)
        self.assertEqual(self.server.validate_channel(connection, {}), False)

        self.assertEqual(
            self._errors(connection), [dict(message="Invalid or missing channel")] * 4
        )

    def test_release(self):
        """
        Tests that releasing a key decrements its count, removing it once
        no longer used and ignoring unknown keys.
        """

        counts = dict(first=2, second=1)

        self.server._release(counts, "first")
        self.server._release(counts, "second")
        self.server._release(counts, "third")

        self.assertEqual(counts, dict(first=1))

    def _connection(self, address=("127.0.0.1", 8080)):
        connection = self.server.build_connection(mock.MagicMock(), address)
        connection.close = mock.MagicMock()
        connection.send_ws = mock.MagicMock()
        return connection

    def _establish(self, connection):
        self.server.on_connection_c(connection)
        connection.handshake = True
        connection.path = "/app/" + self.app_key
        self.server.on_handshake(connection)

    def _frames(self, connection):
        return [json.loads(call[0][0]) for call in connection.send_ws.call_args_list]

    def _errors(self, connection):
        return [
            json.loads(frame["data"])
            for frame in self._frames(connection)
            if frame["event"] == "pusher:error"
        ]


if __name__ == "__main__":
    unittest.main()
