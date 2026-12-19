"""HTTP layer: routers only parse the request (dto), call one service function and return its result. Authentication is declared per
router in common/dependencies/BAControllerDependencies.py (user / admin_writes / admin); BAAuthenticationController holds the only public
route (login)."""
from . import (BAAccountsController, BAAuthenticationController, BACollectorController, BADatabaseController, BAEventsController,
               BAExchangesController, BAMarketsController, BANotifiersController, BAPairsController, BAReportsController, BASettingsController,
               BASystemController, BATokensController, BATriangularController, BAUsersController, BAWatchlistController, BAWebSocketsController)

ROUTERS = [BAAuthenticationController.router, BACollectorController.router, BAUsersController.router, BAExchangesController.router,
           BATokensController.router, BAAccountsController.router, BAPairsController.router, BAMarketsController.router,
           BAWatchlistController.router, BATriangularController.router, BAEventsController.router, BASettingsController.router,
           BAReportsController.router, BADatabaseController.router, BASystemController.router, BASystemController.public,
           BANotifiersController.router, BANotifiersController.mine, BAWebSocketsController.router]
