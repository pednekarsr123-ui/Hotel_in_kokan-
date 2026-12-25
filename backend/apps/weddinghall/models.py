from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models
from django.db.models import Q, F
from decimal import Decimal, ROUND_HALF_UP
from apps.hotels.models import Hotel


class HallProfile(models.Model):
    hotel = models.OneToOneField(Hotel, on_delete=models.PROTECT, related_name="wedding_hall")
    title = models.CharField(max_length=180, default="Mangal Karyalay")
    description = models.TextField(blank=True)
    address = models.CharField(max_length=255, blank=True)
    guest_capacity = models.PositiveIntegerField(null=True, blank=True)
    rental_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
    amenities = models.JSONField(default=list, blank=True)
    wedding_shoot_video_url = models.URLField(max_length=1000, blank=True)
    is_published = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.hotel.name} - {self.title}"


class HallImage(models.Model):
    hall = models.ForeignKey(HallProfile, on_delete=models.CASCADE, related_name="images")
    image_url = models.URLField(max_length=1000)
    cloudinary_public_id = models.CharField(max_length=255, blank=True, unique=True, null=True)
    alt_text = models.CharField(max_length=255, blank=True)
    caption = models.CharField(max_length=255, blank=True)
    display_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ["display_order", "-created_at"]


class DecorationPackage(models.Model):
    hall = models.ForeignKey(HallProfile, on_delete=models.CASCADE, related_name="decoration_packages")
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
    image_url = models.URLField(max_length=1000, blank=True)
    is_active = models.BooleanField(default=True)
    display_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["display_order", "name"]


class ShootService(models.Model):
    hall = models.ForeignKey(HallProfile, on_delete=models.CASCADE, related_name="shoot_services")
    title = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    video_url = models.URLField(max_length=1000, blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
    is_active = models.BooleanField(default=True)


class HallSlot(models.Model):
    hall = models.ForeignKey(HallProfile, on_delete=models.CASCADE, related_name="slots")
    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    is_available = models.BooleanField(default=True)
    notes = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["date", "start_time"]
        constraints = [
            models.UniqueConstraint(fields=["hall", "date", "start_time", "end_time"], name="wh_unique_hall_slot"),
            models.CheckConstraint(condition=Q(end_time__gt=F("start_time")), name="wh_slot_end_after_start"),
        ]


class HallBooking(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending Owner Review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        CANCELLED = "cancelled", "Cancelled"
        CONFIRMED = "confirmed", "Confirmed"
        PAYMENT_REVIEW = "payment_review", "Payment Requires Review"
        PAYMENT_EXPIRED = "payment_expired", "Payment Window Expired"

    hall = models.ForeignKey(HallProfile, on_delete=models.PROTECT, related_name="bookings")
    slot = models.ForeignKey(HallSlot, on_delete=models.PROTECT, related_name="bookings")
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="wedding_hall_bookings")
    event_type = models.CharField(max_length=100)
    expected_guests = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    customer_notes = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    decision_note = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="reviewed_hall_bookings")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    approved_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    payment_expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def advance_amount(self):
        """The fixed 50% advance calculated from the owner-approved total."""
        if self.approved_amount is None:
            return None
        return (self.approved_amount * Decimal("0.50")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

    @property
    def balance_amount(self):
        """The remaining 50% after the required advance."""
        if self.approved_amount is None:
            return None
        return self.approved_amount - self.advance_amount


    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["slot"],
                condition=Q(status__in=["pending", "approved", "confirmed", "payment_review"]),
                name="wh_one_active_booking_slot",
            ),
        ]
