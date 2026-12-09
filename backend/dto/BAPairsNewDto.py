"""Request body of the `BAPairsNewDto` route."""
from pydantic import BaseModel
from .BAPairsMarketNewDto import BAPairsMarketNewDto


class BAPairsNewDto(BaseModel):
    base: str; quote: str; markets: list[BAPairsMarketNewDto] = []
