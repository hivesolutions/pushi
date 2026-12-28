# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

*

### Changed

* Python 3.15 as the reference version of the code checks
* Releases built on Python 3.15
* Line endings of the files normalized to LF

### Fixed

* Web (Hook) requests verify the TLS certificate of the endpoint by default, disable it with `WEB_SSL_VERIFY` for endpoints with private certificates, and log failed requests instead of reporting them as sent - [#22](https://github.com/hivesolutions/pushi/issues/22)

## [0.7.2] - 2026-12-14

### Changed

* Jobs and steps of the continuous integration named and laid out as the ones of omni

### Fixed

* Connections refused for an error of the client, such as a missing app key, are no longer logged as warnings with their stack
* Branch names are no longer run as shell code when tagging the Docker images

## [0.7.1] - 2026-12-11

### Fixed

* Logging in with missing or invalid credentials is refused with an authentication error instead of a server error

## [0.7.0] - 2026-12-11

### Added

* Token based authentication for Apple push notifications, using a .p8 key instead of a yearly renewed certificate - [#17](https://github.com/hivesolutions/pushi/issues/17)
* Configurable limits for WebSocket connections, message size and rate, and subscribed channels, refusing the connections and messages that exceed them - [#20](https://github.com/hivesolutions/pushi/issues/20)

### Changed

* Image built on Python 3.15 (Alpine), up to date and about three times lighter
* Creating an app now requires authentication - [#20](https://github.com/hivesolutions/pushi/issues/20)
* Web (Hook) requests are closed once a deadline is reached, so a slow endpoint no longer holds up other notifications indefinitely - [#20](https://github.com/hivesolutions/pushi/issues/20)

### Fixed

* Apple push notifications are delivered again, through the current Apple push service instead of the retired one - [#17](https://github.com/hivesolutions/pushi/issues/17)
* Repeated direct Apple push notifications to the same device are no longer skipped
* WebSocket messages missing their event, channel or data, or refused (eg: with an invalid signature), are answered with an error instead of dropping the connection - [#20](https://github.com/hivesolutions/pushi/issues/20)
* Disconnected sockets are fully cleaned up even when leaving one of their channels fails - [#20](https://github.com/hivesolutions/pushi/issues/20)
* Private channel signatures are verified in constant time - [#20](https://github.com/hivesolutions/pushi/issues/20)
* Creating an app while authenticated as another app returns the new app instead of failing - [#20](https://github.com/hivesolutions/pushi/issues/20)
* Connections closed by the client no longer log a warning with a stack trace, handling about three times more connections per second - [#20](https://github.com/hivesolutions/pushi/issues/20)

## [0.6.10] - 2026-06-28

### Changed

* Prefer the structured data payload over the plain push one for Web Push so the client receives the complete notification structure

## [0.6.9] - 2026-06-28

### Fixed

* Store the browser authentication secret on Web Push subscription instead of the channel authentication token, fixing the message decryption on the client

## [0.6.8] - 2026-06-28

### Added

* Debug logging of the push service response (status, message location and body) for each Web Push delivery

## [0.6.7] - 2026-06-28

### Fixed

* Send Web Push messages with a non zero time to live so they are retained for offline clients instead of being discarded

## [0.6.6] - 2026-06-28

### Fixed

* Remove the expired Web Push subscriptions when delivery fails with a gone or not found response

## [0.6.5] - 2026-06-28

### Fixed

* Prune stale Web Push subscriptions sharing the browser key on re-subscription

## [0.6.4] - 2026-06-27

### Fixed

* Corrected the Web Push client VAPID public key endpoint path

## [0.6.3] - 2026-06-25

### Changed

* Updated the default API endpoint used by the client

## [0.6.2] - 2026-06-22

### Fixed

* Fixed the client library description shown on its package page

## [0.6.1] - 2026-06-22

### Fixed

* Restored publishing of the client library package on release

## [0.6.0] - 2026-06-22

### Added

* Direct messaging API for sending messages through push, email, webhook and web push adapters without requiring subscriptions - [#11](https://github.com/hivesolutions/pushi/issues/11)
* Client library support for the direct messaging API - [#11](https://github.com/hivesolutions/pushi/issues/11)

### Changed

* Reorganized message handlers to share their sending logic between subscription based and direct delivery - [#11](https://github.com/hivesolutions/pushi/issues/11)

## [0.5.3] - 2026-06-21

### Changed

* Modernized PyPI publishing to use the standard build tool

## [0.5.2] - 2026-06-21

### Added

* Docker image build and deploy workflow with multi-architecture support

### Changed

* Updated release instructions to include steps for updating `Pushi.VERSION` in `js/pushi.js` and copying `js/pushi.js` to `src/extras/js`
* Improved JavaScript module exports formatting in CommonJS export block

## [0.5.1] - 2026-01-09

### Added

* Fixed naming of js library in `package.json` to `pushi-js`

## [0.5.0] - 2026-01-09

### Added

* CI/CD workflows for JavaScript library (`main-js.yml`, `deploy-js.yml`) with linting and NPM publishing
* ESLint configuration for JavaScript library using `eslint-config-hive`
* Package.json for JavaScript library with NPM publishing support
* CommonJS module exports in JavaScript client for Node.js compatibility
* ESM wrapper module (`pushi.mjs`) for ES module environments
* Dual module exports (ESM and CommonJS) in JavaScript package.json
* Comprehensive unit tests for JavaScript client using Mocha
* Tests for Observable, Channel, and Pushi classes
* Mock implementations for WebSocket, XMLHttpRequest, and browser APIs for Node.js testing
* Added `yarn.lock` and `package-lock.json` to `.gitignore`
* Health check endpoints for monitoring and load balancer integration (`/health`, `/health/detailed`, `/health/live`, `/health/ready`)
* SMTP notification handler using netius SMTP client for email delivery
* SMTP model for storing email subscriptions to event channels
* SMTPController with REST API endpoints (`/smtps`) for subscription management
* SMTP configuration via environment variables (SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_STARTTLS, SMTP_SENDER)
* SMTP URL support (`smtp://` and `smtps://` schemes) for simplified configuration via `SMTP_URL` environment variable
* Per-app SMTP configuration via `smtp_url` field in App model for multi-tenant email delivery
* SMTP URL parsing with support for credentials, port, and query parameters (e.g., `smtp://user:pass@host:587?sender=email`)
* Example script for email subscription (`examples/smtp/subscribe.py`)
* Reorganized examples into separate directories (`examples/base/`, `examples/smtp/`)
* Comprehensive module documentation for example scripts
* Debug and warning logging in SMTPHandler for better observability
* Session-based authentication support via `login()` and `logout()` methods in JavaScript client
* Added `appId` and `appSecret` configuration options to JavaScript client for authentication
* Web Push example now served as static files from the app at `/static/examples/web-push/`

### Changed

* Updated GitHub Actions checkout to v6 in all Python workflows
* Improved JavaScript client code quality with ESLint-compliant patterns (`Boolean()`, `new Error()`, unused params)
* Renamed ESLint config to ESM format (`eslint.config.js` → `eslint.config.mjs`)
* Moved `examples/web-push/client.py` to `examples/base/notify.py` for reusability across examples
* Updated Web Push README to reference new examples structure
* SMTP configuration now resolves with priority: app-level smtp_url → global SMTP_URL → individual SMTP_* environment variables
* Added `.env` to `.gitignore` for local environment configuration
* Renamed Mail model, MailHandler, and MailController to SMTP, SMTPHandler, and SMTPController for consistency
* Web Push API endpoints now require session authentication instead of `app_key` query parameter
* Added `@appier.private` decorator to Web Push and VAPID endpoints to require authentication
* Removed CORS-specific options from Web Push routes in favor of session-based authentication
* JavaScript client Web Push API methods now include credentials for session cookie support
* `/vapid_key` endpoint now retrieves app context from session instead of query parameter
* Moved Web Push example files from `examples/web-push/` to `src/pushi/app/static/examples/web-push/`
* Removed `CORS` environment variable from VSCode launch configuration

### Fixed

* Fixed typo in JavaScript client: "underyling" → "underlying"

## [0.4.8] - 2026-01-08

### Fixed

* Fixed `long_description_content_type` incorrectly wrapped in a tuple in library setup.py

## [0.4.7] - 2026-01-08

### Fixed

* Fixed `long_description` incorrectly wrapped in a tuple in library setup.py

## [0.4.6] - 2026-01-08

### Fixed

* Fixed missing `long_description` variable assignment in library setup.py

## [0.4.5] - 2026-01-08

### Fixed

* Added fallback for README.md in library setup.py for standalone package builds

## [0.4.4] - 2026-01-08

### Added

* Added long description from README.md for PyPI package pages

## [0.4.3] - 2026-01-08

### Fixed

* Added setuptools upgrade step to deploy workflow for improved compatibility

## [0.4.2] - 2026-01-08

### Changed

* Updated CI deploy operation

## [0.4.1] - 2026-01-08

### Changed

* Updated deploy workflow to use Python 3.13 instead of Python 2.7
* Added setuptools upgrade step in deploy workflow for compatibility

## [0.4.0] - 2026-01-08

### Added

* Web Push notification support using W3C Push API (RFC 8030)
* VAPID authentication for Web Push (RFC 8292)
* WebPush model for storing push subscriptions
* WebPushController with REST API endpoints for subscription management
* WebPushHandler for sending notifications to web browsers
* Unit tests for WebPushHandler
* Module entry point to run app via `python -m pushi.app`
* Module entry point to run base via `python -m pushi.base`
* Documentation for all models (Association, Subscription, PushiEvent, WebPush, App, Web, PushiBase, APN) with purpose, cardinality, lifecycle, and cautions
* WebPushAPI mixin for Python client library with subscription management methods
* Web Push support in JavaScript client library with full browser integration
* VAPID public key endpoint (`GET /vapid_key`) for browser subscription
* High-level `setupWebPush()` and `teardownWebPush()` methods in JavaScript client
* Service worker registration helpers in JavaScript client
* Added `baseWebUrl` option in JavaScript client for configuring HTTP API URL separately from WebSocket URL
* Web Push example application with client, service worker, and server
* "Generate VAPID" operation in App model to create VAPID key pairs
* Enhanced Web Push example with full notification payload support (icon, badge, image, vibrate, tag, actions, etc.)
* Added notification icon and payload format documentation to Web Push example

### Fixed

* Refactored Web model lifecycle methods to use explicit if statements instead of short-circuit evaluation
* Refactored APN, Subscription, and WebPush model lifecycle methods to use explicit if statements instead of short-circuit evaluation

## [0.3.1] - 2024-01-17

### Changed

* Aligned version number with the client versioning

## [0.2.1] - 2024-01-17

### Changed

* Moved CI/CD to GitHub Actions
* Bumped dependencies

## [0.2.0] - 2024-01-17

### Added

* Initial version of `CHANGELOG.md`

### Changed

* Made the `timestamp` field indexed in the event
* Changed default sorting field from `_id` to `id`
