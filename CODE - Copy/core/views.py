from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from django.utils import timezone
from .models import Vehicle, Driver, Trip, MaintenanceLog, FuelLog, UserProfile
from .serializers import (
    VehicleSerializer,
    DriverSerializer,
    TripSerializer,
    TripStatusUpdateSerializer,
    MaintenanceLogSerializer,
    FuelLogSerializer,
    UserProfileSerializer,
    DashboardSummarySerializer,
)

from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync

def broadcast_kpi_update():
    """Call this whenever trip/vehicle status changes."""
    from .models import Vehicle, Trip, Driver
    channel_layer = get_channel_layer()
    total = Vehicle.objects.count()
    active = Vehicle.objects.filter(status="ON_TRIP").count()
    in_shop = Vehicle.objects.filter(status="IN_SHOP").count()
    available = Vehicle.objects.filter(status="AVAILABLE").count()
    pending = Trip.objects.filter(status="DRAFT").count()
    drivers = Driver.objects.count()

    kpis = {
        "active_fleet": active,
        "in_shop": in_shop,
        "available": available,
        "utilization_rate": round((active / total) * 100, 2) if total > 0 else 0,
        "pending_cargo": pending,
        "total_vehicles": total,
        "total_drivers": drivers,
    }

    async_to_sync(channel_layer.group_send)(
        "dashboard",
        {
            "type": "kpi_update",
            "data": kpis
        }
    )

