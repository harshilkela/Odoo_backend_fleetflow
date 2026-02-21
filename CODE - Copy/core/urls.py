from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    VehicleViewSet,
    DriverViewSet,
    TripViewSet,
    MaintenanceLogViewSet,
    FuelLogViewSet,
    UserProfileViewSet,
    DashboardSummaryView,
)
from .auth_views import LoginView, LogoutView, MeView
from rest_framework_simplejwt.views import TokenRefreshView

router = DefaultRouter()
router.register(r"vehicles", VehicleViewSet, basename="vehicle")
router.register(r"drivers", DriverViewSet, basename="driver")
router.register(r"trips", TripViewSet, basename="trip")
router.register(r"maintenance", MaintenanceLogViewSet, basename="maintenance")
router.register(r"fuel-logs", FuelLogViewSet, basename="fuellogs")
router.register(r"users", UserProfileViewSet, basename="userprofile")

urlpatterns = [
    path("", include(router.urls)),

    # Dashboard
    path("dashboard/summary/", DashboardSummaryView.as_view(), name="dashboard-summary"),

    # Auth endpoints
    path("auth/login/", LoginView.as_view(), name="login"),
    path("auth/logout/", LogoutView.as_view(), name="logout"),
    path("auth/me/", MeView.as_view(), name="me"),
    path("auth/token/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
]
