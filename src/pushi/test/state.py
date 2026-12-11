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

import hmac
import hashlib
import unittest

try:
    from unittest import mock
except ImportError:
    import mock

from pushi.base import state


class StateTest(unittest.TestCase):
    """
    Unit tests for the State class.

    Tests the cleanup of the socket state on disconnect, the validation
    of the channel data on subscription and the verification of the
    channel signatures.
    """

    def setUp(self):
        """
        Sets up test fixtures before each test method.
        """

        # creates the state with a mock app (for logging) and registers
        # the state of an app so that no data source access is required
        self.state = state.State()
        self.state.app = mock.MagicMock()
        self.app_state = state.AppState("app_id", "app_key")
        self.state.app_id_state["app_id"] = self.app_state
        self.state.app_key_state["app_key"] = self.app_state

        # creates the mock connection to be used in the subscriptions
        self.connection = mock.MagicMock()
        self.connection.socket_id = "socket"

    def test_disconnect(self):
        """
        Tests that disconnecting a socket unsubscribes it from all of
        its channels and removes its state.
        """

        self._subscribe("global")
        self._subscribe("presence-room", channel_data=dict(user_id="user"))

        self.state.disconnect(self.connection, "app_key", "socket")

        self.assertNotIn("socket", self.app_state.socket_channels)
        self.assertNotIn("global", self.app_state.channel_sockets)
        self.assertNotIn("presence-room", self.app_state.channel_sockets)
        self.assertNotIn("presence-room", self.app_state.channel_info)

    def test_disconnect_error(self):
        """
        Tests that a failure unsubscribing a channel on disconnect is logged,
        removing the socket from the failed channel (so that no message is
        sent to it) and from the remaining channels (otherwise leaking it in
        the state).
        """

        self._subscribe("presence-first", channel_data=dict(user_id="user"))
        self._subscribe("second")

        # makes the unsubscription of the first channel fail while running
        # the proper unsubscription for the remaining ones
        unsubscribe = self.state.unsubscribe

        def _unsubscribe(connection, app_key, socket_id, channel):
            if channel == "presence-first":
                raise RuntimeError("Unsubscribe failure")
            unsubscribe(connection, app_key, socket_id, channel)

        with mock.patch.object(self.state, "unsubscribe", side_effect=_unsubscribe):
            self.state.disconnect(self.connection, "app_key", "socket")

        self.assertNotIn("socket", self.app_state.socket_channels)
        self.assertNotIn("presence-first", self.app_state.channel_sockets)
        self.assertNotIn("second", self.app_state.channel_sockets)
        self.assertEqual(self.app_state.channel_socket_data, {})
        self.assertEqual(self.state.app.logger.warning.call_count, 1)
        self.assertIn(
            "Unsubscribe failure", self.state.app.logger.warning.call_args[0][0]
        )

    def test_disconnect_error_presence(self):
        """
        Tests that a failure unsubscribing a presence channel on disconnect
        removes the connection from the members of the channel, keeping the
        user while it has other connections.
        """

        connections = dict()
        for socket_id, user_id in (("alice", "alice"), ("bob", "bob"), ("bob2", "bob")):
            connection = mock.MagicMock()
            connection.socket_id = socket_id
            self.state.subscribe(
                connection,
                "app_key",
                socket_id,
                "presence-room",
                channel_data=dict(user_id=user_id),
                force=True,
            )
            connections[socket_id] = connection

        info = self.app_state.channel_info["presence-room"]
        with mock.patch.object(
            self.state, "unsubscribe", side_effect=RuntimeError("Unsubscribe failure")
        ):
            self.state.disconnect(connections["alice"], "app_key", "alice")
            self.assertEqual(sorted(info["members"].keys()), ["bob"])
            self.assertEqual(info["user_count"], 1)

            self.state.disconnect(connections["bob"], "app_key", "bob")
            self.assertEqual(sorted(info["members"].keys()), ["bob"])
            self.assertEqual(info["users"]["bob"], [connections["bob2"]])
            self.assertEqual(info["conns"], [connections["bob2"]])
            self.assertEqual(info["user_count"], 1)

            self.state.disconnect(connections["bob2"], "app_key", "bob2")

        self.assertNotIn("presence-room", self.app_state.channel_info)
        self.assertNotIn("presence-room", self.app_state.channel_sockets)
        self.assertEqual(self.app_state.channel_socket_data, {})

    def test_disconnect_peer(self):
        """
        Tests that disconnecting a socket subscribed to a channel with the
        peer prefix, but not a generated peer channel, cleans it up as any
        other channel (no failure on the eligibility verification).
        """

        self._subscribe("peer-room")

        self.state.disconnect(self.connection, "app_key", "socket")

        self.assertNotIn("socket", self.app_state.socket_channels)
        self.assertNotIn("peer-room", self.app_state.channel_sockets)
        self.assertEqual(self.state.app.logger.warning.called, False)

    def test_disconnect_peer_users(self):
        """
        Tests that disconnecting a socket of a presence channel with the peer
        flag cleans up its presence and peer channels with no failure (the peer
        channels being left together with the presence one).
        """

        connections = self._subscribe_peers()

        self.state.disconnect(connections["second"], "app_key", "second")

        channels = self.app_state.socket_channels
        self.assertNotIn("second", channels)
        self.assertEqual(
            sorted(channels["first"]), ["peer-room:1&carol", "presence-room"]
        )
        self.assertEqual(
            sorted(channels["third"]), ["peer-room:1&carol", "presence-room"]
        )
        self.assertEqual(self.state.app.logger.warning.called, False)

    def test_disconnect_no_app(self):
        """
        Tests that disconnecting a socket without app or socket identifier
        (not established) does nothing.
        """

        self._subscribe("global")

        self.state.disconnect(self.connection, None, "socket")
        self.state.disconnect(self.connection, "app_key", None)

        self.assertEqual(self.app_state.socket_channels["socket"], ["global"])

    def test_subscribe_channel_data(self):
        """
        Tests that a presence subscription with valid channel data (string
        or numeric user id) registers the user as a member of the channel,
        identified by the user id as text.
        """

        self._subscribe("presence-room", channel_data=dict(user_id="user"))
        self._subscribe(
            "presence-other", socket_id="other", channel_data=dict(user_id=1)
        )

        info = self.app_state.channel_info
        self.assertEqual(
            info["presence-room"]["members"], dict(user=dict(user_id="user"))
        )
        self.assertEqual(info["presence-other"]["members"], {"1": dict(user_id=1)})

    def test_subscribe_channel_data_invalid(self):
        """
        Tests that a presence subscription with invalid channel data fails
        before any change is made to the state, which would otherwise leave
        the socket partially subscribed (and break its disconnect).
        """

        for channel_data in (
            "user",
            [1, 2],
            dict(name="user"),
            dict(user_id=None),
            dict(user_id=[1]),
            dict(user_id=dict(id=1)),
        ):
            self.assertRaises(
                RuntimeError,
                self._subscribe,
                "presence-room",
                channel_data=channel_data,
            )

        self.assertEqual(self.app_state.socket_channels, {})
        self.assertEqual(self.app_state.channel_sockets, {})
        self.assertEqual(self.app_state.channel_info, {})

        # verifies that the socket is able to subscribe the channel once
        # proper channel data is provided (no stale state remains)
        self._subscribe("presence-room", channel_data=dict(user_id="user"))
        self.assertEqual(self.app_state.socket_channels["socket"], ["presence-room"])

    def test_subscribe_channel_data_public(self):
        """
        Tests that the channel data of a non presence channel is ignored,
        even if it's not valid channel data.
        """

        self._subscribe("global", channel_data="invalid")

        self.assertEqual(self.app_state.socket_channels["socket"], ["global"])
        self.assertEqual(self.app_state.channel_socket_data, {})

    def test_unsubscribe(self):
        """
        Tests that unsubscribing removes the socket from the channel and
        removes the channel once no socket remains subscribed to it.
        """

        self._subscribe("global")
        self._subscribe("global", socket_id="other")

        self.state.unsubscribe(self.connection, "app_key", "socket", "global")
        self.assertEqual(self.app_state.channel_sockets["global"], ["other"])

        self.state.unsubscribe(self.connection, "app_key", "other", "global")
        self.assertNotIn("global", self.app_state.channel_sockets)
        self.assertEqual(self.app_state.socket_channels["socket"], [])

    def test_unsubscribe_peer_all(self):
        """
        Tests that unsubscribing a (numeric) user from all of its peer
        channels of a presence channel keeps its presence subscription
        and the peer channels of the remaining users.
        """

        connections = self._subscribe_peers()

        self.state.unsubscribe_peer_all(
            "app_key", connections["first"], "presence-room"
        )

        channels = self.app_state.socket_channels
        self.assertEqual(channels["first"], ["presence-room"])
        self.assertIn("peer-room:2&carol", channels["second"])
        self.assertIn("peer-room:2&carol", channels["third"])

    def test_subscribe_peer(self):
        """
        Tests that the presence subscriptions with the peer flag subscribe
        the peer channels of the users, including numeric and mixed (string
        and numeric) user ids, used as text in the name of the channel.
        """

        self._subscribe_peers()

        channels = self.app_state.socket_channels
        self.assertEqual(
            sorted(channels["first"]),
            ["peer-room:1&2", "peer-room:1&carol", "presence-room"],
        )
        self.assertEqual(
            sorted(channels["second"]),
            ["peer-room:1&2", "peer-room:2&carol", "presence-room"],
        )
        self.assertEqual(
            sorted(channels["third"]),
            ["peer-room:1&carol", "peer-room:2&carol", "presence-room"],
        )

    def test_unsubscribe_peer(self):
        """
        Tests that a (numeric) user leaving a presence channel with the peer
        flag leaves its peer channels and unsubscribes the remaining users
        from their peer channels with it.
        """

        connections = self._subscribe_peers()

        self.state.unsubscribe(
            connections["second"], "app_key", "second", "presence-room"
        )

        channels = self.app_state.socket_channels
        self.assertEqual(channels["second"], [])
        self.assertEqual(
            sorted(channels["first"]), ["peer-room:1&carol", "presence-room"]
        )
        self.assertEqual(
            sorted(channels["third"]), ["peer-room:1&carol", "presence-room"]
        )

    def test_unsubscribe_peer_identity(self):
        """
        Tests that the same user identified by a number and by text (eg: by
        different clients) is a single member, the peer channels with it being
        kept while any of its connections remains subscribed (the departing
        connection leaving its own).
        """

        connections = self._subscribe_peers(
            (("number", 1), ("text", "1"), ("other", 2))
        )
        info = self.app_state.channel_info["presence-room"]
        self.assertEqual(sorted(info["members"].keys()), ["1", "2"])
        self.assertEqual(info["user_count"], 2)

        self.state.unsubscribe(
            connections["number"], "app_key", "number", "presence-room"
        )

        channels = self.app_state.socket_channels
        self.assertEqual(channels["number"], [])
        self.assertEqual(sorted(info["members"].keys()), ["1", "2"])
        self.assertIn("peer-room:1&2", channels["other"])
        self.assertIn("peer-room:1&2", channels["text"])

    def test_is_eligible(self):
        """
        Tests that a socket is eligible for the peer channels of the users
        of its presence channels, and that invalid peer channels are not.
        """

        self._subscribe("presence-room", channel_data=dict(user_id="user"))

        self.assertEqual(
            self.state.is_eligible("app_key", "socket", "peer-room:other&user"), True
        )
        self.assertEqual(
            self.state.is_eligible("app_key", "socket", "peer-room:other&another"),
            False,
        )
        self.assertEqual(
            self.state.is_eligible("app_key", "other", "peer-room:other&user"), False
        )
        self.assertEqual(
            self.state.is_eligible("app_key", "socket", "peer-room"), False
        )
        self.assertEqual(self.state.is_eligible("app_key", "socket", "global"), False)

        # verifies that numeric user ids are eligible for their peer channels,
        # as the ids are used as text in the name of the channel
        self._subscribe(
            "presence-other", socket_id="numeric", channel_data=dict(user_id=1)
        )
        self.assertEqual(
            self.state.is_eligible("app_key", "numeric", "peer-other:1&2"), True
        )

    def test_verify(self):
        """
        Tests that a valid signature for the socket and channel is accepted.
        """

        self.state.get_app = mock.MagicMock(
            return_value=mock.MagicMock(secret="secret")
        )

        self.state.verify("app_key", "socket", "private-room", self._auth())

    def test_verify_invalid(self):
        """
        Tests that invalid signatures, including non string and non ASCII
        values, are refused with the same (signature) error.
        """

        self.state.get_app = mock.MagicMock(
            return_value=mock.MagicMock(secret="secret")
        )

        for auth in (
            None,
            "",
            "app_key:invalid",
            self._auth(channel="private-other"),
            self._auth()[:-1],
            self._auth() + "0",
            "app_key:é",
            "app_key:\ud800",
            123,
            dict(auth="value"),
        ):
            self.assertRaises(
                RuntimeError,
                self.state.verify,
                "app_key",
                "socket",
                "private-room",
                auth,
            )

    def _subscribe(self, channel, socket_id="socket", channel_data=None):
        self.state.subscribe(
            self.connection,
            "app_key",
            socket_id,
            channel,
            channel_data=channel_data,
            force=True,
        )

    def _subscribe_peers(self, users=(("first", 1), ("second", 2), ("third", "carol"))):
        connections = dict()
        for socket_id, user_id in users:
            connection = mock.MagicMock()
            connection.socket_id = socket_id
            self.state.subscribe(
                connection,
                "app_key",
                socket_id,
                "presence-room",
                channel_data=dict(user_id=user_id, peer=True),
                force=True,
            )
            connections[socket_id] = connection
        return connections

    def _auth(self, socket_id="socket", channel="private-room"):
        string = ("%s:%s" % (socket_id, channel)).encode("utf-8")
        digest = hmac.new(b"secret", string, hashlib.sha256).hexdigest()
        return "app_key:%s" % digest


if __name__ == "__main__":
    unittest.main()
