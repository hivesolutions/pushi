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

import time
import uuid
import json

import netius.servers

MAX_CONNECTIONS = 10000
""" The default maximum number of connections that the server
accepts at the same time, a zero value disables the limit """

MAX_CONNECTIONS_APP = 0
""" The default maximum number of connections that a single app
may have at the same time, disabled (zero) by default as anyone
holding the (public) app key would be able to exhaust it """

MAX_CONNECTIONS_IP = 0
""" The default maximum number of connections from a single remote
address, disabled (zero) by default as every client shares the same
address when the server runs behind a proxy or a load balancer """

MAX_MESSAGE = 1048576
""" The default maximum size (in bytes) of a message, also bounding
the data that is buffered while waiting for the completion of a frame
and the output that a connection may leave unread while being sent
errors, a zero value disables the limit """

MAX_HANDSHAKE = 16384
""" The default maximum size (in bytes) of the data that is buffered
while waiting for the completion of the handshake, smaller than the
message limit as each incomplete read re-parses the complete buffer,
a zero value disables the limit """

MAX_NAME = 200
""" The default maximum length of the event and channel names, a
zero value disables the limit """

MAX_CHANNELS = 1000
""" The default maximum number of channels that a connection may
subscribe by itself, the channels subscribed internally (eg: peer
and alias channels) are not counted, a zero value disables the limit """

RATE_LIMIT = 0
""" The default maximum number of messages that a connection may
send in each rate window, disabled (zero) by default as some clients
legitimately send a message for each line of an output stream, notice
that the (un)subscription messages are never accounted """

RATE_WINDOW = 60
""" The default duration (in seconds) of the rate window used to
limit the number of messages sent by a connection """


class ClientError(RuntimeError):
    """
    Error caused by an invalid request of a client (eg: a handshake
    with no valid app key), an expected error that is logged at the
    debug level only, as a misconfigured client retrying the request
    would otherwise flood the logs with warnings.
    """

    pass


class PushiConnection(netius.servers.WSConnection):
    def __init__(self, *args, **kwargs):
        netius.servers.WSConnection.__init__(self, *args, **kwargs)
        self.app_key = None
        self.socket_id = str(uuid.uuid4())
        self.channels = []
        self.count = 0
        self.remote_ip = None
        self.buffer_s = 0
        self.handshake_s = 0
        self.rate_start = 0
        self.rate_count = 0

    def add_buffer(self, data):
        netius.servers.WSConnection.add_buffer(self, data)
        self.buffer_s += len(data)

    def get_buffer(self, delete=True):
        buffer = netius.servers.WSConnection.get_buffer(self, delete=delete)
        if delete:
            self.buffer_s = 0
        return buffer

    def do_handshake(self):
        # runs the handshake and then re-calculates the size of the buffer,
        # as the handshake replaces the buffer with the data that remains
        # after the handshake request (at most one value), keeping the size
        # of the handshake request (to be verified against its limit)
        buffer_s = self.buffer_s
        netius.servers.WSConnection.do_handshake(self)
        self.buffer_s = sum(len(value) for value in self.buffer_l)
        self.handshake_s = buffer_s - self.buffer_s

    def accept_key(self):
        # verifies that the handshake request carries the socket key, as a
        # request without it is not a websocket one (eg: a plain HTTP request
        # of a crawler) and so an error of the client
        socket_key = self.headers.get("sec-websocket-key", None)
        if not socket_key:
            raise ClientError("No socket key found in headers")
        return netius.servers.WSConnection.accept_key(self)

    def send_pushi(self, json_d):
        data = json.dumps(json_d)
        self.send_ws(data)
        self.count += 1
        self.owner.count += 1

    def send_error(self, message, channel=None):
        # in case the connection is leaving more output unread than the
        # message limit (eg: flooding the server with invalid messages
        # without reading the errors) the connection is closed instead
        max_message = self.owner.max_message
        if max_message and self.pending_s > max_message:
            self.close()
            return

        # sends the error event, notice that the channel is always set
        # (empty when unknown) as the clients read it for every event
        channel = channel if netius.legacy.is_string(channel) else ""
        json_d = dict(
            event="pusher:error",
            data=json.dumps(dict(message=message)),
            channel=channel,
        )
        self.send_pushi(json_d)

    def check_rate_limit(self):
        """
        Accounts a new message received from the connection and
        verifies if it is within the rate limit of the server.

        The limit is enforced using a fixed window, so that the
        verification runs in constant time for every message.

        :rtype: bool
        :return: If the message is allowed, meaning that the
        connection is not over the rate limit.
        """

        # in case the rate limit is disabled (zero value) there's
        # no accounting to be done and the message is allowed
        if not self.owner.rate_limit:
            return True

        # restarts the window in case the current one has already
        # elapsed and then accounts the message in the window
        current = time.time()
        if current - self.rate_start >= self.owner.rate_window:
            self.rate_start = current
            self.rate_count = 0
        self.rate_count += 1

        return self.rate_count <= self.owner.rate_limit

    def load_app(self):
        app_key = self.path.rsplit("/", 1)[-1]
        is_unicode = netius.legacy.is_unicode(app_key)
        if not is_unicode:
            app_key = app_key.decode("utf-8")
        if not app_key:
            raise ClientError("Invalid app key loaded")
        if not len(app_key) == 64:
            raise ClientError("Invalid app key length")
        self.app_key = app_key


