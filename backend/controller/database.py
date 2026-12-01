import tempfile

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

from ..service import database as service
from .deps import admin

router = APIRouter(prefix="/api/database", dependencies=[Depends(admin)])


@router.get("")
def info(): return service.info()


@router.post("/cleanup")
def cleanup(): return service.cleanup()


@router.get("/backup")
def backup():
    return StreamingResponse(service.backup_stream(), media_type="application/gzip",
                             headers={"Content-Disposition": f'attachment; filename="{service.backup_name()}"'})


@router.post("/load")
async def load(request: Request):
    """Body = the raw backup file (not multipart). Spooled to disk first, then restored in one transaction."""
    with tempfile.SpooledTemporaryFile(max_size=64 * 1024 * 1024) as f:
        async for chunk in request.stream(): f.write(chunk)
        f.seek(0)
        return await run_in_threadpool(service.load, f)
