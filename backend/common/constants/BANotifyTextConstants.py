"""Texts of the `notify` category (the notification handler's connection check, the digest subject and body).

Read as `BANotifyTextConstants.notify.<group>.<key>`; a missing key fails at once. Machinery: common/text/; spec: docs/backend/diagrams/strings.mmd."""
from ...common.text import BATextGroup


class BANotifyTextConstants:
    """Texts of the `notify` category (key path `notify.<group>.<key>`)."""

    notify = BATextGroup("notify", {
        "check": {
            "none": "this notification service has no connection check",
            "ok": "the service answered",
            "failed": "connection failed: {detail}",
        },
        "subject": {
            "one": "BasisArbitrager: {label}",
            "many": "BasisArbitrager: {count} new opportunities",
        },
        "body": {
            "heading": "New opportunity events:",
            "event": "[{type}] {label} — net {net_bps} bps, size {size} {asset}, started {time}",
            "eventNoSize": "[{type}] {label} — net {net_bps} bps, started {time}",
            "timeFormat": "%Y-%m-%d %H:%M:%S",
        },
    })
