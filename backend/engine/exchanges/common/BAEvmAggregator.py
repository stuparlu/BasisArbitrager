import re

from .BADexExchange import BADexExchange
from ....common.constants.BAErrorsConstants import BAErrorsConstants

from ....common.dependencies.errors import BABadRequestError
from ....common.constants.BAFieldConstants import BAFieldConstants
from ....common.constants.BAPatternConstants import BAPatternConstants
from ....common.constants.BAVocabularyConstants import BAVocabularyConstants

_ADDRESS = re.compile(BAPatternConstants.EVM_ADDRESS_PATTERN)
# The EVM chains the three aggregators were measured on (a WETH -> USDC quote answered on every venue and chain): {our chain slug: chain id}.
EVM_CHAIN_IDS = {BAVocabularyConstants.CHAIN_ETHEREUM: 1, BAVocabularyConstants.CHAIN_ARBITRUM: 42161, BAFieldConstants.BASE: 8453, BAVocabularyConstants.CHAIN_BSC: 56, BAVocabularyConstants.CHAIN_POLYGON: 137}


class BAEvmAggregator(BADexExchange):
    """A DEX aggregator on EVM chains: one exchange row = one chain (`exchanges.chain`), its tokens are 0x addresses (stored in lower case; EVM addresses are
    case-insensitive and a second spelling of the same token would be a second node in the cycle search). The chain reaches `quote_swap` from the row."""

    def valid_address(self, address):
        return bool(_ADDRESS.fullmatch(address or BAPatternConstants.EMPTY))

    def normalize_address(self, address):
        return address.lower()

    def _chain(self, chain):
        """The venue's own id of `chain`; ValueError when this venue was not set up for it."""
        if chain not in self.chains: raise BABadRequestError(BAErrorsConstants.errors.evm.unknownChain, name=self.name, chain=chain, known=BAPatternConstants.COMMA_SPACE.join(self.chains))
        return self.chains[chain]