# ─────────────────────────────────────────
# VEHICLE VIEWSET
# ─────────────────────────────────────────
class VehicleViewSet(viewsets.ModelViewSet):
    queryset = Vehicle.objects.all().order_by("-created_at")
    serializer_class = VehicleSerializer

    @action(detail=True, methods=["post"], url_path="retire")
    def retire_vehicle(self, request, pk=None):
        """Manually retire a vehicle."""
        vehicle = self.get_object()
        if vehicle.status == Vehicle.VehicleStatus.ON_TRIP:
            return Response(
                {"error": "Cannot retire a vehicle that is currently ON TRIP."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        vehicle.status = Vehicle.VehicleStatus.RETIRED
        vehicle.save()
        return Response({"message": f"Vehicle {vehicle.license_plate} retired."})

    @action(detail=True, methods=["post"], url_path="set-available")
    def set_available(self, request, pk=None):
        """Manually mark vehicle as available."""
        vehicle = self.get_object()
        vehicle.status = Vehicle.VehicleStatus.AVAILABLE
        vehicle.save()
        return Response({"message": f"Vehicle {vehicle.license_plate} set to AVAILABLE."})

    @action(detail=False, methods=["get"], url_path="available")
    def available_vehicles(self, request):
        """Return only AVAILABLE vehicles (for Dispatcher dropdown)."""
        vehicles = Vehicle.objects.filter(
            status=Vehicle.VehicleStatus.AVAILABLE
        )
        serializer = self.get_serializer(vehicles, many=True)
        return Response(serializer.data)


# ─────────────────────────────────────────
# DRIVER VIEWSET
# ─────────────────────────────────────────
class DriverViewSet(viewsets.ModelViewSet):
    queryset = Driver.objects.all().order_by("-created_at")
    serializer_class = DriverSerializer

    @action(detail=True, methods=["post"], url_path="suspend")
    def suspend_driver(self, request, pk=None):
        """Suspend a driver."""
        driver = self.get_object()
        driver.status = Driver.DriverStatus.SUSPENDED
        driver.save()
        return Response({"message": f"Driver {driver.full_name} suspended."})

    @action(detail=True, methods=["post"], url_path="activate")
    def activate_driver(self, request, pk=None):
        """Set driver to ON_DUTY."""
        driver = self.get_object()
        driver.status = Driver.DriverStatus.ON_DUTY
        driver.save()
        return Response({"message": f"Driver {driver.full_name} set to ON DUTY."})

    @action(detail=False, methods=["get"], url_path="available")
    def available_drivers(self, request):
        """Return drivers who are ON_DUTY and have valid license (for Dispatcher)."""
        today = timezone.now().date()
        drivers = Driver.objects.filter(
            status=Driver.DriverStatus.ON_DUTY,
            license_expiry__gte=today,
        )
        serializer = self.get_serializer(drivers, many=True)
        return Response(serializer.data)


# ─────────────────────────────────────────
# TRIP VIEWSET
# ─────────────────────────────────────────
class TripViewSet(viewsets.ModelViewSet):
    queryset = Trip.objects.all().order_by("-created_at")
    serializer_class = TripSerializer

    def perform_create(self, serializer):
        """Save trip and set created_by to current user."""
        serializer.save(created_by=self.request.user)

    @action(detail=True, methods=["post"], url_path="dispatch")
    def dispatch_trip(self, request, pk=None):
        """
        DRAFT → DISPATCHED
        - Set vehicle.status = ON_TRIP
        - Set driver.status = ON_DUTY
        - Record actual_start_time and start_odometer
        """
        trip = self.get_object()

        if trip.status != Trip.TripStatus.DRAFT:
            return Response(
                {"error": f"Only DRAFT trips can be dispatched. Current: {trip.status}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Re-validate vehicle and driver availability
        if trip.vehicle.status != Vehicle.VehicleStatus.AVAILABLE:
            return Response(
                {"error": f"Vehicle {trip.vehicle.license_plate} is no longer available."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not trip.driver.is_license_valid:
            return Response(
                {"error": f"Driver {trip.driver.full_name} license has expired."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Update trip
        trip.status = Trip.TripStatus.DISPATCHED
        trip.actual_start_time = timezone.now()
        trip.start_odometer_km = trip.vehicle.odometer_km
        trip.save()

        # Update vehicle and driver status
        trip.vehicle.status = Vehicle.VehicleStatus.ON_TRIP
        trip.vehicle.save()
        broadcast_kpi_update() 

        return Response({"message": f"Trip #{trip.id} dispatched successfully."})

    @action(detail=True, methods=["post"], url_path="complete")
    def complete_trip(self, request, pk=None):
        """
        DISPATCHED → COMPLETED
        - Set vehicle.status = AVAILABLE
        - Update vehicle.odometer_km with end_odometer
        - Record actual_end_time
        """
        trip = self.get_object()

        if trip.status != Trip.TripStatus.DISPATCHED:
            return Response(
                {"error": f"Only DISPATCHED trips can be completed. Current: {trip.status}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        end_odometer = request.data.get("end_odometer_km")
        if not end_odometer:
            return Response(
                {"error": "end_odometer_km is required to complete a trip."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        end_odometer = float(end_odometer)

        if end_odometer < float(trip.start_odometer_km or 0):
            return Response(
                {"error": "end_odometer_km cannot be less than start_odometer_km."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Update trip
        trip.status = Trip.TripStatus.COMPLETED
        trip.actual_end_time = timezone.now()
        trip.end_odometer_km = end_odometer
        trip.save()

        # Update vehicle odometer and free it
        trip.vehicle.odometer_km = end_odometer
        trip.vehicle.status = Vehicle.VehicleStatus.AVAILABLE
        trip.vehicle.save()
        broadcast_kpi_update() 

        return Response({"message": f"Trip #{trip.id} completed. Vehicle {trip.vehicle.license_plate} is now AVAILABLE."})

    @action(detail=True, methods=["post"], url_path="cancel")
    def cancel_trip(self, request, pk=None):
        """
        DRAFT or DISPATCHED → CANCELLED
        - Free vehicle and driver if was DISPATCHED
        """
        trip = self.get_object()

        if trip.status in [Trip.TripStatus.COMPLETED, Trip.TripStatus.CANCELLED]:
            return Response(
                {"error": f"Cannot cancel a {trip.status} trip."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # If trip was dispatched, free vehicle
        if trip.status == Trip.TripStatus.DISPATCHED:
            trip.vehicle.status = Vehicle.VehicleStatus.AVAILABLE
            trip.vehicle.save()

        trip.status = Trip.TripStatus.CANCELLED
        trip.save()
        broadcast_kpi_update() 

        return Response({"message": f"Trip #{trip.id} cancelled."})


# ─────────────────────────────────────────
# MAINTENANCE LOG VIEWSET
# ─────────────────────────────────────────
class MaintenanceLogViewSet(viewsets.ModelViewSet):
    queryset = MaintenanceLog.objects.all().order_by("-created_at")
    serializer_class = MaintenanceLogSerializer

    def perform_create(self, serializer):
        """
        When maintenance is created:
        - Auto-set vehicle status to IN_SHOP
        """
        maintenance = serializer.save()
        vehicle = maintenance.vehicle
        vehicle.status = Vehicle.VehicleStatus.IN_SHOP
        vehicle.save()
        broadcast_kpi_update() 

    @action(detail=True, methods=["post"], url_path="close")
    def close_maintenance(self, request, pk=None):
        """
        Close a maintenance log → vehicle back to AVAILABLE
        """
        log = self.get_object()

        if log.status == MaintenanceLog.MaintenanceStatus.COMPLETED:
            return Response(
                {"error": "Maintenance log is already completed."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        log.status = MaintenanceLog.MaintenanceStatus.COMPLETED
        log.save()

        # Free the vehicle
        log.vehicle.status = Vehicle.VehicleStatus.AVAILABLE
        log.vehicle.save()

        return Response({
            "message": f"Maintenance closed. Vehicle {log.vehicle.license_plate} is now AVAILABLE."
        })


# ─────────────────────────────────────────
# FUEL LOG VIEWSET
# ─────────────────────────────────────────
class FuelLogViewSet(viewsets.ModelViewSet):
    queryset = FuelLog.objects.all().order_by("-date")
    serializer_class = FuelLogSerializer


# ─────────────────────────────────────────
# USER PROFILE VIEWSET
# ─────────────────────────────────────────
class UserProfileViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = UserProfile.objects.all()
    serializer_class = UserProfileSerializer


# ─────────────────────────────────────────
# DASHBOARD SUMMARY VIEW
# ─────────────────────────────────────────
from rest_framework.views import APIView

class DashboardSummaryView(APIView):
    def get(self, request):
        total_vehicles = Vehicle.objects.count()
        active_fleet = Vehicle.objects.filter(
            status=Vehicle.VehicleStatus.ON_TRIP
        ).count()
        in_shop = Vehicle.objects.filter(
            status=Vehicle.VehicleStatus.IN_SHOP
        ).count()
        available = Vehicle.objects.filter(
            status=Vehicle.VehicleStatus.AVAILABLE
        ).count()
        pending_cargo = Trip.objects.filter(
            status=Trip.TripStatus.DRAFT
        ).count()
        total_drivers = Driver.objects.count()

        utilization_rate = (
            round((active_fleet / total_vehicles) * 100, 2)
            if total_vehicles > 0 else 0
        )

        data = {
            "active_fleet": active_fleet,
            "in_shop": in_shop,
            "available": available,
            "utilization_rate": utilization_rate,
            "pending_cargo": pending_cargo,
            "total_vehicles": total_vehicles,
            "total_drivers": total_drivers,
        }

        serializer = DashboardSummarySerializer(data)
        return Response(serializer.data)
