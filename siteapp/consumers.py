import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from django.contrib.auth import get_user_model
from django.utils import timezone

User = get_user_model()


class NotificationConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.user = self.scope["user"]
        if self.user.is_authenticated:
            self.user_group_name = f"user_{self.user.id}"
            await self.channel_layer.group_add(self.user_group_name, self.channel_name)
            await self.accept()

    async def disconnect(self, close_code):
        if hasattr(self, "user_group_name"):
            await self.channel_layer.group_discard(self.user_group_name, self.channel_name)

    async def send_notification(self, event):
        await self.send(text_data=json.dumps({
            "type": "notification",
            "message": event["message"],
            "title": event.get("title", "Notification"),
            "url": event.get("url"),
            "timestamp": timezone.now().isoformat()
        }))


class ChatConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.classroom_slug = self.scope["url_route"]["kwargs"]["classroom_slug"]
        self.chat_group_name = f"chat_{self.classroom_slug}"
        self.user = self.scope["user"]

        if self.user.is_authenticated:
            await self.channel_layer.group_add(self.chat_group_name, self.channel_name)
            await self.accept()

    async def disconnect(self, close_code):
        if hasattr(self, "chat_group_name"):
            await self.channel_layer.group_discard(self.chat_group_name, self.channel_name)

    async def receive(self, text_data):
        text_data_json = json.loads(text_data)
        message = text_data_json["message"]

        await self.channel_layer.group_send(
            self.chat_group_name,
            {
                "type": "chat_message",
                "message": message,
                "username": self.user.get_full_name() or self.user.username,
                "user_id": self.user.id,
                "timestamp": timezone.now().isoformat()
            }
        )

    async def chat_message(self, event):
        await self.send(text_data=json.dumps({
            "type": "chat",
            "message": event["message"],
            "username": event["username"],
            "user_id": event["user_id"],
            "timestamp": event["timestamp"]
        }))

# =============================================================================
# LIVE CLASSES — WebRTC signalling (mesh). Media flows peer-to-peer; the server
# only relays offers / answers / ICE candidates, chat and room state.
# =============================================================================

class LiveRoomConsumer(AsyncWebsocketConsumer):
    MAX_MESSAGE = 64 * 1024

    async def connect(self):
        self.user = self.scope["user"]
        self.room_code = self.scope["url_route"]["kwargs"]["room_code"]
        self.group = f"live_{self.room_code}"
        if not self.user.is_authenticated:
            await self.close(code=4401)
            return
        info = await self._session_info()
        if not info:
            await self.close(code=4403)
            return
        self.is_host = info["is_host"]
        self.session_id = info["id"]
        self.display_name = self.user.get_full_name() or self.user.username
        await self.channel_layer.group_add(self.group, self.channel_name)
        await self.accept()
        await self.send(text_data=json.dumps({
            "type": "welcome", "peer": self.channel_name, "isHost": self.is_host,
        }))

    async def disconnect(self, code):
        if hasattr(self, "group"):
            await self.channel_layer.group_send(self.group, {
                "type": "room.event", "payload": {"type": "peer-left", "peer": self.channel_name},
                "sender": self.channel_name,
            })
            await self.channel_layer.group_discard(self.group, self.channel_name)
            await self._touch_attendance()

    async def receive(self, text_data=None, bytes_data=None):
        if not text_data or len(text_data) > self.MAX_MESSAGE:
            return
        try:
            msg = json.loads(text_data)
        except ValueError:
            return
        kind = msg.get("type")
        me = {"peer": self.channel_name, "userId": self.user.id, "name": self.display_name, "isHost": self.is_host}

        if kind == "join":
            await self._broadcast({"type": "peer-joined", **me, "state": msg.get("state", {})})
        elif kind == "signal":
            to = str(msg.get("to", ""))
            if to and to != self.channel_name and len(to) < 200:
                await self.channel_layer.send(to, {
                    "type": "room.direct", "payload": {"type": "signal", "from": self.channel_name,
                                                       "name": self.display_name, "isHost": self.is_host,
                                                       "data": msg.get("data")},
                })
        elif kind == "hello":  # reply to a newcomer so they learn our name/state
            to = str(msg.get("to", ""))
            if to and len(to) < 200:
                await self.channel_layer.send(to, {"type": "room.direct", "payload": {
                    "type": "hello", "from": self.channel_name, **me, "state": msg.get("state", {})}})
        elif kind == "chat":
            text = str(msg.get("text", ""))[:2000].strip()
            if text:
                await self._broadcast({"type": "chat", **me, "text": text, "ts": timezone.now().isoformat()}, include_self=True)
        elif kind == "state":
            await self._broadcast({"type": "state", "peer": self.channel_name, "state": msg.get("state", {})})
        elif kind == "reaction":
            emoji = str(msg.get("emoji", ""))[:8]
            await self._broadcast({"type": "reaction", **me, "emoji": emoji}, include_self=True)
        elif kind in ("mute-all", "kick", "end", "lower-hands", "spotlight") and self.is_host:
            payload = {"type": kind, "by": self.display_name}
            if kind in ("kick", "spotlight"):
                payload["peer"] = str(msg.get("peer", ""))[:200]
            await self._broadcast(payload, include_self=kind == "spotlight")
            if kind == "end":
                await self._end_session()

    async def _broadcast(self, payload, include_self=False):
        await self.channel_layer.group_send(self.group, {
            "type": "room.event", "payload": payload, "sender": None if include_self else self.channel_name,
        })

    async def room_event(self, event):
        if event.get("sender") and event["sender"] == self.channel_name:
            return
        await self.send(text_data=json.dumps(event["payload"]))

    async def room_direct(self, event):
        await self.send(text_data=json.dumps(event["payload"]))

    async def room_ended(self, event):
        await self.send(text_data=json.dumps({"type": "end", "by": "host"}))

    @database_sync_to_async
    def _session_info(self):
        from .models import LiveSession
        s = LiveSession.objects.filter(room_code=self.room_code).first()
        if not s or s.status == "cancelled" or not s.can_join(self.user):
            return None
        return {"id": s.id, "is_host": s.is_host(self.user)}

    @database_sync_to_async
    def _touch_attendance(self):
        from .models import SessionAttendance
        SessionAttendance.objects.filter(session_id=getattr(self, "session_id", None), user=self.user).update(
            last_seen=timezone.now())

    @database_sync_to_async
    def _end_session(self):
        from .models import LiveSession
        LiveSession.objects.filter(id=self.session_id).update(status="ended", ended_at=timezone.now())
