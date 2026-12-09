"""Opportunities the collector quotes: the BAOpportunity interface, the loader and one folder per type
(crossexchange/, triangular/). An opportunity is not a stored entity: it wraps a repository read-model row and adds behaviour.
"""
from .BAOpportunity import BAOpportunity
from .BAOpportunityLoader import load
from .crossexchange.BACrossExchangeOpportunity import BACrossExchangeOpportunity
from .triangular.BATriangularOpportunity import BATriangularOpportunity
