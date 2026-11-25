
from rest_framework.permissions import BasePermission

from .models import Hotel, Room


class IsAdminOrHotelOwner(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj):
        if request.user.is_staff:
            return True

        if isinstance(obj, Hotel):
            return obj.owner_id == request.user.id

        if isinstance(obj, Room):
            return obj.hotel.owner_id == request.user.id

        return False
