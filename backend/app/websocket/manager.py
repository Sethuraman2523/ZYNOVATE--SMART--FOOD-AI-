"""WebSocket connection manager for real-time store updates."""

import asyncio
from datetime import datetime, timezone
from typing import Any, Dict, List, Set

from fastapi import WebSocket

from app.core.logging import get_logger

logger = get_logger(__name__)


class WebSocketManager:
    """Manages connected WebSocket clients and broadcasts structured events."""

    def __init__(self) -> None:
        self._connections: Set[WebSocket] = set()
        self._channels: Dict[str, Set[WebSocket]] = {}
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket, channel: str = "all") -> None:
        await websocket.accept()
        async with self._lock:
            self._connections.add(websocket)
            self._channels.setdefault(channel, set()).add(websocket)
        logger.info("WebSocket client connected (channel=%s, total=%d)", channel, len(self._connections))

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            self._connections.discard(websocket)
            for sockets in self._channels.values():
                sockets.discard(websocket)
        logger.info("WebSocket client disconnected (total=%d)", len(self._connections))

    async def broadcast(
        self,
        event_type: str,
        data: Dict[str, Any],
        channel: str = "all",
    ) -> None:
        """Broadcast an event payload to clients on the specified channel and 'all'."""
        message = {
            "event": event_type,
            "channel": channel,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "data": data,
        }

        async with self._lock:
            if channel == "all":
                targets: List[WebSocket] = list(self._connections)
            else:
                targets = list(self._channels.get("all", set()) | self._channels.get(channel, set()))

        stale: List[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_json(message)
            except Exception:
                stale.append(ws)

        if stale:
            async with self._lock:
                for ws in stale:
                    self._connections.discard(ws)
                    for sockets in self._channels.values():
                        sockets.discard(ws)

    def broadcast_sync(
        self,
        event_type: str,
        data: Dict[str, Any],
        channel: str = "all",
    ) -> None:
        """Fire-and-forget wrapper usable from synchronous FastAPI routes or scheduler jobs."""
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(self.broadcast(event_type, data, channel))
        except RuntimeError:
            # No running event loop (e.g., synchronous unit test context or CLI job)
            if not self._connections:
                return
            try:
                asyncio.run(self.broadcast(event_type, data, channel))
            except Exception as exc:
                logger.debug("Skipping sync WebSocket broadcast outside loop: %s", exc)

    @property
    def active_connections_count(self) -> int:
        return len(self._connections)


ws_manager = WebSocketManager()
