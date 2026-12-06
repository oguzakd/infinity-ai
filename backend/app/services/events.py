from __future__ import annotations

import asyncio
import secrets
import time
from dataclasses import dataclass

from fastapi import WebSocket
from starlette.websockets import WebSocketDisconnect


@dataclass(frozen=True)
class Ticket:
    user_id: str
    organization_id: str
    expires_at: float


class WebSocketTicketStore:
    def __init__(self, ttl_seconds: int = 60):
        self.ttl_seconds = ttl_seconds
        self._tickets: dict[str, Ticket] = {}
        self._lock = asyncio.Lock()

    async def issue(self, user_id: str, organization_id: str) -> tuple[str, int]:
        token = secrets.token_urlsafe(32)
        async with self._lock:
            self._tickets[token] = Ticket(user_id, organization_id, time.monotonic() + self.ttl_seconds)
        return token, self.ttl_seconds

    async def consume(self, token: str | None) -> Ticket | None:
        if not token: return None
        async with self._lock:
            ticket = self._tickets.pop(token, None)
        if not ticket or ticket.expires_at < time.monotonic(): return None
        return ticket


class EventConnections:
    def __init__(self):
        self._connections: dict[WebSocket, tuple[str, str]] = {}
        self._lock = asyncio.Lock()

    async def connect(self, socket: WebSocket, user_id: str, organization_id: str) -> None:
        await socket.accept()
        async with self._lock:
            self._connections[socket] = (user_id, organization_id)

    async def disconnect(self, socket: WebSocket) -> None:
        async with self._lock:
            self._connections.pop(socket, None)

    async def publish_user(self, user_id: str, organization_id: str, event: dict) -> int:
        async with self._lock:
            sockets = [socket for socket, owner in self._connections.items()
                       if owner == (user_id, organization_id)]
        sent = 0
        for socket in sockets:
            try:
                await socket.send_json(event)
                sent += 1
            except (WebSocketDisconnect, RuntimeError):
                await self.disconnect(socket)
        return sent


ticket_store = WebSocketTicketStore()
event_connections = EventConnections()
