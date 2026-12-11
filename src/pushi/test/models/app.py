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
import appier_extras

import pushi


class AppTest(unittest.TestCase):
    """
    Unit tests for the App model.

    Tests that reloading an app is not scoped to the app of the
    current session, as an app created under the session of another
    app would not be found otherwise.
    """

    def test_reload(self):
        """
        Tests that the reload of an app queries it by identifier only,
        while the remaining queries remain scoped to the session's app.
        """

        app = pushi.App()
        app._id = "id"

        # patches the base query and the request so that the session is
        # the one of another app (eg: creation through the API client)
        with mock.patch.object(appier_extras.admin.Base, "get") as mock_get:
            with mock.patch("appier.get_request") as mock_request:
                mock_request.return_value.session = dict(app_id="other")
                result = app.reload()
                pushi.App.get(_id="id")

        self.assertEqual(result, mock_get.return_value)
        self.assertEqual(mock_get.call_args_list[0][1], dict(_id="id"))
        self.assertEqual(
            mock_get.call_args_list[1][1], dict(_id="id", instance="other")
        )

    def test_reload_new(self):
        """
        Tests that a new (not yet saved) app can't be reloaded.
        """

        app = pushi.App()

        with self.assertRaises(appier.OperationalError) as context:
            app.reload()

        self.assertEqual(context.exception.code, 412)


if __name__ == "__main__":
    unittest.main()
