# [![Pushi WebSocket](res/logo.png)](http://pushi.hive.pt)

Simple yet powerful infra-structure for handling of WebSocket connections.

## Objectives

The server itself should be based on a common infra-structure like the one
present in frameworks like node.js that should abstract the socket connection
layer (select layer) on an event driven basis. The infra-structure itself should
be non-blocking and asynchronous for performance and scalability.

The API layer should be provided by a simple WSGI application implemented using
the [Appier Framework](https://github.com/hivesolutions/appier) to keep things
simple and fast.

For persistence the pushi infra-structure uses the MongoDB database infra-structure
to avoid any unwanted complexities and provide fast performance.

## Inspiration

Pushi was heavily inspired by the [Pusher](http://pusher.com) service, and aims
at providing a free alternative to it (for cost reducing).

## Channels

The channel is the base object for communication and there are four types of channels
so that each one has its own objectives.

### Public Channels

Channels that may be subscribed by any connection without any sort of validation.

### Private Channels

Authenticated channels for which the access is constrained to only server side
validated connections. The validation is performed using a REST-JSON based API.

### Presence Channels

Channels that provide extra information on the situation on the channel, for instance
allow the identification of a set of connection using a single `user_id` tag. Using
this approach it's possible to know when a new user connects to a channel and when
one disconnects (no more connections with the same `user_id` are present). These channels
are considered private and so are subject to validation from the server side.

### Personal Channels

This channels provide the capability to aggregate a series of (personal) subscriptions
into a single channel (for simplicity). This way it's easy to aggregate a stream of
notifications that arise from a group of channels. This channel must be used together
with the publish subscribe model. A channel of this type should be named `personal-<user_id>`.

### Peer Channels

Targeted at chat environment allows for the creation of automatic channels for the
various elements (users) that are subscribed to a peer channel. The activation of the
automatic peer channel configuration is archived using the `peer` flag in the `channel_data`
structure upon the subscription of such channel. This channel type **should not be created directly
but instead should be created through presence channels**.

The management of these kind of channels implies that the `peer` advertisement flag is set
for a channel shared among the peers, from that moment the peer is visible to all the
other peers upon subscription of that shared channel. These kind of channels should
be used together with the presence channels.

The naming of these kind of channels will always follow the structure
`peer-base_channel:user_1&user_2&user_3`.

## Persistence

It's possible to use pushi to store messages in the server side in a publish/subscriber
way so that a `user_id` may subscribe for a certain channel even when it's offline.

### Subscribe

To be able to subscribe for a channel use the `apps/<app_id>/subscribe` route with the
`user_id` and the `event` parameters indicating both the id and the name of the event
that should be subscribed.

### Unsubscribe

To revert the subscribe operation one should call the `apps/<app_id>/unsubscribe` route
with the same `user_id` and the `event` parameters.

### Usage

When a user connects to the channel that it has subscribed the last messages are returned
as part of the `channel_data` structure.

## Running

To be able to run the pushi infra-structure under a normal non encrypted connection
and bind to the complete set of network interfaces in the host the following command:

```bash
APP_HOST=0.0.0.0 \
APP_PORT=8080 \
SERVER_HOST=0.0.0.0 \
SERVER_PORT=80 \
python pushi/src/pushi/base/state.py < /dev/null &> ~/pushi.log &
```

To be able to run in using SSL encryption additional commands must be used, please note
that the SSL port used by the app is not the default one:

```bash
APP_SERVER=netius \
APP_HOST=0.0.0.0 \
APP_PORT=9090 \
APP_SSL=1 \
APP_SSL_KEY=/path/to/file.key \
APP_SSL_CER=/path/to/file.cer \
SERVER_HOST=0.0.0.0 \
SERVER_PORT=443 \
SERVER_SSL=1 \
SERVER_SSL_KEY=/path/to/file.key \
SERVER_SSL_CER=/path/to/file.cer \
python pushi/src/pushi/base/state.py < /dev/null &> ~/pushi.log &
```

## Limits

To protect the pushi infra-structure from misbehaving clients the WebSocket server enforces a series of limits, all of them configurable using environment variables, where a zero value disables the limit. The following command runs the server with the default values:

```bash
PUSHI_MAX_CONNECTIONS=10000 \
PUSHI_MAX_CONNECTIONS_APP=0 \
PUSHI_MAX_CONNECTIONS_IP=0 \
PUSHI_MAX_MESSAGE=1048576 \
PUSHI_MAX_HANDSHAKE=16384 \
PUSHI_MAX_NAME=200 \
PUSHI_MAX_CHANNELS=1000 \
PUSHI_RATE_LIMIT=0 \
PUSHI_RATE_WINDOW=60 \
WEB_TIMEOUT=10 \
WEB_SSL_VERIFY=1 \
python pushi/src/pushi/base/state.py < /dev/null &> ~/pushi.log &
```

The `PUSHI_MAX_CONNECTIONS` value limits the number of connections of the server, `PUSHI_MAX_CONNECTIONS_APP` the connections of each app and `PUSHI_MAX_CONNECTIONS_IP` the connections of each remote address, refusing (closing) the connections over them. The per app and per address limits are disabled by default, as anyone holding the (public) app key would be able to exhaust the first one and every client shares the same address when the server runs behind a proxy.

The `PUSHI_MAX_MESSAGE` value limits the size (in bytes) of the messages, `PUSHI_MAX_HANDSHAKE` the size of the handshake, `PUSHI_MAX_NAME` the length of the event names and of the names of the channels being subscribed, `PUSHI_MAX_CHANNELS` the number of channels that each connection subscribes and `PUSHI_RATE_LIMIT` the number of messages that each connection sends in each window of `PUSHI_RATE_WINDOW` seconds (not counting the subscriptions). The rate limit is disabled by default, as some clients send a message for each line of an output stream. Clients exceeding these limits receive a `pusher:error` event, while connections holding more incomplete data than the size limits (eg: a huge message still being received) or leaving their errors unread are closed.

The `WEB_TIMEOUT` value defines the maximum amount of time (in seconds) that a Web (Hook) request may take before being closed, with a zero value letting requests run until the HTTP client times them out for inactivity.

The `WEB_SSL_VERIFY` value controls whether the TLS certificate presented by a Web (Hook) endpoint is verified, being enabled by default. Set it to zero to allow endpoints using private or self signed certificates. Failed Web (Hook) requests, such as one to an endpoint with an invalid certificate, are logged and left out of the sent URLs so that they can be retried.

## Quick Start

### Client Side

```javascript
var pushi = new Pushi("YOU_APP_KEY");
pushi.bind("message", function(event, data) {
    jQuery("body").append("<div>" + data + "</div>");
});
```

### Server Side

```python
import pushi

proxy = pushi.Pushi(
    app_id = "YOU_APP_ID",
    app_key = "YOU_APP_KEY",
    app_secret = "YOU_APP_SECRET"
)
proxy.trigger_event(
    channel = "global",
    data = "hello world",
    event = "message"
)
```

## Examples

A set of runnable examples is available to demonstrate the most common operations,
all of them require a running Pushi server and the `pushi` client (`pip install pushi`).

### Web Push

A browser based example demonstrating Web Push notifications is available under
[`src/pushi/app/static/examples/web-push`](src/pushi/app/static/examples/web-push).
It includes the browser client (`index.html`) and the service worker (`sw.js`) used
to display the notifications.

To test it, configure an app with VAPID credentials (use the `Generate VAPID`
operation on the app), fill the `APP_KEY`, `APP_ID` and `APP_SECRET` values in
`index.html` and start the server with a single command:

```bash
APP_HOST=0.0.0.0 APP_PORT=8080 SERVER_HOST=0.0.0.0 SERVER_PORT=9090 python -m pushi.base
```

Then open the example from the Pushi server (to avoid CORS issues):

```text
http://localhost:8080/static/examples/web-push/index.html
```

Subscribe from the browser and then trigger a notification from the server side
using the [`examples/base/notify.py`](examples/base/notify.py) script:

```bash
python examples/base/notify.py
```

### Email (SMTP)

The [`examples/smtp/subscribe.py`](examples/smtp/subscribe.py) script subscribes an
email address to a channel so that an email is sent whenever an event is triggered
on it (requires SMTP to be configured on the server):

```bash
python examples/smtp/subscribe.py user@example.com
```

## License

Pushi System is currently licensed under the [Apache License, Version 2.0](http://www.apache.org/licenses/).

## Build Automation

[![Build Status](https://github.com/hivesolutions/pushi/workflows/Main%20Workflow/badge.svg)](https://github.com/hivesolutions/pushi/actions)
[![Coverage Status](https://coveralls.io/repos/hivesolutions/pushi/badge.svg?branch=master)](https://coveralls.io/r/hivesolutions/pushi?branch=master)
[![PyPi Status](https://img.shields.io/pypi/v/pushi.svg)](https://pypi.python.org/pypi/pushi)
[![PyPi Status](https://img.shields.io/pypi/v/pushi-service.svg)](https://pypi.python.org/pypi/pushi-service)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](https://www.apache.org/licenses/)
