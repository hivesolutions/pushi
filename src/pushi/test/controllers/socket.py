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

import unittest

try:
    from unittest import mock
except ImportError:
    import mock

from pushi.app.controllers import socket


class SocketControllerTest(unittest.TestCase):
    """
    Unit tests for the SocketController class.

    Tests that the sockets of an app are listed together with the
    channels they are subscribed to, using the iteration protocol of
    the dictionary that is available in both Python 2 and Python 3.
    """

    def setUp(self):
        """
        Sets up test fixtures before each test method.
        """

        # creates a mock owner (app) and the state that backs it
        self.mock_owner = mock.MagicMock()
        self.mock_state = mock.MagicMock()
        self.mock_state.socket_channels = dict()
        self.mock_owner.state.get_state.return_value = self.mock_state
        self.mock_owner.session = dict(app_id="app_id")

        # creates the controller instance
        self.controller = socket.SocketController(owner=self.mock_owner)

    def test_list(self):
        """
        Tests that the sockets and their channels are listed.
        """

        self.mock_state.socket_channels = dict(
            socket1=["channel1", "channel2"], socket2=["channel3"]
        )

        result = self.controller.list()

        self.assertEqual(
            result,
            dict(
                sockets=[
                    dict(socket_id="socket1", channel=["channel1", "channel2"]),
                    dict(socket_id="socket2", channel=["channel3"]),
                ]
            ),
        )

    def test_list_empty(self):
        """
        Tests that an app without sockets has an empty list.
        """

        result = self.controller.list()

        self.assertEqual(result, dict(sockets=[]))

    def test_list_app_id(self):
        """
        Tests that the sockets are read from the app of the session.
        """

        self.controller.list()

        self.mock_owner.state.get_state.assert_called_once_with(app_id="app_id")

    def test_list_no_app_id(self):
        """
        Tests that the sockets are read from the global state when
        the session has no app associated with it.
        """

        self.mock_owner.session = dict()

        self.controller.list()

        self.mock_owner.state.get_state.assert_called_once_with(app_id=None)

    def test_show(self):
        """
        Tests that the channels of a socket are returned.
        """

        self.mock_state.socket_channels = dict(socket1=["channel1", "channel2"])

        result = self.controller.show("socket1")

        self.assertEqual(result, dict(channels=["channel1", "channel2"]))

    def test_show_unknown(self):
        """
        Tests that an unknown socket has no channels.
        """

        result = self.controller.show("socket2")

        self.assertEqual(result, dict(channels=[]))
