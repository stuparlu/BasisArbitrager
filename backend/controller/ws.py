"""The live connection: ONE websocket per browser tab, /api/ws. It is the only way live data (dashboard, collector state, order books) and
'something was edited' notices reach the browser; writes and first-time reads of lists stay ordinary HTTP.
Public at the router level on purpose: a websocket route cannot use the HTTP dependencies, so authenticate() checks the session cookie and the
Origin itself. The socket is accepted first and then closed with a code (browsers cannot read the status of a refused upgrade):
4401 not logged in / session ended, 4403 forbidden (bad origin, password change pending)."""
import asyncio, json

from fastapi import APIRouter, WebSocket
from starlette.concurrency import run_in_threadpool

from ..engine import Client, hub
from ..repository import settings
from ..service import live
from ..strings import T
from ..util.errors import BadRequest, Coded
from .deps import COOKIE

router = APIRouter()


async def _close(ws, code, reason=""):
    try: await ws.close(code, reason)
    except Exception: pass                                       # already closed by the peer


def _err(e):
    """The websocket answer keeps `message` and adds `error: {key, params}` when the exception is a coded one."""
    return {"error": e.body()["error"]} if isinstance(e, Coded) else {}


@router.websocket("/api/ws")
async def connect(ws: WebSocket):
    await ws.accept()
    cookie = ws.cookies.get(COOKIE)
    try: user, session_id = await run_in_threadpool(live.authenticate, cookie, ws.headers.get("origin"), ws.headers.get("host"), ws.headers.get("x-forwarded-host"))
    except live.Refused as e: await _close(ws, e.code, e.reason); return
    client = Client(user, session_id); hub.register(client)

    async def handle(msg):
        op = msg["op"]
        if op == "ping": client.put("pong", {"op": "pong"}); return
        if op not in ("sub", "unsub"): e0 = BadRequest(T.errors.ws.unknownOp, op=repr(op)); client.error({"op": "error", "message": str(e0)} | _err(e0)); return
        try: topic, params, key = await run_in_threadpool(live.parse, user, msg)
        except (ValueError, PermissionError, LookupError) as e: client.error({"op": "error", "topic": msg.get("topic"), "message": str(e).strip("'\"")} | _err(e)); return
        if op == "sub": await hub.subscribe(client, topic, params, key)
        else: hub.unsubscribe(client, key)

    async def receive():                                          # ends with WebSocketDisconnect when the browser goes away
        while True:
            try: msg = live.decode(await ws.receive_text())
            except ValueError as e: client.error({"op": "error", "message": str(e)} | _err(e)); continue
            await handle(msg)

    async def send():
        while True:
            msgs = await client.next()
            if msgs is None: return
            for m in msgs: await asyncio.wait_for(ws.send_text(json.dumps(m, default=str)), settings.value("ws.send_timeout_s"))      # a stuck browser times out and is dropped

    async def watch_session():
        while True:
            await asyncio.sleep(settings.value("ws.recheck_s"))
            try: await run_in_threadpool(live.recheck, cookie)
            except live.Refused as e: client.close(e.code, e.reason); return

    tasks = [asyncio.create_task(f()) for f in (receive, send, watch_session)]
    try:
        client.put("ready", {"op": "ready", "now": live._now()})
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for t in tasks: t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        hub.unregister(client)
        await _close(ws, client.close_code or 1000, client.close_reason)
