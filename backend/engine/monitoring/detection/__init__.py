"""One detector per opportunity type; each answers `hits(opportunity, now_ms)` with the hits at or above the opportunity's
level, so the event recorder treats every type the same way."""
from .BAOpportunityDetector import BAOpportunityDetector
from .BACrossExchangeOpportunityDetector import BACrossExchangeOpportunityDetector, cross
from .BATriangularOpportunityDetector import BATriangularOpportunityDetector, triangular
