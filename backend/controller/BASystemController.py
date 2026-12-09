import os

from fastapi import APIRouter, Depends

from ..database import engine
from ..common.dependencies.BAControllerDependencies import user
from ..common.constants.BARouteConstants import BARouteConstants
from ..common.constants.BAEnvironmentConstants import BAEnvironmentConstants
from ..common.constants.BAFieldConstants import BAFieldConstants

router = APIRouter(prefix=BARouteConstants.System.PREFIX, dependencies=[Depends(user)])


@router.get(BARouteConstants.System.INFO)
def info():
    """What is running: image version (env BASISARBITRAGER_VERSION, set at docker build time from build.env; 'dev' outside docker) and database engine."""
    return {BAFieldConstants.VERSION: os.environ.get(BAEnvironmentConstants.VERSION, BAFieldConstants.DEV), BAFieldConstants.ENGINE: engine}


public = APIRouter(prefix=BARouteConstants.System.PREFIX)


@public.get(BARouteConstants.System.HEALTH)
def health():
    """Liveness for the docker HEALTHCHECK: public on purpose, answers without a session and touches nothing."""
    return {BAFieldConstants.OK: True}
