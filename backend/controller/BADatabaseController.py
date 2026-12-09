import tempfile

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

from ..service.BADatabaseService import BADatabaseService as service
from ..common.dependencies.BAControllerDependencies import admin
from ..common.constants.BARouteConstants import BARouteConstants
from ..common.constants.BAHttpConstants import BAHttpConstants
from ..common.constants.BAPatternConstants import BAPatternConstants

router = APIRouter(prefix=BARouteConstants.Database.PREFIX, dependencies=[Depends(admin)])


@router.get(BARouteConstants.Database.LIST)
def info(): return service.info()


@router.post(BARouteConstants.Database.CLEANUP)
def cleanup(): return service.cleanup()


@router.get(BARouteConstants.Database.BACKUP)
def backup():
    return StreamingResponse(service.backup_stream(), media_type=BAHttpConstants.MEDIA_TYPE_GZIP,
                             headers={BAHttpConstants.HEADER_CONTENT_DISPOSITION: f'{BAHttpConstants.DISPOSITION_ATTACHMENT_FILENAME}{service.backup_name()}{BAPatternConstants.QUOTE}'})


@router.post(BARouteConstants.Database.LOAD)
async def load(request: Request):
    """Body = the raw backup file (not multipart). Spooled to disk first, then restored in one transaction."""
    with tempfile.SpooledTemporaryFile(max_size=64 * 1024 * 1024) as f:
        async for chunk in request.stream(): f.write(chunk)
        f.seek(0)
        return await run_in_threadpool(service.load, f)