class PushiServer(netius.servers.WSServer):
    WS_CLOSE_FRAME = b"\x03\xe9"
    WS_HEADER_SIZE = 14

    def __init__(self, state=None, *args, **kwargs):
        netius.servers.WSServer.__init__(self, *args, **kwargs)
        self.state = state
        self.sockets = {}
        self.ip_count = {}
        self.app_key_count = {}
        self.count = 0
        self.max_connections = netius.conf(
            "PUSHI_MAX_CONNECTIONS", MAX_CONNECTIONS, cast=int
        )
        self.max_connections_app = netius.conf(
            "PUSHI_MAX_CONNECTIONS_APP", MAX_CONNECTIONS_APP, cast=int
        )
        self.max_connections_ip = netius.conf(
            "PUSHI_MAX_CONNECTIONS_IP", MAX_CONNECTIONS_IP, cast=int
        )
        self.max_message = netius.conf("PUSHI_MAX_MESSAGE", MAX_MESSAGE, cast=int)
        self.max_handshake = netius.conf("PUSHI_MAX_HANDSHAKE", MAX_HANDSHAKE, cast=int)
        self.max_name = netius.conf("PUSHI_MAX_NAME", MAX_NAME, cast=int)
        self.max_channels = netius.conf("PUSHI_MAX_CHANNELS", MAX_CHANNELS, cast=int)
        self.rate_limit = netius.conf("PUSHI_RATE_LIMIT", RATE_LIMIT, cast=int)
        self.rate_window = netius.conf("PUSHI_RATE_WINDOW", RATE_WINDOW, cast=int)

    def info_dict(self):
        info = netius.servers.WSServer.info_dict(self)
        info["count"] = self.count
        return info

    def on_socket_c(self, socket_c, address):
        # verifies that neither the global nor the remote address limits
        # are exceeded, closing the socket otherwise, before any connection
        # is created for it (and before the SSL handshake is started)
        remote_ip = address[0] if address else ""
        ip_count = self.ip_count.get(remote_ip, 0)
        if self.max_connections and len(self.sockets) >= self.max_connections:
            self.warning("Connection limit reached, refusing connection")
            socket_c.close()
            return
        if self.max_connections_ip and ip_count >= self.max_connections_ip:
            self.debug("Connection limit reached for '%s'" % remote_ip)
            socket_c.close()
            return

        netius.servers.WSServer.on_socket_c(self, socket_c, address)

    def on_connection_c(self, connection):
        netius.servers.WSServer.on_connection_c(self, connection)
        remote_ip = connection.address[0] if connection.address else ""
        connection.remote_ip = remote_ip
        self.ip_count[remote_ip] = self.ip_count.get(remote_ip, 0) + 1
        self.sockets[connection.socket_id] = connection
        self.trigger(
            "connect",
            connection=connection,
            app_key=connection.app_key,
            socket_id=connection.socket_id,
        )

    def on_connection_d(self, connection):
        netius.servers.WSServer.on_connection_d(self, connection)

        # releases the connection from the counters, notice that the app
        # key is only set for connections accounted in the app counter
        # (as defined in the handshake)
        del self.sockets[connection.socket_id]
        self._release(self.ip_count, connection.remote_ip)
        if connection.app_key:
            self._release(self.app_key_count, connection.app_key)

        self.trigger(
            "disconnect",
            connection=connection,
            app_key=connection.app_key,
            socket_id=connection.socket_id,
        )

    def on_data(self, connection, data):
        netius.servers.WSServer.on_data(self, connection, data)

        # verifies that the data that remains buffered, waiting for the
        # completion of the handshake or of a frame, is within the limit
        # closing the connection otherwise (avoids memory exhaustion)
        cls = self.__class__
        if connection.handshake:
            limit = self.max_message + cls.WS_HEADER_SIZE if self.max_message else 0
        else:
            limit = self.max_handshake
        if limit and connection.buffer_s > limit:
            self.debug("Buffer limit reached for '%s'" % connection.socket_id)
            connection.close()

    def on_exception(self, exception, connection):
        # the errors of the clients (eg: a handshake with no valid app key)
        # are expected ones, logged at the debug level (with no stack) as
        # the connection is closed, as a misconfigured client that keeps
        # retrying would otherwise flood the logs with warnings
        if isinstance(exception, ClientError):
            self.on_expected(exception, connection)
            return
        netius.servers.WSServer.on_exception(self, exception, connection)

    def build_connection(self, socket, address, ssl=False):
        return PushiConnection(self, socket, address, ssl=ssl)

    def on_handshake(self, connection):
        netius.servers.WSServer.on_handshake(self, connection)

        # verifies that the handshake request is within its limit, as the
        # limit of the buffered data only covers an incomplete handshake
        # (the request may be completed by a read that exceeds the limit)
        if self.max_handshake and connection.handshake_s > self.max_handshake:
            self.debug("Handshake limit reached for '%s'" % connection.socket_id)
            connection.close()
            return

        connection.load_app()

        # verifies that the app is not over its limit of connections, in
        # case it is the app key is unset (connection is not accounted for
        # the app) before sending the error, as sending it may close the
        # connection (releasing it), and the connection is then closed
        app_count = self.app_key_count.get(connection.app_key, 0)
        if self.max_connections_app and app_count >= self.max_connections_app:
            self.debug("Connection limit reached for '%s'" % connection.app_key)
            connection.app_key = None
            connection.send_error("Connection limit reached for the app")
            connection.close(flush=True)
            return
        self.app_key_count[connection.app_key] = app_count + 1

        json_d = dict(
            event="pusher:connection_established",
            data=json.dumps(dict(socket_id=connection.socket_id)),
        )
        connection.send_pushi(json_d)

    def on_data_ws(self, connection, data):
        netius.servers.WSServer.on_data_ws(self, connection, data)

        cls = self.__class__

        if not data:
            return
        if data == cls.WS_CLOSE_FRAME:
            return

        # in case the connection has not been accepted for an app (eg: it's
        # being closed by the app limit) the message is ignored
        if not connection.app_key:
            return

        # verifies that the message is within the size limit, dropping
        # it otherwise (with an error) before any parsing
        if self.max_message and len(data) > self.max_message:
            connection.send_error("Message size limit exceeded")
            return

        # decodes the message as JSON, closing the connection in case it's
        # not possible (eg: close frame with another code) without raising,
        # as the stack trace of the error would be formatted for every one
        try:
            data = data.decode("utf-8")
            json_d = json.loads(data)
        except Exception:
            self.debug("Invalid message received for '%s'" % connection.socket_id)
            connection.close()
            return

        # verifies that the message is an object with a valid event name,
        # sending an error otherwise, as the event is used for dispatching
        event = json_d.get("event", None) if isinstance(json_d, dict) else None
        if not event or not netius.legacy.is_string(event):
            connection.send_error("Invalid or missing event")
            return
        if self.max_name and len(event) > self.max_name:
            connection.send_error("Event name length limit exceeded")
            return

        # verifies that the connection is not over the rate limit, dropping
        # the message otherwise, notice that the (un)subscription messages
        # are not accounted (bounded by the channel limit) and that the error
        # is only sent for the first message dropped in the window
        is_subscription = event in ("pusher:subscribe", "pusher:unsubscribe")
        if not is_subscription and not connection.check_rate_limit():
            if connection.rate_count == self.rate_limit + 1:
                connection.send_error(
                    "Message rate limit exceeded", channel=json_d.get("channel", None)
                )
            return

        # verifies if the event name is ASCII, as only those are dispatched
        # to a handler method (non ASCII attribute names fail in Python 2)
        is_ascii = all(ord(value) < 128 for value in event)

        event = event.replace(":", "_")

        method_name = "handle_" + event
        has_method = is_ascii and hasattr(self, method_name)
        if has_method:
            method = getattr(self, method_name)
        else:
            method = self.handle_event

        # runs the handler, answering the operations refused by the state
        # (eg: invalid signature or presence data) with an error instead
        # of dropping the connection, which would make clients reconnect
        # and retry the same operation (in a loop)
        try:
            method(connection, json_d)
        except RuntimeError as exception:
            data = json_d.get("data", None)
            channel = data.get("channel", None) if isinstance(data, dict) else None
            channel = json_d.get("channel", channel)
            connection.send_error(str(exception), channel=channel)

    def handle_pusher_subscribe(self, connection, json_d):
        data = json_d.get("data", {})
        channel = data.get("channel", None) if isinstance(data, dict) else None
        if not self.validate_channel(connection, channel):
            return
        auth = data.get("auth", None)
        channel_data = data.get("channel_data", None)

        # verifies that the name of the channel is within the length limit,
        # only enforced on subscription as the remaining operations require
        # an existing subscription (eg: generated peer channels may be longer)
        if self.max_name and len(channel) > self.max_name:
            connection.send_error("Channel name length limit exceeded", channel=channel)
            return

        # verifies that the connection is not over the limit of channels that
        # it may subscribe by itself, notice that subscribing a channel that
        # is already subscribed does not count as a new channel
        is_new = not channel in connection.channels
        if is_new and self.max_channels:
            if len(connection.channels) >= self.max_channels:
                connection.send_error("Channel limit exceeded", channel=channel)
                return

        self.trigger(
            "subscribe",
            connection=connection,
            app_key=connection.app_key,
            socket_id=connection.socket_id,
            channel=channel,
            auth=auth,
            channel_data=channel_data,
        )

        if is_new:
            connection.channels.append(channel)

        if not self.state:
            return

        data = self.state.get_channel(connection.app_key, channel)
        json_d = dict(
            event="pusher_internal:subscription_succeeded",
            data=json.dumps(data),
            channel=channel,
        )
        connection.send_pushi(json_d)

    def handle_pusher_unsubscribe(self, connection, json_d):
        data = json_d.get("data", {})
        channel = data.get("channel", None) if isinstance(data, dict) else None
        if not self.validate_channel(connection, channel):
            return

        # unsubscribes the channel, releasing it from the channels subscribed
        # by the connection even when refused, as the channel may have been
        # left already (eg: through the alias of a personal channel)
        try:
            self.trigger(
                "unsubscribe",
                connection=connection,
                app_key=connection.app_key,
                socket_id=connection.socket_id,
                channel=channel,
            )
        finally:
            if channel in connection.channels:
                connection.channels.remove(channel)

        if not self.state:
            return

        data = self.state.get_channel(connection.app_key, channel)
        json_d = dict(
            event="pusher_internal:unsubscription_succeeded",
            data=json.dumps(data),
            channel=channel,
        )
        connection.send_pushi(json_d)

    def handle_pusher_latest(self, connection, json_d):
        data = json_d.get("data", {})
        channel = data.get("channel", None) if isinstance(data, dict) else None
        if not self.validate_channel(connection, channel):
            return
        skip = data.get("skip", 0)
        count = data.get("count", 10)

        self.trigger(
            "validate",
            connection=connection,
            app_key=connection.app_key,
            socket_id=connection.socket_id,
            channel=channel,
        )

        if not self.state:
            return

        data = self.state.get_channel(
            connection.app_key, channel, skip=skip, count=count, limit=False
        )
        json_d = dict(
            event="pusher_internal:latest", data=json.dumps(data), channel=channel
        )
        connection.send_pushi(json_d)

    def handle_event(self, connection, json_d):
        channel = json_d.get("channel", None)
        if not self.validate_channel(connection, channel):
            return
        if not "data" in json_d:
            connection.send_error("Missing data", channel=channel)
            return

        data = json_d["data"]
        event = json_d["event"]
        echo = json_d.get("echo", False)
        persist = json_d.get("persist", True)

        if not self.state:
            return

        app_id = self.state.app_key_to_app_id(connection.app_key)
        self.state.trigger(
            app_id,
            event,
            data,
            channels=(channel,),
            echo=echo,
            persist=persist,
            owner_id=connection.socket_id,
        )

    def validate_channel(self, connection, channel):
        """
        Verifies that the provided channel name is valid, being
        a non empty string, sending an error to the connection
        in case it's not.

        :type connection: PushiConnection
        :param connection: The connection that provided the channel
        name and that is going to be notified in case of error.
        :type channel: String
        :param channel: The name of the channel to be validated.
        :rtype: bool
        :return: If the channel name is valid.
        """

        if not channel or not netius.legacy.is_string(channel):
            connection.send_error("Invalid or missing channel")
            return False
        return True

    def send_socket(self, socket_id, json_d):
        connection = self.sockets[socket_id]
        connection.send_pushi(json_d)

    def _release(self, counts, key):
        count = counts.get(key, 0) - 1
        if count > 0:
            counts[key] = count
        elif key in counts:
            del counts[key]


if __name__ == "__main__":
    server = PushiServer()
    server.serve()
else:
    __path__ = []
