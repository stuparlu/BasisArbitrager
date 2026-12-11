"""The application: one object that is the FastAPI app, its routes, its error handlers and its start-up/shutdown.
Nothing else wires the backend. Start-up creates the missing tables and seeds the default user, then starts the collector thread
(idle until collecting is switched on); shutdown stops it. Uvicorn serves `backend.BAApplication:application`."""
from contextlib import asynccontextmanager
import os

from fastapi import FastAPI

from . import database
from .common.constants.BAEnvironmentConstants import BAEnvironmentConstants
from .common.constants.BAFieldConstants import BAFieldConstants
from .common.constants.BALogConstants import BALogConstants
from .common.constants.BAVocabularyConstants import BAVocabularyConstants
from .common.dependencies.errors import BAAppErrors
from .common.logger import BALogHandler, logger
from .controller import ROUTERS
from .engine import collector
from .repository import BABootstrapRepository as bootstrap


class BAApplication(FastAPI):
    """The composition root: title, lifespan, error handlers and routers, in one place."""

    def __init__(self):
        super().__init__(title=BAVocabularyConstants.APP_NAME, lifespan=self.lifespan)
        self.version = os.environ.get(BAEnvironmentConstants.VERSION, BAFieldConstants.DEV)
        BALogHandler.install()                         # uvicorn's own records use this logger from its first line, in its format
        BAAppErrors.register(self)
        for router in ROUTERS: self.include_router(router)

    @asynccontextmanager
    async def lifespan(self, app):
        database.init(); bootstrap.seed_defaults()      # create missing tables, default user + exchanges
        logger.info(BALogConstants.log.logger.started, self.version, logger.level.name.lower(), logger.location())
        collector.start()                              # thread starts idle: quotes are fetched only after the collector is switched on
        try: yield
        finally:
            collector.stop()
            logger.info(BALogConstants.log.logger.stopping, self.version)


application = BAApplication()
