import logging
from decimal import Decimal
from datetime import timedelta

import cloudinary.uploader
from django.conf import settings
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.hotels.models import Hotel
from apps.bookings.models import Notification
from apps.waterpark.services import configure_cloudinary, validate_waterpark_image, WaterparkImageError
from .models import HallProfile, HallImage, DecorationPackage, ShootService, HallSlot, HallBooking
from .permissions import IsWeddingHallManager, RAJGAD_HOTEL_SLUG
from .serializers import (HallProfileSerializer, HallImageSerializer, DecorationPackageSerializer,
                          ShootServiceSerializer, HallSlotSerializer, HallBookingSerializer)

logger = logging.getLogger(__name__)


def get_hall_profile(create=False):
    hotel = get_object_or_404(Hotel, slug=RAJGAD_HOTEL_SLUG)
    if create:
        return HallProfile.objects.get_or_create(hotel=hotel)[0]
    return HallProfile.objects.filter(hotel=hotel, is_published=True).first()


class PublicHallView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        hall = get_hall_profile()
        if not hall:
            return Response({"published": False, "message": "Wedding hall details will be published by the Rajgad Resort owner."})
        data = HallProfileSerializer(hall).data
        data["slots"] = HallSlotSerializer(hall.slots.filter(is_available=True, date__gte=timezone.localdate()), many=True).data
        return Response({"published": True, "hall": data})


class MyHallBookingsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs = HallBooking.objects.filter(customer=request.user).select_related("slot", "hall")
        return Response(HallBookingSerializer(qs, many=True).data)

    def post(self, request):
        hall = HallProfile.objects.filter(hotel__slug=RAJGAD_HOTEL_SLUG, is_published=True).first()
        if not hall:
            return Response({"detail": "Wedding hall booking is not currently available."}, status=400)
        slot_id = request.data.get("slot")
        try:
            guests = int(request.data.get("expected_guests", 0))
        except (TypeError, ValueError):
            guests = 0
        if guests < 1:
            return Response({"expected_guests": "Enter a valid guest count."}, status=400)
        event_type = str(request.data.get("event_type", "")).strip()
        if not event_type or len(event_type) > 100:
            return Response({"event_type": "Enter an event type (maximum 100 characters)."}, status=400)
        try:
            with transaction.atomic():
                slot = HallSlot.objects.select_for_update().get(pk=slot_id, hall=hall, is_available=True, date__gte=timezone.localdate())
                if hall.guest_capacity and guests > hall.guest_capacity:
                    return Response({"expected_guests": f"Guest count exceeds the published capacity of {hall.guest_capacity}."}, status=400)
                if HallBooking.objects.filter(slot=slot, status__in=["pending", "approved"]).exists():
                    return Response({"detail": "This hall slot has already been requested or booked."}, status=409)
                booking = HallBooking.objects.create(
                    hall=hall, slot=slot, customer=request.user,
                    event_type=event_type,
                    expected_guests=guests,
                    customer_notes=str(request.data.get("customer_notes", ""))[:4000],
                )
                Notification.objects.create(
                    recipient=request.user,
                    hall_booking=booking,
                    notification_type="booking_request",
                    title="Wedding Hall Request Received",
                    message=(
                        f"Your {event_type} request for {hall.title} has been received. "
                        "The Rajgad Resort owner will review your request."
                    ),
                )
                if hall.hotel.owner_id:
                    Notification.objects.create(
                        recipient=hall.hotel.owner,
                        hall_booking=booking,
                        notification_type="booking_request",
                        title="New Wedding Hall Booking Request",
                        message=(
                            f"A new {event_type} request was received for {hall.title}. "
                            f"Requested guests: {guests}. Please review it in the owner dashboard."
                        ),
                    )
        except HallSlot.DoesNotExist:
            return Response({"detail": "Please select an available future hall slot."}, status=400)
        except IntegrityError:
            return Response({"detail": "This hall slot has just been requested by another customer."}, status=409)
        return Response(HallBookingSerializer(booking).data, status=status.HTTP_201_CREATED)


