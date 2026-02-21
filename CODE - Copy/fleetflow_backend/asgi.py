import os

# ← THIS MUST BE FIRST before any Django imports
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "fleetflow_backend.settings")

from django.core.asgi import get_asgi_application
from channels.routing import ProtocolTypeRouter, URLRouter
from channels.auth import AuthMiddlewareStack
import core.routing  # ← Now this comes AFTER settings are configured

application = ProtocolTypeRouter({
    "http": get_asgi_application(),
    "websocket": AuthMiddlewareStack(
        URLRouter(
            core.routing.websocket_urlpatterns
        )
    ),
})
