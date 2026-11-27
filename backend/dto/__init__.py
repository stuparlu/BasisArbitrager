"""Request bodies (pydantic). Responses are the entities / plain dicts the services return."""
from .account import AccountNew, AccountPatch, CredsBody
from .exchange import ExchangeNew, ExchangePatch
from .pair import MarketNew, MarketPatch, PairNew
from .settings import Settings
from .user import NameBody
from .watch import WatchNew, WatchPatch
