"""The live connection: ONE websocket per browser tab, /api/ws. It is the only way live data (dashboard, collector state, order books) and
'something was edited' notices reach the browser; writes and first-time reads of lists stay ordinary HTTP.
Public at the router level on purpose: a websocket route cannot use the HTTP dependencies, so authenticate() checks the session cookie and the
Origin itself. The socket is accepted first and then closed with a code (browsers cannot read the status of a refused upgrade):
4401 not logged in / session ended, 4403 forbidden (bad origin, password change pending)."""
import asyncio, json

from fastapi import APIRouter, WebSocket
from starlette.concurrency import run_in_threadpool

from ..engine import BAWebSocketsNotifierClient, hub
from ..repository.BASettingsRepository import BASettingsRepository as settings
from ..service.BALiveService import BALiveService as live
from ..common.constants.BAErrorsConstants import BAErrorsConstants

from ..common.dependencies.errors import BABadRequestError, BACodedError
from ..common.dependencies.BAControllerDependencies import COOKIE
from ..common.constants.BARouteConstants import BARouteConstants
from ..common.constants.BASettingKeyConstants import BASettingKeyConstants
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BAHttpConstants import BAHttpConstants
from ..common.constants.BAPatternConstants import BAPatternConstants
from ..common.constants.BAVocabularyConstants import BAVocabularyConstants

router = APIRouter()


async def _close(ws, code, reason=BAPatternConstants.EMPTY):
    try: await ws.close(code, reason)
    except Exception: pass                                       # already closed by the peer


def _err(e):
    """The websocket answer keeps `message` and adds `error: {key, params}` when the exception is a coded one."""
    return {BAFieldConstants.ERROR: e.body()[BAFieldConstants.ERROR]} if isinstance(e, BACodedError) else {}


@router.websocket(BARouteConstants.WebSockets.SOCKET)
async def connect(ws: WebSocket):
    await ws.accept()
    cookie = ws.cookies.get(COOKIE)
    try: user, session_id = await run_in_threadpool(live.authenticate, cookie, ws.headers.get(BAHttpConstants.HEADER_ORIGIN), ws.headers.get(BAHttpConstants.HEADER_HOST), ws.headers.get(BAHttpConstants.HEADER_X_FORWARDED_HOST))
    except live.Refused as e: await _close(ws, e.code, e.reason); return
    client = BAWebSocketsNotifierClient(user, session_id); hub.register(client)

    async def handle(msg):
        op = msg[BAFieldConstants.OP]
        if op == BAVocabularyConstants.WS_PING: client.put(BAVocabularyConstants.WS_PONG, {BAFieldConstants.OP: BAVocabularyConstants.WS_PONG}); return
        if op not in (BAVocabularyConstants.WS_OP_SUBSCRIBE_SHORT, BAVocabularyConstants.WS_OP_UNSUBSCRIBE_SHORT): e0 = BABadRequestError(BAErrorsConstants.errors.ws.unknownOp, op=repr(op)); client.error({BAFieldConstants.OP: BAFieldConstants.ERROR, BAFieldConstants.MESSAGE: str(e0)} | _err(e0)); return
        try: topic, params, key = await run_in_threadpool(live.parse, user, msg)
        except (ValueError, PermissionError, LookupError) as e: client.error({BAFieldConstants.OP: BAFieldConstants.ERROR, BAFieldConstants.TOPIC: msg.get(BAFieldConstants.TOPIC), BAFieldConstants.MESSAGE: str(e).strip(BAPatternConstants.QUOTE_CHARS)} | _err(e)); return
        if op == BAVocabularyConstants.WS_OP_SUBSCRIBE_SHORT: await hub.subscribe(client, topic, params, key)
        else: hub.unsubscribe(client, key)

    async def receive():                                          # ends with WebSocketDisconnect when the browser goes away
        while True:
            try: msg = live.decode(await ws.receive_text())
            except ValueError as e: client.error({BAFieldConstants.OP: BAFieldConstants.ERROR, BAFieldConstants.MESSAGE: str(e)} | _err(e)); continue
            await handle(msg)

    async def send():
        while True:
            msgs = await client.next()
            if msgs is None: return
            for m in msgs: await asyncio.wait_for(ws.send_text(json.dumps(m, default=str)), settings.value(BASettingKeyConstants.WS_SEND_TIMEOUT_S))      # a stuck browser times out and is dropped

    async def watch_session():
        while True:
            await asyncio.sleep(settings.value(BASettingKeyConstants.WS_RECHECK_S))
            try: await run_in_threadpool(live.recheck, cookie)
            except live.Refused as e: client.close(e.code, e.reason); return

    tasks = [asyncio.create_task(f()) for f in (receive, send, watch_session)]
    try:
        client.put(BAVocabularyConstants.STATE_READY, {BAFieldConstants.OP: BAVocabularyConstants.STATE_READY, BAFieldConstants.NOW: live._now()})
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for t in tasks: t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        hub.unregister(client)
        await _close(ws, client.close_code or 1000, client.close_reason)
