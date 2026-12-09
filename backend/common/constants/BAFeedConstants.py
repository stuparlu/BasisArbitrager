"""Why a switched-on exchange is not streaming, and feed messages.

Read as `BAFeedConstants.feeds.<group>.<key>`; a missing key fails at once. Machinery: common/text/; spec: docs/backend/diagrams/strings.mmd."""
from ...common.text import BATextGroup


class BAFeedConstants:
    """Texts of the `feeds` category (key path `feeds.<group>.<key>`)."""

    feeds = BATextGroup("feeds", {
        "reason": {
            "masterOff": "feeds master switch is off",
            "collectorOff": "collector is off",
            "exchangeDisabled": "exchange is disabled",
        },
        "msg": {"connectionEnded": "connection ended"},
    })
