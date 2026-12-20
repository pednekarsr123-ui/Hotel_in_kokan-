from rest_framework import viewsets
from rest_framework.permissions import AllowAny, BasePermission, IsAuthenticated

from apps.hotels.models import Hotel
from .models import TourPackage
from .serializers import TourPackageSerializer


class IsAdminOrAssignedHotelOwner(BasePermission):
    message = "Only an administrator or an assigned hotel owner can manage packages."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and (user.is_staff or user.owned_hotels.exists())
        )

    def has_object_permission(self, request, view, obj):
        if request.user.is_staff:
            return True
        return bool(obj.hotel_id and obj.hotel.owner_id == request.user.id)


class TourPackageViewSet(viewsets.ModelViewSet):
    serializer_class = TourPackageSerializer
    queryset = TourPackage.objects.select_related("hotel", "hotel__owner").all().order_by("-id")

    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [AllowAny()]
        return [IsAuthenticated(), IsAdminOrAssignedHotelOwner()]

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user

        if not user or not user.is_authenticated:
            return queryset.filter(is_active=True)
        if user.is_staff:
            return queryset
        if user.owned_hotels.exists():
            return queryset.filter(hotel__owner=user)
        return queryset.filter(is_active=True)

    def perform_create(self, serializer):
        user = self.request.user
        if user.is_staff:
            hotel_id = self.request.data.get("hotel")
            if not hotel_id:
                serializer.save(hotel=None)
                return
            hotel = Hotel.objects.get(pk=hotel_id)
            serializer.save(hotel=hotel)
            return

        hotels = list(user.owned_hotels.all()[:2])
        if len(hotels) != 1:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("Your account must have exactly one assigned hotel.")
        serializer.save(hotel=hotels[0])
