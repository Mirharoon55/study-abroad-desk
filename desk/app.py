import asyncio
import json
import logging
import os
import pathlib
import secrets
import time

from fastapi import Depends, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles

from . import store
from .live import Call

log = logging.getLogger("desk")
STATIC = pathlib.Path(__file__).parent.parent / "static"
MAX_CALLS = int(os.environ.get("DESK_MAX_CALLS", "2"))
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.state.calls = 0
basic = HTTPBasic(auto_error=False)


def counsellor(request: Request, login: HTTPBasicCredentials | None = Depends(basic)):
    """Enquiries are private: a password, or only this computer when none is set."""
    password = os.environ.get("DESK_PASSWORD")
    if password:
        if login and secrets.compare_digest(login.password.encode(), password.encode()):
            return
        raise HTTPException(401, headers={"WWW-Authenticate": "Basic"})
    if request.client.host not in ("127.0.0.1", "::1"):
        raise HTTPException(403)


@app.get("/")
def page():
    return FileResponse(STATIC / "call.html")


@app.get("/desk", dependencies=[Depends(counsellor)])
def desk():
    return FileResponse(STATIC / "desk.html")


@app.get("/api/enquiries", dependencies=[Depends(counsellor)])
def enquiries():
    return store.latest()


def same_site(ws):
    origin = ws.headers.get("origin")
    return origin is None or origin.split("//")[-1] == ws.headers.get("host")


@app.websocket("/call")
async def call_socket(ws: WebSocket):
    if not same_site(ws):
        return await ws.close(1008)
    await ws.accept()
    if app.state.calls >= MAX_CALLS:
        await ws.send_json({"type": "busy"})
        return await ws.close()
    app.state.calls += 1
    began = time.time()
    call = Call(ws.send_bytes, ws.send_json)

    async def from_browser():
        try:
            while True:
                message = await ws.receive()
                if message["type"] == "websocket.disconnect":
                    return
                if message.get("bytes"):
                    await call.hear(message["bytes"][:64000])
                elif message.get("text"):
                    data = json.loads(message["text"])
                    if data.get("type") == "hangup":
                        return
                    if data.get("type") == "say" and str(data.get("text", "")).strip():
                        await call.read(str(data["text"]).strip())
        finally:
            call.done.set()

    try:
        async with call:
            await ws.send_json({"type": "ready"})
            browser = asyncio.create_task(from_browser())
            try:
                await call.listen()
            finally:
                browser.cancel()
    except WebSocketDisconnect:
        pass
    except Exception:
        log.exception("call failed")
        call.reason = "technical problem"
    finally:
        app.state.calls -= 1
        if call.lines or call.enquiry.data:
            store.save(call, time.time() - began)
        try:
            await ws.send_json({"type": "ended", "reason": call.reason, "record": call.enquiry.view()})
            await ws.close()
        except Exception:
            pass                                 # the browser is already gone


app.mount("/static", StaticFiles(directory=STATIC), name="static")
