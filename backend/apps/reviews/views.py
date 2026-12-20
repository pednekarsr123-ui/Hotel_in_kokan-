from django.db import IntegrityError, transaction
from django.db.models import Avg, Count, Q
from django.utils import timezone

from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from apps.bookings.models import Booking, Notification

from .models import StayReview
from .serializers import StayReviewSerializer, clean_plain_text


def notify_review_received(review):
    owner = review.hotel.owner

    if owner is None or owner.id == review.user_id:
        return

    Notification.objects.create(
        recipient=owner,
        booking=review.booking,
        notification_type="review_received",
        title="New guest review",
        message=(
            f"A guest rated {review.hotel.name} {review.rating} out of 5. "
            f"\"{review.title}\""
        ),
    )


def notify_review_replied(review):
    if review.user_id == review.hotel.owner_id:
        return

    Notification.objects.create(
        recipient=review.user,
        booking=review.booking,
        notification_type="review_replied",
        title="The hotel replied to your review",
        message=(
            f"{review.hotel.name} replied to your review \"{review.title}\"."
        ),
    )


class StayReviewViewSet(viewsets.ModelViewSet):
    serializer_class = StayReviewSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_permissions(self):
        if self.action in ["list", "retrieve", "summary"]:
            return [AllowAny()]
        return [IsAuthenticated()]

    def get_queryset(self):
        queryset = StayReview.objects.select_related(
            "hotel",
            "room",
            "user",
            "booking",
        )
        user = self.request.user
        managed = self.request.query_params.get("managed") == "1"
        mine = self.request.query_params.get("mine") == "1"

        if managed:
            if not user.is_authenticated:
                raise PermissionDenied("Sign in to view managed reviews.")
            if not user.is_staff:
                queryset = queryset.filter(hotel__owner=user)
        elif mine:
            if not user.is_authenticated:
                raise PermissionDenied("Sign in to view your reviews.")
            queryset = queryset.filter(user=user)
        else:
            visibility = Q(is_published=True)
            if user.is_authenticated:
                visibility |= Q(user=user)
            queryset = queryset.filter(visibility)

        hotel_id = self.request.query_params.get("hotel")

        if hotel_id:
            if not str(hotel_id).isdigit():
                return queryset.none()
            queryset = queryset.filter(hotel_id=int(hotel_id))

        return queryset.order_by("-created_at")

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        raw_limit = request.query_params.get("limit")

        if raw_limit and str(raw_limit).isdigit():
            queryset = queryset[: min(int(raw_limit), 50)]

        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)

    def perform_create(self, serializer):
        try:
            with transaction.atomic():
                review = serializer.save()
        except IntegrityError:
            raise ValidationError("This stay already has a review.")

        notify_review_received(review)

    def perform_update(self, serializer):
        review = serializer.instance
        user = self.request.user

        if not user.is_staff and review.user_id != user.id:
            raise PermissionDenied("You can edit only your own review.")

        serializer.save()

    def perform_destroy(self, instance):
        user = self.request.user

        if not user.is_staff and instance.user_id != user.id:
            raise PermissionDenied("You can delete only your own review.")

        instance.delete()

    @action(detail=False, methods=["get"], permission_classes=[AllowAny])
    def summary(self, request):
        queryset = StayReview.objects.filter(is_published=True)
        hotel_id = request.query_params.get("hotel")

        if hotel_id:
            if not str(hotel_id).isdigit():
                raise ValidationError("Invalid hotel.")
            queryset = queryset.filter(hotel_id=int(hotel_id))

        aggregate = queryset.aggregate(
            count=Count("id"),
            average=Avg("rating"),
        )
        average = aggregate["average"]

        return Response({
            "count": aggregate["count"],
            "average_rating": (
                None if average is None else round(float(average), 2)
            ),
            "distribution": {
                str(score): queryset.filter(rating=score).count()
                for score in range(1, 6)
            },
        })

    @action(detail=False, methods=["get"], permission_classes=[IsAuthenticated])
    def eligible(self, request):
        reviewed_ids = StayReview.objects.filter(
            user=request.user
        ).values_list("booking_id", flat=True)
        bookings = (
            Booking.objects.filter(
                user=request.user,
                status="confirmed",
                check_out__lte=timezone.localdate(),
            )
            .exclude(id__in=reviewed_ids)
            .select_related("hotel", "room")
            .order_by("-check_out")
        )

        return Response([
            {
                "booking_id": booking.id,
                "hotel_id": booking.hotel_id,
                "hotel_name": booking.hotel.name,
                "room_name": booking.room.name if booking.room_id else "",
                "check_in": booking.check_in,
                "check_out": booking.check_out,
            }
            for booking in bookings
        ])

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated])
    def reply(self, request, pk=None):
        review = self.get_object()
        user = request.user

        if not user.is_staff and review.hotel.owner_id != user.id:
            raise PermissionDenied(
                "Only the hotel owner can reply to this review."
            )

        reply_text = clean_plain_text(
            request.data.get("owner_reply"),
            2,
            1500,
            "Reply",
        )

        review.owner_reply = reply_text
        review.owner_replied_at = timezone.now()
        review.save(update_fields=["owner_reply", "owner_replied_at", "updated_at"])
        notify_review_replied(review)

        return Response(self.get_serializer(review).data)
