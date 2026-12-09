"""The application: one object that is the FastAPI app, its routes, its error handlers and its start-up/shutdown.
Nothing else wires the backend. Start-up creates the missing tables and seeds the default user, then starts the collector thread
(idle until collecting is switched on); shutdown stops it. Uvicorn serves `backend.BAApplication:application`."""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from . import database
from .common.constants.BAVocabularyConstants import BAVocabularyConstants
from .common.dependencies.errors import BAAppErrors
from .controller import ROUTERS
from .engine import collector
from .repository import BABootstrapRepository as bootstrap


class BAApplication(FastAPI):
    """The composition root: title, lifespan, error handlers and routers, in one place."""

    def __init__(self):
        super().__init__(title=BAVocabularyConstants.APP_NAME, lifespan=self.lifespan)
        BAAppErrors.register(self)
        for router in ROUTERS: self.include_router(router)

    @asynccontextmanager
    async def lifespan(self, app):
        database.init(); bootstrap.seed_defaults()      # create missing tables, default user + exchanges
        collector.start()                              # thread starts idle: quotes are fetched only after the collector is switched on
        try: yield
        finally: collector.stop()


application = BAApplication()
