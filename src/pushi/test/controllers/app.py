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

import appier

from pushi.app.controllers import app


class AppControllerTest(unittest.TestCase):
    """
    Unit tests for the AppController class.

    Tests that the creation of apps requires an authenticated
    session, as any other operation on the apps.
    """

    def setUp(self):
        """
        Sets up test fixtures before each test method.
        """

        # creates a mock owner (app) and the controller instance
        self.mock_owner = mock.MagicMock()
        self.controller = app.AppController(owner=self.mock_owner)

    def test_create(self):
        """
        Tests that an authenticated session is able to create an app.
        """

        request = self._request(dict(username="pushi", app_id="app_id"))

        # patches the app model so that no data source is required
        with mock.patch("pushi.App") as mock_app:
            mock_app.new.return_value.map.return_value = dict(name="pushi")
            result = self.controller.create(request=request)

        mock_app.new.return_value.save.assert_called_once_with()
        self.assertEqual(result, dict(name="pushi"))

    def test_create_unauthenticated(self):
        """
        Tests that an unauthenticated session is not able to create an app.
        """

        request = self._request(dict())

        # patches the app model so that it's possible to verify that
        # no app is created (nor saved) for the request
        with mock.patch("pushi.App") as mock_app:
            with self.assertRaises(appier.AppierException) as context:
                self.controller.create(request=request)

        self.assertEqual(context.exception.code, 403)
        self.assertEqual(mock_app.new.called, False)

    def _request(self, session):
        request = mock.MagicMock(spec=["session"])
        request.session = session
        return request


if __name__ == "__main__":
    unittest.main()
