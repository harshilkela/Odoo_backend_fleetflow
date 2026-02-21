from rest_framework import serializers
from django.utils import timezone
from .models import Vehicle, Driver, Trip, MaintenanceLog, FuelLog, UserProfile


class VehicleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Vehicle
        fields = "__all__"
        read_only_fields = ["created_at", "updated_at"]


class DriverSerializer(serializers.ModelSerializer):
    is_license_valid = serializers.ReadOnlyField()  # exposes the property from model

    class Meta:
        model = Driver
        fields = "__all__"
        read_only_fields = ["created_at", "updated_at", "is_license_valid"]


class TripSerializer(serializers.ModelSerializer):
    distance_km = serializers.ReadOnlyField()  # exposes the property from model

    class Meta:
        model = Trip
        fields = "__all__"
        read_only_fields = ["created_at", "updated_at", "distance_km"]

    def validate(self, data):
        vehicle = data.get("vehicle")
        driver = data.get("driver")
        cargo_weight = data.get("cargo_weight_kg")

        # Rule 1: Cargo weight must not exceed vehicle max load
        if vehicle and cargo_weight:
            if cargo_weight > vehicle.max_load_kg:
                raise serializers.ValidationError(
                    f"Cargo weight ({cargo_weight} kg) exceeds vehicle max load ({vehicle.max_load_kg} kg)."
                )

        # Rule 2: Vehicle must be AVAILABLE
        if vehicle:
            if vehicle.status != Vehicle.VehicleStatus.AVAILABLE:
                raise serializers.ValidationError(
                    f"Vehicle '{vehicle.license_plate}' is not available. Current status: {vehicle.status}."
                )

        # Rule 3: Driver license must not be expired
        if driver:
            if not driver.is_license_valid:
                raise serializers.ValidationError(
                    f"Driver '{driver.full_name}' has an expired license (expired: {driver.license_expiry})."
                )

        # Rule 4: Driver must not be suspended
        if driver:
            if driver.status == Driver.DriverStatus.SUSPENDED:
                raise serializers.ValidationError(
                    f"Driver '{driver.full_name}' is suspended and cannot be assigned."
                )

        return data


class TripStatusUpdateSerializer(serializers.ModelSerializer):
    """Used only for updating trip lifecycle status."""
    class Meta:
        model = Trip
        fields = ["status", "actual_start_time", "actual_end_time",
                  "start_odometer_km", "end_odometer_km"]

    def validate_status(self, value):
        instance = self.instance
        if not instance:
            return value

        current = instance.status
        allowed_transitions = {
            Trip.TripStatus.DRAFT: [
                Trip.TripStatus.DISPATCHED,
                Trip.TripStatus.CANCELLED,
            ],
            Trip.TripStatus.DISPATCHED: [
                Trip.TripStatus.COMPLETED,
                Trip.TripStatus.CANCELLED,
            ],
            Trip.TripStatus.COMPLETED: [],
            Trip.TripStatus.CANCELLED: [],
        }

        if value not in allowed_transitions.get(current, []):
            raise serializers.ValidationError(
                f"Cannot move trip from '{current}' to '{value}'."
            )
        return value


class MaintenanceLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = MaintenanceLog
        fields = "__all__"
        read_only_fields = ["created_at", "updated_at"]

    def validate_vehicle(self, vehicle):
        # Vehicle must not be ON_TRIP when maintenance is logged
        if vehicle.status == Vehicle.VehicleStatus.ON_TRIP:
            raise serializers.ValidationError(
                f"Vehicle '{vehicle.license_plate}' is currently ON TRIP. Cannot log maintenance."
            )
        return vehicle


class FuelLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = FuelLog
        fields = "__all__"
        read_only_fields = ["created_at", "updated_at"]


class UserProfileSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)

    class Meta:
        model = UserProfile
        fields = ["id", "username", "email", "role", "created_at", "updated_at"]
        read_only_fields = ["created_at", "updated_at"]


# Dashboard summary serializer (no model, just data shape)
class DashboardSummarySerializer(serializers.Serializer):
    active_fleet = serializers.IntegerField()       # vehicles ON_TRIP
    in_shop = serializers.IntegerField()            # vehicles IN_SHOP
    available = serializers.IntegerField()          # vehicles AVAILABLE
    utilization_rate = serializers.FloatField()     # % of fleet in use
    pending_cargo = serializers.IntegerField()      # trips in DRAFT
    total_vehicles = serializers.IntegerField()
    total_drivers = serializers.IntegerField()
