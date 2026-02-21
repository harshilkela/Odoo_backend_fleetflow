from rest_framework.permissions import BasePermission
from .models import UserProfile


def get_user_role(user):
    try:
        return user.profile.role
    except UserProfile.DoesNotExist:
        return None


class IsManager(BasePermission):
    def has_permission(self, request, view):
        return get_user_role(request.user) == UserProfile.Role.MANAGER


class IsDispatcher(BasePermission):
    def has_permission(self, request, view):
        return get_user_role(request.user) in [
            UserProfile.Role.MANAGER,
            UserProfile.Role.DISPATCHER,
        ]


class IsSafetyOfficer(BasePermission):
    def has_permission(self, request, view):
        return get_user_role(request.user) in [
            UserProfile.Role.MANAGER,
            UserProfile.Role.SAFETY_OFFICER,
        ]


class IsFinancialAnalyst(BasePermission):
    def has_permission(self, request, view):
        return get_user_role(request.user) in [
            UserProfile.Role.MANAGER,
            UserProfile.Role.FINANCIAL_ANALYST,
        ]


class IsManagerOrReadOnly(BasePermission):
    """Manager can do anything. Others can only read."""
    def has_permission(self, request, view):
        if request.method in ["GET", "HEAD", "OPTIONS"]:
            return True
        return get_user_role(request.user) == UserProfile.Role.MANAGER
