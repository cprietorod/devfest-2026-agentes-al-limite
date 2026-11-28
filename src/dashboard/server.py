"""Servidor FastAPI del dashboard en vivo (POST /ingest, WS /events, static/)."""

from __future__ import annotations

from collections import deque
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles

from telemetry.events import TelemetryEvent

STATIC_DIR = Path(__file__).resolve().parent / "static"
BUFFER_SIZE = 500


class EventHub:
    """Búfer circular + difusión por WebSocket a navegadores conectados."""

    def __init__(self, maxlen: int = BUFFER_SIZE) -> None:
        self.buffer: deque[dict[str, Any]] = deque(maxlen=maxlen)
        self.clients: set[WebSocket] = set()

    async def publish(self, event: dict[str, Any]) -> None:
        self.buffer.append(event)
        stale: list[WebSocket] = []
        for ws in list(self.clients):
            try:
                await ws.send_json(event)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.clients.discard(ws)

    async def reset(self) -> None:
        self.buffer.clear()
        payload = {"type": "demo.reset", "attrs": {}}
        stale: list[WebSocket] = []
        for ws in list(self.clients):
            try:
                await ws.send_json(payload)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.clients.discard(ws)


def create_app() -> FastAPI:
    app = FastAPI(title="Agentes al Límite - Dashboard", docs_url=None, redoc_url=None)
    hub = EventHub()
    app.state.hub = hub

    @app.get("/healthz")
    async def healthz() -> dict[str, Any]:
        return {
            "status": "ok",
            "buffered": len(hub.buffer),
            "clients": len(hub.clients),
        }

    @app.post("/ingest")
    async def ingest(payload: dict[str, Any]) -> dict[str, Any]:
        try:
            event = TelemetryEvent.from_dict(payload)
        except (KeyError, TypeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=f"Evento inválido: {exc}") from exc
        data = event.to_dict()
        await hub.publish(data)
        return {"accepted": True, "seq": event.seq}

    @app.post("/reset")
    async def reset() -> dict[str, bool]:
        await hub.reset()
        return {"reset": True}

    @app.websocket("/events")
    async def events_ws(websocket: WebSocket) -> None:
        await websocket.accept()
        hub.clients.add(websocket)
        try:
            for item in list(hub.buffer):
                await websocket.send_json(item)
            while True:
                await websocket.receive_text()
        except WebSocketDisconnect:
            pass
        finally:
            hub.clients.discard(websocket)

    if STATIC_DIR.exists():
        app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("dashboard.server:app", host="127.0.0.1", port=8000, workers=1)
