from rest_framework.permissions import BasePermission
from apps.hotels.models import Hotel

RAJGAD_HOTEL_SLUG = "rajgad-resort"


def is_wedding_hall_manager(user):
    if not user or not user.is_authenticated:
        return False
    if user.is_staff or user.is_superuser:
        return True
    return Hotel.objects.filter(slug=RAJGAD_HOTEL_SLUG, owner_id=user.pk).exists()


class IsWeddingHallManager(BasePermission):
    message = "Only the Rajgad Resort owner or a site administrator can manage the wedding hall."

    def has_permission(self, request, view):
        return is_wedding_hall_manager(request.user)
