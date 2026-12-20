
from django.db.models import Avg, Count, Q

from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated, IsAdminUser
from rest_framework.response import Response

from apps.bookings.models import Booking
from apps.reviews.models import StayReview
from .models import Hotel, Room
from .serializers import HotelSerializer, RoomSerializer
from .permissions import IsAdminOrHotelOwner


def with_review_stats(queryset):
    return queryset.annotate(
        published_review_count=Count(
            "reviews",
            filter=Q(reviews__is_published=True),
        ),
        published_average_rating=Avg(
            "reviews__rating",
            filter=Q(reviews__is_published=True),
        ),
    )


class HotelViewSet(viewsets.ModelViewSet):
    queryset = with_review_stats(Hotel.objects.all().order_by("-id"))
    serializer_class = HotelSerializer

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [AllowAny()]

        if self.action == "create" or self.action == "destroy":
            return [IsAdminUser()]

        if self.action == "owner_dashboard":
            return [IsAuthenticated()]

        return [
            IsAuthenticated(),
            IsAdminOrHotelOwner()
        ]

    def get_queryset(self):
        queryset = with_review_stats(Hotel.objects.all().order_by("-id"))
        user = self.request.user

        if self.action == "owner_dashboard":
            if user.is_staff:
                return queryset
            return queryset.filter(owner=user)

        if self.action in ["update", "partial_update"]:
            if user.is_staff:
                return queryset
            return queryset.filter(owner=user)

        if user.is_staff:
            return queryset

        return queryset.filter(is_active=True)

    def perform_update(self, serializer):
        hotel = serializer.instance

        if not self.request.user.is_staff:
            if hotel.owner_id != self.request.user.id:
                raise PermissionDenied(
                    "You cannot update this hotel."
                )

        serializer.save()

    @action(
        detail=False,
        methods=["get"],
        permission_classes=[IsAuthenticated]
    )
    def owner_dashboard(self, request):
        hotels = list(self.get_queryset().prefetch_related("rooms"))
        review_rows = (
            StayReview.objects.filter(
                hotel__in=hotels,
                is_published=True,
            )
            .values("hotel_id")
            .annotate(total=Count("id"), average=Avg("rating"))
        )
        review_stats = {row["hotel_id"]: row for row in review_rows}

        result = []

        for hotel in hotels:
            bookings = Booking.objects.filter(hotel=hotel)
            review_row = review_stats.get(hotel.id)
            average = review_row["average"] if review_row else None

            result.append({
                "id": hotel.id,
                "slug": hotel.slug,
                "name": hotel.name,
                "location": hotel.location,
                "address": hotel.address,
                "phone_number": hotel.phone_number,
                "is_active": hotel.is_active,
                "rooms": RoomSerializer(
                    hotel.rooms.all(),
                    many=True,
                    context={"request": request}
                ).data,
                "statistics": {
                    "total_bookings": bookings.count(),
                    "pending": bookings.filter(
                        status="pending"
                    ).count(),
                    "confirmed": bookings.filter(
                        status="confirmed"
                    ).count(),
                    "cancelled": bookings.filter(
                        status="cancelled"
                    ).count(),
                    "reviews": review_row["total"] if review_row else 0,
                    "average_rating": (
                        None if average is None else round(float(average), 2)
                    ),
                }
            })

        return Response({
            "hotels": result,
            "is_admin": request.user.is_staff
        })


class RoomViewSet(viewsets.ModelViewSet):
    queryset = Room.objects.select_related("hotel").all()
    serializer_class = RoomSerializer

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [AllowAny()]

        return [
            IsAuthenticated(),
            IsAdminOrHotelOwner()
        ]

    def get_queryset(self):
        queryset = Room.objects.select_related("hotel").all()
        user = self.request.user

        if self.action in ["update", "partial_update", "destroy"]:
            if user.is_staff:
                return queryset
            return queryset.filter(hotel__owner=user)

        if user.is_staff:
            return queryset

        return queryset.filter(
            is_active=True,
            hotel__is_active=True
        )

    def perform_create(self, serializer):
        hotel = serializer.validated_data["hotel"]

        if not self.request.user.is_staff:
            if hotel.owner_id != self.request.user.id:
                raise PermissionDenied(
                    "You cannot add rooms to this hotel."
                )

        serializer.save()

    def perform_update(self, serializer):
        hotel = serializer.validated_data.get(
            "hotel",
            serializer.instance.hotel
        )

        if not self.request.user.is_staff:
            if hotel.owner_id != self.request.user.id:
                raise PermissionDenied(
                    "You cannot move a room to another owner's hotel."
                )

        serializer.save()

