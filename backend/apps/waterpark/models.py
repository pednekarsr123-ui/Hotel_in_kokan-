
import uuid

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q


class WaterparkFacility(models.Model):
    name = models.CharField(max_length=150)
    slug = models.SlugField(unique=True)
    description = models.TextField()
    display_order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_order", "name"]
        verbose_name = "Waterpark Facility"
        verbose_name_plural = "Waterpark Facilities"

    def __str__(self):
        return self.name


class WaterparkImage(models.Model):
    facility = models.ForeignKey(
        WaterparkFacility,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="images",
    )
    image_url = models.URLField(max_length=1000)
    cloudinary_public_id = models.CharField(
        max_length=255,
        unique=True,
    )
    alt_text = models.CharField(max_length=255, blank=True)
    caption = models.CharField(max_length=255, blank=True)
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="waterpark_uploaded_images",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["display_order", "-created_at"]

    def __str__(self):
        return self.caption or self.cloudinary_public_id


class WaterparkPackage(models.Model):
    name = models.CharField(max_length=150)
    slug = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    price_per_person = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    display_order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_order", "name"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(price_per_person__gte=0)
                    | Q(price_per_person__isnull=True)
                ),
                name="waterpark_package_price_nonnegative",
            ),
        ]

    def __str__(self):
        return self.name


class WaterparkSlot(models.Model):
    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    max_people = models.PositiveIntegerField(
        validators=[MinValueValidator(1)]
    )
    max_groups = models.PositiveIntegerField(
        validators=[MinValueValidator(1)]
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["date", "start_time"]
        constraints = [
            models.UniqueConstraint(
                fields=["date", "start_time", "end_time"],
                name="waterpark_unique_slot_time",
            ),
            models.CheckConstraint(
                condition=Q(end_time__gt=F("start_time")),
                name="waterpark_slot_end_after_start",
            ),
            models.CheckConstraint(
                condition=Q(max_people__gt=0),
                name="waterpark_slot_people_positive",
            ),
            models.CheckConstraint(
                condition=Q(max_groups__gt=0),
                name="waterpark_slot_groups_positive",
            ),
        ]

    def __str__(self):
        return f"{self.date} | {self.start_time} - {self.end_time}"


class WaterparkBooking(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending Owner Approval"
        AWAITING_PAYMENT = "awaiting_payment", "Awaiting Payment"
        CONFIRMED = "confirmed", "Confirmed"
        REJECTED = "rejected", "Rejected"
        EXPIRED = "expired", "Expired"

    reference = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="waterpark_bookings",
    )
    package = models.ForeignKey(
        WaterparkPackage,
        on_delete=models.PROTECT,
        related_name="bookings",
    )
    slot = models.ForeignKey(
        WaterparkSlot,
        on_delete=models.PROTECT,
        related_name="bookings",
    )
    ticket_count = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1)]
    )
    unit_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
    )
    total_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_waterpark_bookings",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reservation_expires_at = models.DateTimeField(
        null=True,
        blank=True,
        db_index=True,
    )
    decision_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["slot", "status"],
                name="wp_booking_slot_status_idx",
            ),
            models.Index(
                fields=["customer", "-created_at"],
                name="wp_booking_customer_date_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(ticket_count__gt=0),
                name="waterpark_booking_tickets_positive",
            ),
        ]

    def __str__(self):
        return f"{self.reference} - {self.get_status_display()}"


class WaterparkSettings(models.Model):
    id = models.PositiveSmallIntegerField(
        primary_key=True,
        default=1,
        editable=False,
    )
    booking_enabled = models.BooleanField(default=False)
    age_restrictions = models.TextField(blank=True)
    visitor_instructions = models.TextField(blank=True)
    pending_request_expiry_hours = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1)],
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Waterpark Settings"
        verbose_name_plural = "Waterpark Settings"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise TypeError("Waterpark settings cannot be deleted.")

    def __str__(self):
        return "Waterpark Settings"
