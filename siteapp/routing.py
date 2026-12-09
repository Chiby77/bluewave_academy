from django.urls import re_path
from . import consumers

websocket_urlpatterns = [
    re_path(r'ws/notifications/$', consumers.NotificationConsumer.as_asgi()),
    re_path(r'ws/chat/(?P<classroom_slug>[\w-]+)/$', consumers.ChatConsumer.as_asgi()),
    re_path(r'ws/live/(?P<room_code>[\w-]+)/$', consumers.LiveRoomConsumer.as_asgi()),
]