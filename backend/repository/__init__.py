"""Persistence layer: SQL only, one module per table group, named BA<Name>Repository.py. Raises LookupError (missing row) and ValueError
(constraint failure); no HTTP, no exchange calls, no business rules."""
from . import (BAAccountsRepository, BAAuthenticationRepository, BABootstrapRepository, BADatabaseRepository, BAEventsRepository,
               BAExchangesRepository, BANotifiersRepository, BAOpportunitiesRepository, BAPairsRepository, BAQuotesRepository, BAReportsRepository,
               BARepositoryUtil, BASettingsRepository, BATokensRepository, BATriangularRepository, BAUsersRepository, BAWatchlistRepository)
