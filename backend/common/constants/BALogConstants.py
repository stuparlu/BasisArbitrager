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
        "hub": {"refreshFailed": "hub refresh failed"},
        "logger": {
            "dirUnavailable": "BasisArbitrager: cannot write the log files in %s: %s (records go to stderr instead)",
        },
        "bootstrap": {
            "passwordFromEnv": "BasisArbitrager: password of administrator '%s' set from ADMIN_PASSWORD; it must be changed at the first login",
            "firstStart": "BasisArbitrager: first start. Administrator '%s' has the one-time password: %s (change it at the first login; it is not shown again)",
        },
    })
