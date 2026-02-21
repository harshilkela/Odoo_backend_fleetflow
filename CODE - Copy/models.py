from django.db import models
from django.contrib.auth import get_user_model
from django.utils import timezone

User = get_user_model()


class TimeStampedModel(models.Model):
    """Abstract base model with created/updated timestamps."""
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Vehicle(TimeStampedModel):
    class VehicleStatus(models.TextChoices):
        AVAILABLE = "AVAILABLE", "Available"
        ON_TRIP = "ON_TRIP", "On Trip"
        IN_SHOP = "IN_SHOP", "In Shop"
        OUT_OF_SERVICE = "OUT_OF_SERVICE", "Out of Service"
        RETIRED = "RETIRED", "Retired"

    class VehicleType(models.TextChoices):
        TRUCK = "TRUCK", "Truck"
        VAN = "VAN", "Van"
        BIKE = "BIKE", "Bike"
        OTHER = "OTHER", "Other"

    name = models.CharField(max_length=100)
    model_name = models.CharField(max_length=100, blank=True)
    license_plate = models.CharField(max_length=50, unique=True)
    vehicle_type = models.CharField(
        max_length=20,
        choices=VehicleType.choices,
        default=VehicleType.TRUCK,
    )
    max_load_kg = models.DecimalField(max_digits=10, decimal_places=2)
    odometer_km = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    status = models.CharField(
        max_length=20,
        choices=VehicleStatus.choices,
        default=VehicleStatus.AVAILABLE,
    )

    def __str__(self):
        return f"{self.license_plate} ({self.name})"


class Driver(TimeStampedModel):
    class DriverStatus(models.TextChoices):
        ON_DUTY = "ON_DUTY", "On Duty"
        OFF_DUTY = "OFF_DUTY", "Off Duty"
        SUSPENDED = "SUSPENDED", "Suspended"

    full_name = models.CharField(max_length=100)
    license_number = models.CharField(max_length=50, unique=True)
    license_category = models.CharField(
        max_length=50,
        help_text="e.g., LMV, HMV, etc.",
    )
    license_expiry = models.DateField()
    status = models.CharField(
        max_length=20,
        choices=DriverStatus.choices,
        default=DriverStatus.OFF_DUTY,
    )
    safety_score = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=100,
        help_text="0–100 score, higher is safer.",
    )

    def __str__(self):
        return self.full_name

    @property
    def is_license_valid(self) -> bool:
        return self.license_expiry >= timezone.now().date()


class Trip(TimeStampedModel):
    class TripStatus(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        DISPATCHED = "DISPATCHED", "Dispatched"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    vehicle = models.ForeignKey(
        Vehicle,
        on_delete=models.PROTECT,
        related_name="trips",
    )
    driver = models.ForeignKey(
        Driver,
        on_delete=models.PROTECT,
        related_name="trips",
    )

    origin = models.CharField(max_length=255)
    destination = models.CharField(max_length=255)

    cargo_weight_kg = models.DecimalField(max_digits=10, decimal_places=2)

    status = models.CharField(
        max_length=20,
        choices=TripStatus.choices,
        default=TripStatus.DRAFT,
    )

    scheduled_start_time = models.DateTimeField(null=True, blank=True)
    actual_start_time = models.DateTimeField(null=True, blank=True)
    actual_end_time = models.DateTimeField(null=True, blank=True)

    start_odometer_km = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    end_odometer_km = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )

    created_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_trips",
    )

    def __str__(self):
        return f"Trip #{self.id} - {self.origin} → {self.destination}"

    @property
    def distance_km(self):
        if self.start_odometer_km is not None and self.end_odometer_km is not None:
            return self.end_odometer_km - self.start_odometer_km
        return None


class MaintenanceLog(TimeStampedModel):
    class MaintenanceStatus(models.TextChoices):
        OPEN = "OPEN", "Open"
        COMPLETED = "COMPLETED", "Completed"

    vehicle = models.ForeignKey(
        Vehicle,
        on_delete=models.CASCADE,
        related_name="maintenance_logs",
    )
    service_type = models.CharField(
        max_length=100,
        help_text="e.g., Oil Change, Brake Service, Tyre Replacement",
    )
    description = models.TextField(blank=True)
    service_date = models.DateField(default=timezone.now)
    cost = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    status = models.CharField(
        max_length=20,
        choices=MaintenanceStatus.choices,
        default=MaintenanceStatus.OPEN,
    )

    def __str__(self):
        return f"{self.service_type} - {self.vehicle.license_plate}"


class FuelLog(TimeStampedModel):
    vehicle = models.ForeignKey(
        Vehicle,
        on_delete=models.CASCADE,
        related_name="fuel_logs",
    )
    trip = models.ForeignKey(
        Trip,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="fuel_logs",
    )
    liters = models.DecimalField(max_digits=10, decimal_places=2)
    cost = models.DecimalField(max_digits=12, decimal_places=2)
    date = models.DateField(default=timezone.now)

    def __str__(self):
        return f"Fuel for {self.vehicle.license_plate} on {self.date}"


class UserProfile(TimeStampedModel):
    """Optional: role-based access around built-in User."""
    class Role(models.TextChoices):
        MANAGER = "MANAGER", "Manager"
        DISPATCHER = "DISPATCHER", "Dispatcher"
        SAFETY_OFFICER = "SAFETY_OFFICER", "Safety Officer"
        FINANCIAL_ANALYST = "FINANCIAL_ANALYST", "Financial Analyst"

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    role = models.CharField(
        max_length=30,
        choices=Role.choices,
        default=Role.DISPATCHER,
    )

    def __str__(self):
        return f"{self.user.username} ({self.role})"
