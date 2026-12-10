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

import pushi


class AppAPITest(unittest.TestCase):
    """
    Unit tests for the AppAPI class.

    Tests that the creation of apps is performed using an
    authenticated session, as required by the server.
    """

    def setUp(self):
        """
        Sets up test fixtures before each test method.
        """

        # creates the API client with an existing session token
        # so that no login request is performed
        self.api = pushi.API(
            app_id="app_id",
            app_key="app_key",
            app_secret="app_secret",
            base_url="http://localhost:8080/",
        )
        self.api.token = "token"

    def test_create_app(self):
        """
        Tests that the app creation sends the session token together
        with the name of the app to be created.
        """

        # patches the HTTP layer so that no real request is made
        with mock.patch("appier.http.post") as mock_post:
            mock_post.return_value = dict(name="pushi")
            result = self.api.create_app("pushi")

        call_args = mock_post.call_args
        self.assertEqual(call_args[0][0], "http://localhost:8080/apps")
        self.assertEqual(call_args[1]["params"]["sid"], "token")
        self.assertEqual(call_args[1]["data_j"], dict(name="pushi"))
        self.assertEqual(result, dict(name="pushi"))


if __name__ == "__main__":
    unittest.main()
