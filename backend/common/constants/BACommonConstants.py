"""Words, shapes and names several modules share.

Read as `BACommonConstants.common.<group>.<key>`; a missing key fails at once. Machinery: common/text/; spec: docs/backend/diagrams/strings.mmd."""
from ...common.text import BATextGroup


class BACommonConstants:
    """Texts of the `common` category (key path `common.<group>.<key>`)."""

    common = BATextGroup("common", {
        "route": {"buySell": "buy {buy} → sell {sell}"},
        "shape": {"keyValue": "{key: value}"},
        "report": {"defaultName": "Report {time}"},
    })
