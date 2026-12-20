
from rest_framework.permissions import BasePermission

from apps.hotels.models import Hotel


WATERPARK_OWNER_HOTEL_SLUG = "konkan-kinara-shiroda"


def is_waterpark_manager(user):
    """
    Only Django staff/superusers and the owner of Konkan Kinara
    can manage the waterpark.
    """

    if not user or not user.is_authenticated:
        return False

    if user.is_staff or user.is_superuser:
        return True

    return Hotel.objects.filter(
        slug=WATERPARK_OWNER_HOTEL_SLUG,
        owner_id=user.pk,
    ).exists()


class IsWaterparkManager(BasePermission):
    """
    Permission for waterpark owner-management operations.
    """

    message = (
        "Only the Konkan Kinara owner or a site administrator "
        "can manage the waterpark."
    )

    def has_permission(self, request, view):
        return is_waterpark_manager(request.user)


class IsWaterparkCustomerOrManager(BasePermission):
    """
    Customers can access their own booking.
    Waterpark managers can access all bookings.
    """

    message = "You do not have permission to access this booking."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
        )

    def has_object_permission(self, request, view, obj):
        if is_waterpark_manager(request.user):
            return True

        return getattr(obj, "customer_id", None) == request.user.pk
