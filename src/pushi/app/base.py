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

import appier
import appier_extras

import pushi


class PushiApp(appier.APIApp):
    def __init__(self, state=None, *args, **kwargs):
        appier.APIApp.__init__(
            self, name="pushi", parts=(appier_extras.AdminPart,), *args, **kwargs
        )
        self.state = state

    def info_dict(self):
        info = appier.APIApp.info_dict(self)
        if not self.state:
            return info
        server = self.state.server
        info["service"] = server.info_dict()
        return info

    def auth(self, app_id=None, app_key=None, app_secret=None, **kwargs):
        # verifies that the complete set of credentials has been provided
        # and that they match an existing app, refusing the login with an
        # authentication error (403) otherwise, instead of a server error
        if not app_id or not app_key or not app_secret:
            raise appier.SecurityError(message="Invalid credentials provided", code=403)
        app = pushi.App.get(ident=app_id, key=app_key, secret=app_secret, raise_e=False)
        if not app:
            raise appier.SecurityError(message="Invalid credentials provided", code=403)

    def on_login(self, sid, secret, app_id, app_key, app_secret, **kwargs):
        appier.APIApp.on_login(self, sid, secret, **kwargs)
        self.session["app_id"] = app_id
        self.session["app_key"] = app_key
        self.session["app_secret"] = app_secret

    def on_logout(self):
        appier.APIApp.on_logout(self)
        if not self.session:
            return
        if "app_id" in self.session:
            del self.session["app_id"]
        if "app_key" in self.session:
            del self.session["app_key"]
        if "app_secret" in self.session:
            del self.session["app_secret"]

    def _version(self):
        return "0.7.1"

    def _description(self):
        return "Pushi"

    def _observations(self):
        return (
            "Simple yet powerful infra-structure for handling of WebSocket connections"
        )


if __name__ == "__main__":
    app = PushiApp()
    app.serve()
else:
    __path__ = []
