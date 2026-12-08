import re

from .dex import DexExchange
from ....strings import T
from ....util.errors import BadRequest

_ADDRESS = re.compile(r"0x[0-9a-fA-F]{40}")
# The EVM chains the three aggregators were measured on (a WETH -> USDC quote answered on every venue and chain): {our chain slug: chain id}.
EVM_CHAIN_IDS = {"ethereum": 1, "arbitrum": 42161, "base": 8453, "bsc": 56, "polygon": 137}


class EvmAggregator(DexExchange):
    """A DEX aggregator on EVM chains: one exchange row = one chain (`exchanges.chain`), its tokens are 0x addresses (stored in lower case; EVM addresses are
    case-insensitive and a second spelling of the same token would be a second node in the cycle search). The chain reaches `quote_swap` from the row."""

    def valid_address(self, address):
        return bool(_ADDRESS.fullmatch(address or ""))

    def normalize_address(self, address):
        return address.lower()

    def _chain(self, chain):
        """The venue's own id of `chain`; ValueError when this venue was not set up for it."""
        if chain not in self.chains: raise BadRequest(T.errors.evm.unknownChain, name=self.name, chain=chain, known=", ".join(self.chains))
        return self.chains[chain]
