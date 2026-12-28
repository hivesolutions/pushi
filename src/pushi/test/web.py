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

from pushi.base import web


def mock_response(mock_loop, mock_protocol, deliver=True, error=None):
    """
    Wires the mocked HTTP client objects so that running the loop either
    delivers a response message or leaves the request without a response.
    """

    callbacks = {}

    def bind(name, callback, oneshot=False):
        callbacks[name] = callback

    mock_protocol.bind.side_effect = bind

    def run_forever():
        if deliver:
            callback = callbacks.get("message")
            if callback:
                callback(mock_protocol, mock.MagicMock(), mock.MagicMock())
        elif error:
            for call in mock_loop.bind.call_args_list:
                if call[0][0] == "error":
                    call[0][1](mock_loop, mock.MagicMock(), error)

    mock_loop.run_forever.side_effect = run_forever


class WebHandlerTest(unittest.TestCase):
    """
    Unit tests for the WebHandler class.

    Tests the Web (Hook) handler functionality including subscription
    resolution and direct URL sending with configurable HTTP methods.
    """

    def setUp(self):
        """
        Sets up test fixtures before each test method.
        """

        # creates a mock owner with required attributes
        self.mock_owner = mock.MagicMock()
        self.mock_owner.app = mock.MagicMock()
        self.mock_owner.app.logger = mock.MagicMock()

        # creates the handler instance
        self.handler = web.WebHandler(self.mock_owner)

    def test_init(self):
        """
        Tests that the handler initializes correctly with proper attributes.
        """

        self.assertEqual(self.handler.name, "web")
        self.assertEqual(self.handler.owner, self.mock_owner)
        self.assertIsInstance(self.handler.subs, dict)
        self.assertEqual(len(self.handler.subs), 0)

    def test_send_resolves_urls(self):
        """
        Tests send method resolves subscriptions and delegates to send_to_urls.
        """

        # mocks the app and the resolved channels for the event
        mock_app = mock.MagicMock()
        mock_app.key = "appkey123"
        self.mock_owner.get_app.return_value = mock_app
        self.mock_owner.get_channels.return_value = []

        # registers a URL for the event and replaces the direct send method
        self.handler.subs = {"app123": {"notifications": ["https://example.com/hook"]}}
        self.handler.send_to_urls = mock.MagicMock()

        self.handler.send("app123", "notifications", {"data": "test"})

        # verifies the resolved URLs were delegated to send_to_urls
        call_args = self.handler.send_to_urls.call_args
        self.assertEqual(call_args[0][0], set(["https://example.com/hook"]))

    def test_send_to_urls_empty(self):
        """
        Tests send_to_urls returns success with no URLs to notify.
        """

        result = self.handler.send_to_urls([], {"event": "ping"})

        self.assertEqual(result["success"], True)
        self.assertEqual(result["urls"], [])

    def test_send_to_urls_post(self):
        """
        Tests send_to_urls dispatches a POST request to the target URL.
        """

        # patches the HTTP client so that no real connection is made
        with mock.patch("netius.clients.HTTPClient") as mock_client:
            mock_loop = mock.MagicMock()
            mock_protocol = mock.MagicMock()
            mock_client.post_s.return_value = (mock_loop, mock_protocol)
            mock_response(mock_loop, mock_protocol)

            result = self.handler.send_to_urls(
                "https://example.com/hook", {"event": "ping"}, invalid={}
            )

            # verifies the POST request was dispatched and the URL collected
            self.assertEqual(result["success"], True)
            self.assertEqual(result["urls"], ["https://example.com/hook"])
            self.assertEqual(result["method"], "POST")
            mock_client.post_s.assert_called_once()

    def test_send_to_urls_get(self):
        """
        Tests send_to_urls dispatches a GET request when requested.
        """

        # patches the HTTP client so that no real connection is made
        with mock.patch("netius.clients.HTTPClient") as mock_client:
            mock_loop = mock.MagicMock()
            mock_protocol = mock.MagicMock()
            mock_client.get_s.return_value = (mock_loop, mock_protocol)
            mock_response(mock_loop, mock_protocol)

            result = self.handler.send_to_urls(
                "https://example.com/hook",
                {"event": "ping"},
                method="GET",
                invalid={},
            )

            # verifies the GET request was dispatched and the URL collected
            self.assertEqual(result["success"], True)
            self.assertEqual(result["urls"], ["https://example.com/hook"])
            mock_client.get_s.assert_called_once()

    def test_send_to_urls_unknown_method(self):
        """
        Tests send_to_urls skips URLs with an unsupported HTTP method.
        """

        result = self.handler.send_to_urls(
            "https://example.com/hook", {"event": "ping"}, method="PATCH", invalid={}
        )

        # verifies no URL was sent as the method is not supported
        self.assertEqual(result["success"], True)
        self.assertEqual(result["urls"], [])

    def test_send_to_urls_custom_headers(self):
        """
        Tests send_to_urls merges custom headers with the default ones.
        """

        # patches the HTTP client so that no real connection is made
        with mock.patch("netius.clients.HTTPClient") as mock_client:
            mock_loop = mock.MagicMock()
            mock_protocol = mock.MagicMock()
            mock_client.post_s.return_value = (mock_loop, mock_protocol)
            mock_response(mock_loop, mock_protocol)

            self.handler.send_to_urls(
                "https://example.com/hook",
                {"event": "ping"},
                headers={"x-token": "secret"},
                invalid={},
            )

            # verifies the custom header was merged with the content type
            call_args = mock_client.post_s.call_args
            request_headers = call_args[1]["headers"]
            self.assertEqual(request_headers["x-token"], "secret")
            self.assertEqual(request_headers["content-type"], "application/json")

    def test_send_to_urls_ssl_verify_default(self):
        """
        Tests send_to_urls verifies the webhook endpoint SSL certificate
        by default, as the request is sent without changing the setting.
        """

        # patches the HTTP client so that no real connection is made
        with mock.patch("netius.clients.HTTPClient") as mock_client:
            mock_loop = mock.MagicMock()
            mock_protocol = mock.MagicMock()
            mock_client.post_s.return_value = (mock_loop, mock_protocol)
            mock_response(mock_loop, mock_protocol)

            result = self.handler.send_to_urls(
                "https://example.com/hook", {"event": "ping"}, invalid={}
            )

            # verifies the certificate verification is enabled by default
            self.assertEqual(result["success"], True)
            call_args = mock_client.post_s.call_args
            self.assertEqual(call_args[1]["ssl_verify"], True)

    def test_send_to_urls_ssl_verify_disabled(self):
        """
        Tests send_to_urls disables the webhook endpoint SSL certificate
        verification when the setting is explicitly turned off.
        """

        # patches the HTTP client so that no real connection is made
        with mock.patch("netius.clients.HTTPClient") as mock_client:
            mock_loop = mock.MagicMock()
            mock_protocol = mock.MagicMock()
            mock_client.post_s.return_value = (mock_loop, mock_protocol)
            mock_response(mock_loop, mock_protocol)

            def conf_side_effect(name, default=None, cast=None):
                if name == "WEB_SSL_VERIFY":
                    return False
                if name == "WEB_TIMEOUT":
                    return web.TIMEOUT
                return default

            with mock.patch("appier.conf", side_effect=conf_side_effect):
                result = self.handler.send_to_urls(
                    "https://example.com/hook", {"event": "ping"}, invalid={}
                )

            # verifies the certificate verification was disabled as requested
            self.assertEqual(result["success"], True)
            call_args = mock_client.post_s.call_args
            self.assertEqual(call_args[1]["ssl_verify"], False)

    def test_send_to_urls_logs_failed_request(self):
        """
        Tests send_to_urls reports and logs a failed request, such as one
        refused because of an invalid or self signed TLS certificate.
        """

        # patches the HTTP client so that no real connection is made
        with mock.patch("netius.clients.HTTPClient") as mock_client:
            mock_loop = mock.MagicMock()
            mock_protocol = mock.MagicMock()
            mock_client.post_s.return_value = (mock_loop, mock_protocol)
            mock_response(
                mock_loop,
                mock_protocol,
                deliver=False,
                error=Exception("certificate verify failed"),
            )

            invalid = {}
            result = self.handler.send_to_urls(
                "https://bad.example.com/hook", {"event": "ping"}, invalid=invalid
            )

            # verifies the failure is reported, logged and not marked as sent
            self.assertEqual(result["success"], False)
            self.assertEqual(result["urls"], [])
            self.assertEqual(result["failed"], ["https://bad.example.com/hook"])
            self.assertEqual(invalid, {})
            self.handler.logger.warning.assert_called_once()
            message = self.handler.logger.warning.call_args[0][0]
            self.assertIn("https://bad.example.com/hook", message)
            self.assertIn("certificate verify failed", message)
            mock_loop.unbind.assert_called_once()

    def test_send_to_urls_logs_missing_response(self):
        """
        Tests send_to_urls reports and logs a request that ends without a
        response, for example because the connection timed out or was closed.
        """

        # patches the HTTP client so that no real connection is made
        with mock.patch("netius.clients.HTTPClient") as mock_client:
            mock_loop = mock.MagicMock()
            mock_protocol = mock.MagicMock()
            mock_client.post_s.return_value = (mock_loop, mock_protocol)
            mock_response(mock_loop, mock_protocol, deliver=False)

            result = self.handler.send_to_urls(
                "https://bad.example.com/hook", {"event": "ping"}, invalid={}
            )

            # verifies the failure is reported and logged with a reason
            self.assertEqual(result["success"], False)
            self.assertEqual(result["failed"], ["https://bad.example.com/hook"])
            self.handler.logger.warning.assert_called_once()
            message = self.handler.logger.warning.call_args[0][0]
            self.assertIn("no response received", message)

    def test_send_to_urls_ssl_verify_all_methods(self):
        """
        Tests send_to_urls forwards the certificate verification setting
        to the HTTP client for every supported HTTP method.
        """

        for method, method_name in (
            ("GET", "get_s"),
            ("POST", "post_s"),
            ("PUT", "put_s"),
            ("DELETE", "delete_s"),
        ):
            with self.subTest(method=method):
                # patches the HTTP client so that no real connection is made
                with mock.patch("netius.clients.HTTPClient") as mock_client:
                    mock_loop = mock.MagicMock()
                    mock_protocol = mock.MagicMock()
                    getattr(mock_client, method_name).return_value = (
                        mock_loop,
                        mock_protocol,
                    )
                    mock_response(mock_loop, mock_protocol)

                    result = self.handler.send_to_urls(
                        "https://example.com/hook",
                        {"event": "ping"},
                        method=method,
                        invalid={},
                    )

                    # verifies the certificate verification is enabled
                    self.assertEqual(result["success"], True)
                    call_args = getattr(mock_client, method_name).call_args
                    self.assertEqual(call_args[1]["ssl_verify"], True)

    def test_send_to_urls_raises_client_error(self):
        """
        Tests send_to_urls propagates a synchronous error raised while
        creating the HTTP request.
        """

        # patches the HTTP client so that request creation fails
        with mock.patch("netius.clients.HTTPClient") as mock_client:
            mock_client.post_s.side_effect = Exception("request creation failed")

            # verifies the error propagates instead of being silently accepted
            self.assertRaises(
                Exception,
                lambda: self.handler.send_to_urls(
                    "https://bad.example.com/hook", {"event": "ping"}, invalid={}
                ),
            )

    def test_send_to_urls_timeout(self):
        """
        Tests send_to_urls schedules the closing of each request once the
        deadline is reached, using the configured timeout when defined.
        """

        # patches the HTTP client so that no real connection is made
        with mock.patch("netius.clients.HTTPClient") as mock_client:
            mock_loop = mock.MagicMock()
            mock_protocol = mock.MagicMock()
            mock_client.post_s.return_value = (mock_loop, mock_protocol)
            mock_response(mock_loop, mock_protocol)

            self.handler.send_to_urls(
                "https://example.com/hook", {"event": "ping"}, invalid={}
            )

            # verifies the closing was scheduled with the default timeout
            # before the loop was run (so that it's able to stop it)
            mock_protocol.delay.assert_called_once_with(
                mock_protocol.close, timeout=web.TIMEOUT
            )
            mock_loop.run_forever.assert_called_once_with()

            # verifies that the timeout is read from configuration
            mock_protocol.delay.reset_mock()
            with mock.patch("appier.conf", return_value=3) as mock_conf:
                self.handler.send_to_urls(
                    "https://example.com/other", {"event": "ping"}, invalid={}
                )
            mock_conf.assert_any_call("WEB_TIMEOUT", web.TIMEOUT, cast=int)
            mock_protocol.delay.assert_called_once_with(mock_protocol.close, timeout=3)

    def test_send_to_urls_timeout_disabled(self):
        """
        Tests send_to_urls schedules no deadline when the timeout is
        disabled (zero value), still sending the request.
        """

        # patches the HTTP client so that no real connection is made
        with mock.patch("netius.clients.HTTPClient") as mock_client:
            mock_loop = mock.MagicMock()
            mock_protocol = mock.MagicMock()
            mock_client.post_s.return_value = (mock_loop, mock_protocol)
            mock_response(mock_loop, mock_protocol)

            with mock.patch("appier.conf", return_value=0):
                result = self.handler.send_to_urls(
                    "https://example.com/hook", {"event": "ping"}, invalid={}
                )

            # verifies the request was sent without any deadline
            self.assertEqual(mock_protocol.delay.called, False)
            mock_loop.run_forever.assert_called_once_with()
            self.assertEqual(result["urls"], ["https://example.com/hook"])


if __name__ == "__main__":
    unittest.main()
