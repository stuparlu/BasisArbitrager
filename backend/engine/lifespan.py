"""Start-up and shutdown of the backend: schema + defaults, then the collector."""
from contextlib import asynccontextmanager

from .. import db
from ..repository import bootstrap
from . import collector


@asynccontextmanager
async def lifespan(app):
    db.init(); bootstrap.seed_defaults()      # create missing tables, default user + exchanges
    collector.start()                         # thread starts idle: quotes are fetched only after POST /api/settings {"collecting": true}
    yield
    collector.stop()
