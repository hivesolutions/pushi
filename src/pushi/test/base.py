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

import appier

import pushi

try:
    from unittest import mock
except ImportError:
    import mock


class BaseTest(unittest.TestCase):

    def test_basic(self):
        self.assertEqual(1 + 1, 2)


class PushiAppTest(unittest.TestCase):
    """
    Unit tests for the PushiApp class.

    Tests that the login of an app is refused with an authentication
    error, never a server one, when its credentials are missing or
    don't match any app.
    """

    def setUp(self):
        """
        Sets up test fixtures before each test method.
        """

        # retrieves the authentication method as a plain function, so that
        # it may be called with a mock app (in both Python 2 and Python 3)
        self.mock_app = mock.MagicMock()
        self.auth = pushi.PushiApp.__dict__["auth"]

    def test_auth(self):
        """
        Tests that the credentials of an existing app are accepted.
        """

        with mock.patch("pushi.App") as mock_app:
            mock_app.get.return_value = mock.MagicMock()
            self.auth(self.mock_app, app_id="id", app_key="key", app_secret="secret")

        mock_app.get.assert_called_once_with(
            ident="id", key="key", secret="secret", raise_e=False
        )

    def test_auth_missing(self):
        """
        Tests that a login without (some of) the credentials is refused
        with an authentication error, without looking for the app.
        """

        for params in (
            dict(),
            dict(app_id="id", app_key="key"),
            dict(app_id="id", app_key="key", app_secret=""),
        ):
            with mock.patch("pushi.App") as mock_app:
                with self.assertRaises(appier.SecurityError) as context:
                    self.auth(self.mock_app, **params)

            self.assertEqual(context.exception.code, 403)
            self.assertEqual(mock_app.get.called, False)

    def test_auth_invalid(self):
        """
        Tests that credentials that don't match any app are refused with
        an authentication error.
        """

        with mock.patch("pushi.App") as mock_app:
            mock_app.get.return_value = None
            with self.assertRaises(appier.SecurityError) as context:
                self.auth(self.mock_app, app_id="id", app_key="key", app_secret="other")

        self.assertEqual(context.exception.code, 403)
        self.assertEqual(context.exception.message, "Invalid credentials provided")
