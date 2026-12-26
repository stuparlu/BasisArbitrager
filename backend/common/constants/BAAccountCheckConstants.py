"""Result texts of an account connection test.

Read as `BAAccountCheckConstants.accountCheck.<group>.<key>`; a missing key fails at once. Machinery: common/text/; spec: docs/backend/diagrams/strings.mmd."""
from ...common.text import BATextGroup


class BAAccountCheckConstants:
    """Texts of the `accountCheck` category (key path `accountCheck.<group>.<key>`)."""

    accountCheck = BATextGroup("accountCheck", {
        "noTest": "no connection test for '{name}' yet",
        "needsCredentials": "needs credentials named api_key and api_secret",
        "bybitError": "Bybit error {code}: {message}",
        "mexcError": "MEXC error {code}: {message}",
        "lbankError": "LBank error {code}: {message}",
        "connected": "connected ({mode}), equity {equity}",
        "connectedBalance": "connected ({mode}), USDT balance {balance}",
        "mode": {"demo": "demo", "live": "live"},
    })
