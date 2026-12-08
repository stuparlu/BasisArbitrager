"""Request bodies (pydantic). Responses are the entities / plain dicts the services return."""
from .auth import LoginBody, PasswordBody
from .account import AccountNew, AccountPatch, CredsBody
from .exchange import ExchangeNew, ExchangePatch
from .event import EventsSeen
from .pair import MarketNew, MarketPatch, PairNew
from .report import ReportNew
from .settings import CollectorSwitch, FeedSwitch, SettingsPatch
from .token import TokenNew, TokenPatch
from .triangle import TriangleNew, TrianglePatch
from .user import SetPasswordBody, UserNew, UserPatch, UsernameBody
from .watch import WatchNew, WatchPatch
