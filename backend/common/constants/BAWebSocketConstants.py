"""Close reasons of a live websocket.

Read as `BAWebSocketConstants.ws.<group>.<key>`; a missing key fails at once. Machinery: common/text/; spec: docs/backend/diagrams/strings.mmd."""
from ...common.text import BATextGroup


class BAWebSocketConstants:
    """Texts of the `ws` category (key path `ws.<group>.<key>`)."""

    ws = BATextGroup("ws", {
        "close": {
            "originNotAllowed": "origin not allowed",
            "notLoggedIn": "not logged in",
            "passwordChange": "password change required",
            "sessionEnded": "session ended",
            "loggedOut": "logged out",
        },
    })
