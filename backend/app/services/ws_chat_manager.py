"""Workspace WebSocket connection, distributed Pub/Sub broadcast, and presence manager."""
from __future__ import annotations

import asyncio
from collections import defaultdict
from dataclasses import dataclass
import json
import logging
from typing import Any
import uuid

from fastapi import WebSocket

from app.services.cache_service import cache

logger = logging.getLogger(__name__)


@dataclass
class _ClientConnection:
    websocket: WebSocket
    user_id: str
    email: str
    name: str


class WorkspaceChatManager:
    """Manage room-scoped WebSocket connections with Redis Pub/Sub + in-memory fallback."""

    _PRESENCE_TTL_SECONDS = 120

    def __init__(self) -> None:
        self._instance_id = uuid.uuid4().hex
        self._rooms: dict[str, list[_ClientConnection]] = defaultdict(list)
        self._lock = asyncio.Lock()
        self._pubsub_client: Any = None
        self._pubsub: Any = None
        self._subscriber_task: asyncio.Task[None] | None = None

    @staticmethod
    def _room_channel(workspace_id: str) -> str:
        return f"ws:room:{workspace_id}"

    @staticmethod
    def _presence_key(workspace_id: str, instance_id: str, user_id: str) -> str:
        return f"ws:presence:{workspace_id}:{instance_id}:{user_id}"

    def _presence_locked(self, workspace_id: str) -> dict[str, dict[str, str]]:
        seen: dict[str, dict[str, str]] = {}
        for conn in self._rooms.get(workspace_id, ()):
            if conn.user_id not in seen:
                seen[conn.user_id] = {
                    "user_id": conn.user_id,
                    "email": conn.email,
                    "name": conn.name,
                }
        return seen

    async def init(self) -> None:
        """Start shared Redis Pub/Sub listener when Redis is active."""
        if self._subscriber_task is not None and not self._subscriber_task.done():
            return
        client = cache.create_pubsub_client()
        if client is None:
            return
        try:
            pubsub = client.pubsub()
            await pubsub.psubscribe(cache._prefixed("ws:room:*"))
            self._pubsub_client = client
            self._pubsub = pubsub
            self._subscriber_task = asyncio.create_task(self._subscriber_loop())
            logger.info("WorkspaceChatManager subscribed to Redis Pub/Sub (%s).", self._instance_id[:8])
        except Exception as exc:
            logger.warning("Redis Pub/Sub setup failed (%s); using local WebSocket rooms only.", type(exc).__name__)
            try:
                await client.aclose()
            except Exception:
                pass
            self._pubsub = None
            self._pubsub_client = None

    async def close(self) -> None:
        """Stop Redis Pub/Sub listener and clean up instance presence keys."""
        task = self._subscriber_task
        self._subscriber_task = None
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

        pubsub = self._pubsub
        self._pubsub = None
        if pubsub is not None:
            try:
                await pubsub.punsubscribe()
            except Exception:
                pass
            try:
                await pubsub.aclose()
            except Exception:
                pass

        client = self._pubsub_client
        self._pubsub_client = None
        if client is not None:
            try:
                await client.aclose()
            except Exception:
                pass

        redis_client = cache.get_redis_client()
        if redis_client is not None:
            try:
                pattern = cache._prefixed(f"ws:presence:*:{self._instance_id}:*")
                stale_keys = [k async for k in redis_client.scan_iter(match=pattern, count=100)]
                if stale_keys:
                    await redis_client.delete(*stale_keys)
            except Exception:
                pass

    async def _subscriber_loop(self) -> None:
        while True:
            pubsub = self._pubsub
            if pubsub is None:
                break
            try:
                msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if msg and msg.get("type") == "pmessage":
                    raw_data = msg.get("data")
                    if isinstance(raw_data, str):
                        envelope = json.loads(raw_data)
                        if (
                            isinstance(envelope, dict)
                            and envelope.get("origin") != self._instance_id
                            and isinstance(envelope.get("workspace_id"), str)
                            and isinstance(envelope.get("payload"), dict)
                        ):
                            await self._deliver_local(envelope["workspace_id"], envelope["payload"])
                await asyncio.sleep(0)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("Redis Pub/Sub listener error (%s); retrying shortly.", type(exc).__name__)
                await asyncio.sleep(2.0)
                try:
                    new_client = cache.create_pubsub_client()
                    if new_client is None:
                        break
                    old_pubsub = self._pubsub
                    old_client = self._pubsub_client
                    new_pubsub = new_client.pubsub()
                    await new_pubsub.psubscribe(cache._prefixed("ws:room:*"))
                    self._pubsub_client = new_client
                    self._pubsub = new_pubsub
                    if old_pubsub is not None:
                        try:
                            await old_pubsub.aclose()
                        except Exception:
                            pass
                    if old_client is not None:
                        try:
                            await old_client.aclose()
                        except Exception:
                            pass
                except asyncio.CancelledError:
                    raise
                except Exception:
                    pass

    async def touch_presence(self, workspace_id: str, user_id: str, email: str, name: str) -> None:
        if cache.backend_mode != "redis":
            return
        await cache.set_json(
            self._presence_key(workspace_id, self._instance_id, user_id),
            {"user_id": user_id, "email": email, "name": name},
            ttl_seconds=self._PRESENCE_TTL_SECONDS,
        )

    async def get_online_users(self, workspace_id: str) -> list[dict[str, str]]:
        async with self._lock:
            merged = self._presence_locked(workspace_id)

        redis_client = cache.get_redis_client()
        if redis_client is not None:
            try:
                pattern = cache._prefixed(f"ws:presence:{workspace_id}:*")
                keys = [k async for k in redis_client.scan_iter(match=pattern, count=100)]
                if keys:
                    values = await redis_client.mget(keys)
                    for raw in values:
                        if not raw:
                            continue
                        try:
                            entry = json.loads(raw)
                            uid = entry.get("user_id")
                            if isinstance(uid, str) and uid not in merged:
                                merged[uid] = {
                                    "user_id": uid,
                                    "email": str(entry.get("email") or ""),
                                    "name": str(entry.get("name") or ""),
                                }
                        except Exception:
                            continue
            except Exception as exc:
                cache._handle_redis_error("presence_scan", exc)

        return list(merged.values())

    async def connect(
        self,
        workspace_id: str,
        websocket: WebSocket,
        user_id: str,
        email: str,
        name: str,
    ) -> list[dict[str, str]]:
        await websocket.accept()
        async with self._lock:
            self._rooms[workspace_id].append(
                _ClientConnection(websocket=websocket, user_id=user_id, email=email, name=name)
            )
        await self.touch_presence(workspace_id, user_id, email, name)
        online = await self.get_online_users(workspace_id)
        await self.broadcast(workspace_id, {"type": "presence", "online_users": online})
        return online

    async def disconnect(self, workspace_id: str, websocket: WebSocket) -> None:
        removed_user_id: str | None = None
        still_local_for_user = False
        async with self._lock:
            room = self._rooms.get(workspace_id)
            if not room:
                return
            kept: list[_ClientConnection] = []
            for conn in room:
                if conn.websocket is websocket:
                    removed_user_id = conn.user_id
                else:
                    kept.append(conn)
            if removed_user_id is not None:
                still_local_for_user = any(c.user_id == removed_user_id for c in kept)
            if not kept:
                self._rooms.pop(workspace_id, None)
            else:
                self._rooms[workspace_id] = kept

        if removed_user_id and not still_local_for_user and cache.backend_mode == "redis":
            await cache.delete(self._presence_key(workspace_id, self._instance_id, removed_user_id))

        online = await self.get_online_users(workspace_id)
        if online or cache.backend_mode == "redis":
            await self.broadcast(workspace_id, {"type": "presence", "online_users": online})

    async def get_online_user_ids(self, workspace_id: str) -> list[str]:
        return [user["user_id"] for user in await self.get_online_users(workspace_id)]

    async def _deliver_local(
        self,
        workspace_id: str,
        payload: dict[str, Any],
        exclude_websocket: WebSocket | None = None,
    ) -> None:
        async with self._lock:
            targets = [
                conn.websocket
                for conn in self._rooms.get(workspace_id, ())
                if conn.websocket is not exclude_websocket
            ]
        stale: list[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_json(payload)
            except Exception:
                stale.append(ws)
        if stale:
            async with self._lock:
                room = self._rooms.get(workspace_id)
                if room:
                    stale_set = set(stale)
                    self._rooms[workspace_id] = [c for c in room if c.websocket not in stale_set]
                    if not self._rooms[workspace_id]:
                        self._rooms.pop(workspace_id, None)

    async def broadcast(
        self,
        workspace_id: str,
        payload: dict[str, Any],
        exclude_websocket: WebSocket | None = None,
    ) -> None:
        await self._deliver_local(workspace_id, payload, exclude_websocket=exclude_websocket)
        await cache.publish(
            self._room_channel(workspace_id),
            {
                "origin": self._instance_id,
                "workspace_id": workspace_id,
                "payload": payload,
            },
        )


chat_manager = WorkspaceChatManager()
