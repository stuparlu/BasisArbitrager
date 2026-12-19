"""Log lines and the migrate command's output.

Read as `BALogConstants.log.<group>.<key>`; a missing key fails at once. Machinery: common/text/; spec: docs/backend/diagrams/strings.mmd."""
from ...common.text import BATextGroup


class BALogConstants:
    """Texts of the `log` category (key path `log.<group>.<key>`)."""

    log = BATextGroup("log", {
        "migration": {
            "applied": "applied migration %s",
            "edited": "migration %s was edited after it was applied",
            "usage": "usage: python -m backend.database.BADatabaseMigration [status|up]",
            "appliedList": "applied: %s",
            "nothingToDo": "nothing to do",
        },
        "logger": {
            "dirUnavailable": "BasisArbitrager: cannot write the log files in %s: %s (records go to stderr instead)",
            "started": "BasisArbitrager %s starting: log level %s, files in %s",
            "stopping": "BasisArbitrager %s stopping",
        },
        "collector": {
            "started": "collector thread started",
            "stopped": "collector thread stopped",
            "cycle": "cycle: %s markets watched, %s queued, %s deferred",
            "cycleFailed": "the collector cycle failed",
            "triangularFailed": "the triangular detector failed",
            "eventsFailed": "the event recorder failed",
            "resyncFailed": "reloading the watched markets failed",
            "fetchFailed": "quote fetch failed at %s for market %s: %s",
            "storeFailed": "storing %s quotes failed: %s",
        },
        "authentication": {
            "throttled": "login throttled for '%s' from %s",
            "failed": "login failed for '%s' from %s",
            "succeeded": "login for '%s' from %s",
        },
        "hub": {
            "refreshFailed": "hub refresh failed",
            "connected": "client connected (%s open)",
            "disconnected": "client disconnected (%s open)",
            "dropped": "sessions of user %s end",
        },
        "settings": {"changed": "settings changed: %s"},
        "database": {
            "backupStarted": "backup started",
            "backupDone": "backup done: %s rows counted",
            "loadStarted": "backup load started",
            "loaded": "backup loaded: %s rows",
            "cleaned": "database reset to the first-start state",
        },
        "bootstrap": {
            "passwordFromEnv": "BasisArbitrager: password of administrator '%s' set from ADMIN_PASSWORD; it must be changed at the first login",
            "firstStart": "BasisArbitrager: first start. Administrator '%s' has the one-time password: %s (change it at the first login; it is not shown again)",
        },
        "notify": {
            "sent": "notification sent through notifier %s to %s",
            "failed": "notification failed for notifier %s",
            "dispatchFailed": "event notification dispatch failed",
            "noNotifiers": "user %s has no enabled notifier: event notification skipped",
            "queueFull": "notification queue is full: message dropped",
            "unknownService": "unknown notification service '%s'",
        },
    })
