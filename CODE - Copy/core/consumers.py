import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async


class DashboardConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.group_name = "dashboard"
        await self.channel_layer.group_add(
            self.group_name,
            self.channel_name
        )
        await self.accept()

        # Send KPIs immediately on connect
        kpis = await self.get_kpis()
        await self.send(text_data=json.dumps({
            "type": "kpi_update",
            "data": kpis
        }))

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(
            self.group_name,
            self.channel_name
        )

    async def receive(self, text_data):
        data = json.loads(text_data)
        if data.get("type") == "ping":
            await self.send(text_data=json.dumps({"type": "pong"}))

    async def kpi_update(self, event):
        await self.send(text_data=json.dumps({
            "type": "kpi_update",
            "data": event["data"]
        }))

    async def trip_update(self, event):
        await self.send(text_data=json.dumps({
            "type": "trip_update",
            "data": event["data"]
        }))

    async def vehicle_update(self, event):
        await self.send(text_data=json.dumps({
            "type": "vehicle_update",
            "data": event["data"]
        }))

    @database_sync_to_async
    def get_kpis(self):
        # ← Import INSIDE the method (lazy import), not at top of file
        from .models import Vehicle, Trip, Driver

        total = Vehicle.objects.count()
        active = Vehicle.objects.filter(status="ON_TRIP").count()
        in_shop = Vehicle.objects.filter(status="IN_SHOP").count()
        available = Vehicle.objects.filter(status="AVAILABLE").count()
        pending = Trip.objects.filter(status="DRAFT").count()
        drivers = Driver.objects.count()

        return {
            "active_fleet": active,
            "in_shop": in_shop,
            "available": available,
            "utilization_rate": round((active / total) * 100, 2) if total > 0 else 0,
            "pending_cargo": pending,
            "total_vehicles": total,
            "total_drivers": drivers,
        }