class OwnerHallDashboardView(APIView):
    permission_classes = [IsWeddingHallManager]

    def get(self, request):
        hall = get_hall_profile(create=True)
        data = HallProfileSerializer(hall).data
        data["slots"] = HallSlotSerializer(hall.slots.all(), many=True).data
        data["bookings"] = HallBookingSerializer(hall.bookings.select_related("customer", "slot"), many=True).data
        return Response(data)

    def patch(self, request):
        hall = get_hall_profile(create=True)
        serializer = HallProfileSerializer(hall, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class OwnerHallCollectionView(APIView):
    permission_classes = [IsWeddingHallManager]

    def get(self, request, resource):
        hall = get_hall_profile(create=True)
        models = {"decorations": (DecorationPackage, DecorationPackageSerializer),
                  "shoot-services": (ShootService, ShootServiceSerializer),
                  "slots": (HallSlot, HallSlotSerializer)}
        if resource not in models:
            return Response({"detail": "Unknown wedding-hall resource."}, status=404)
        model, serializer_cls = models[resource]
        return Response(serializer_cls(model.objects.filter(hall=hall), many=True).data)

    def post(self, request, resource):
        hall = get_hall_profile(create=True)
        models = {"decorations": (DecorationPackage, DecorationPackageSerializer),
                  "shoot-services": (ShootService, ShootServiceSerializer),
                  "slots": (HallSlot, HallSlotSerializer)}
        if resource not in models:
            return Response({"detail": "Unknown wedding-hall resource."}, status=404)
        model, serializer_cls = models[resource]
        serializer = serializer_cls(data=request.data)
        serializer.is_valid(raise_exception=True)
        if resource == "slots":
            values = serializer.validated_data
            overlap = HallSlot.objects.filter(
                hall=hall, date=values["date"],
                start_time__lt=values["end_time"],
                end_time__gt=values["start_time"],
            ).exists()
            if overlap:
                return Response({"detail": "This time overlaps an existing hall slot."}, status=409)
        obj = serializer.save(hall=hall)
        return Response(serializer_cls(obj).data, status=201)


class OwnerHallItemView(APIView):
    permission_classes = [IsWeddingHallManager]

    def patch(self, request, resource, item_id):
        hall = get_hall_profile(create=True)
        models = {"decorations": (DecorationPackage, DecorationPackageSerializer),
                  "shoot-services": (ShootService, ShootServiceSerializer),
                  "slots": (HallSlot, HallSlotSerializer)}
        if resource not in models:
            return Response({"detail": "Unknown wedding-hall resource."}, status=404)
        model, serializer_cls = models[resource]
        obj = get_object_or_404(model, pk=item_id, hall=hall)
        serializer = serializer_cls(obj, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        if resource == "slots":
            values = serializer.validated_data
            slot_date = values.get("date", obj.date)
            start_time = values.get("start_time", obj.start_time)
            end_time = values.get("end_time", obj.end_time)
            overlap = HallSlot.objects.filter(
                hall=hall, date=slot_date, start_time__lt=end_time,
                end_time__gt=start_time,
            ).exclude(pk=obj.pk).exists()
            if overlap:
                return Response({"detail": "This time overlaps an existing hall slot."}, status=409)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, resource, item_id):
        hall = get_hall_profile(create=True)
        models = {"decorations": DecorationPackage, "shoot-services": ShootService, "slots": HallSlot}
        if resource not in models:
            return Response({"detail": "Unknown wedding-hall resource."}, status=404)
        obj = get_object_or_404(models[resource], pk=item_id, hall=hall)
        if resource == "slots" and obj.bookings.filter(status__in=["pending", "approved", "confirmed", "payment_review"]).exists():
            return Response({"detail": "A slot with active booking requests cannot be deleted."}, status=409)
        obj.delete()
        return Response(status=204)


class OwnerHallImageView(APIView):
    permission_classes = [IsWeddingHallManager]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        hall = get_hall_profile(create=True)
        uploaded = request.FILES.get("image")
        try:
            validate_waterpark_image(uploaded)
            configure_cloudinary()
            result = cloudinary.uploader.upload(uploaded, folder="hotelinkonkan/wedding-hall", resource_type="image", unique_filename=True, overwrite=False, allowed_formats=["jpg", "jpeg", "png", "webp"], transformation=[{"width": 2400, "height": 2400, "crop": "limit", "quality": "auto", "fetch_format": "auto"}])
        except WaterparkImageError as exc:
            return Response({"detail": str(exc)}, status=400)
        except Exception:
            logger.exception("Wedding hall image upload failed")
            return Response({"detail": "Image upload failed. Check Cloudinary configuration and try again."}, status=502)
        if not result.get("secure_url") or not result.get("public_id"):
            return Response({"detail": "Image storage did not return a usable image URL."}, status=502)
        image = HallImage.objects.create(hall=hall, image_url=result["secure_url"], cloudinary_public_id=result.get("public_id"), alt_text=request.data.get("alt_text", "")[:255], caption=request.data.get("caption", "")[:255])
        return Response(HallImageSerializer(image).data, status=201)

    def delete(self, request, image_id):
        hall = get_hall_profile(create=True)
        image = get_object_or_404(HallImage, pk=image_id, hall=hall)
        public_id = image.cloudinary_public_id or ""
        if public_id.startswith("hotelinkonkan/wedding-hall/"):
            try:
                configure_cloudinary()
                cloudinary.uploader.destroy(public_id, resource_type="image", invalidate=True)
            except Exception:
                logger.exception("Wedding hall image delete failed")
                return Response({"detail": "Could not delete the image from media storage."}, status=502)
        image.delete()
        return Response(status=204)


class OwnerHallBookingDecisionView(APIView):
    permission_classes = [IsWeddingHallManager]

    def post(self, request, booking_id, decision):
        hall = get_hall_profile(create=True)
        if decision not in {"approve", "reject"}:
            return Response({"detail": "Decision must be approve or reject."}, status=400)
        with transaction.atomic():
            booking = get_object_or_404(HallBooking.objects.select_for_update(), pk=booking_id, hall=hall)
            if booking.status != HallBooking.Status.PENDING:
                return Response({"detail": "Only pending hall requests can be reviewed."}, status=409)
            if decision == "approve":
                approved_amount = booking.hall.rental_price
                if approved_amount is None or approved_amount < Decimal("1.00"):
                    return Response(
                        {"detail": "Set the hall rental price to at least INR 1.00 before approving payment."},
                        status=400,
                    )
                booking.status = HallBooking.Status.APPROVED
                booking.approved_amount = approved_amount
                booking.payment_expires_at = timezone.now() + timedelta(
                    hours=max(1, int(getattr(settings, "HALL_PAYMENT_HOLD_HOURS", 24)))
                )
            else:
                booking.status = HallBooking.Status.REJECTED
                booking.approved_amount = None
                booking.payment_expires_at = None
            booking.decision_note = str(request.data.get("decision_note", ""))[:4000]
            booking.reviewed_by = request.user
            booking.reviewed_at = timezone.now()
            booking.save(update_fields=[
                "status", "decision_note", "reviewed_by", "reviewed_at",
                "approved_amount", "payment_expires_at",
            ])
            decision_title = (
                "Wedding Hall Request Approved"
                if decision == "approve"
                else "Wedding Hall Request Rejected"
            )
            decision_message = (
                f"Your {booking.event_type} request for {booking.hall.title} was "
                f"{booking.status}."
            )
            if decision == "approve":
                decision_message += (
                    f" Total approved amount: INR {booking.approved_amount}. "
                    f"50% advance due now: INR {booking.advance_amount}. "
                    f"Remaining balance: INR {booking.balance_amount}. "
                    "You can pay the fixed advance from My hall booking requests. "
                    f"Payment deadline: {booking.payment_expires_at:%d %b %Y, %I:%M %p}."
                )
            if booking.decision_note:
                decision_message += f" Owner note: {booking.decision_note}"
            Notification.objects.create(
                recipient=booking.customer,
                hall_booking=booking,
                notification_type=(
                    "booking_approved" if decision == "approve" else "booking_rejected"
                ),
                title=decision_title,
                message=decision_message,
            )
        return Response(HallBookingSerializer(booking).data)
