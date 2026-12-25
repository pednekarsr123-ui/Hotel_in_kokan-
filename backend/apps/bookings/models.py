from django.conf import settings
from django.db import models


class Booking(models.Model):
    STATUS = [
        ("pending", "Pending Owner Review"),
        ("awaiting_payment", "Awaiting Payment"),
        ("confirmed", "Confirmed"),
        ("rejected", "Rejected"),
        ("cancelled", "Cancelled"),
        ("expired", "Payment Hold Expired"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="bookings"
    )

    hotel = models.ForeignKey(
        "hotels.Hotel",
        on_delete=models.PROTECT,
        related_name="bookings"
    )

    room = models.ForeignKey(
        "hotels.Room",
        on_delete=models.PROTECT,
        related_name="bookings",
        null=True,
        blank=True
    )

    check_in = models.DateField()
    check_out = models.DateField()
    guests = models.PositiveSmallIntegerField(default=1)
    room_count = models.PositiveSmallIntegerField(default=1)

    total_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0
    )

    advance_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0
    )

    balance_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0
    )

    customer_note = models.TextField(blank=True)

    status = models.CharField(
        max_length=20,
        choices=STATUS,
        default="pending"
    )

    owner_response_due_at = models.DateTimeField(
        null=True,
        blank=True
    )

    owner_overdue_notified_at = models.DateTimeField(
        null=True,
        blank=True
    )
    hold_expires_at = models.DateTimeField(
        null=True,
        blank=True
    )

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Booking #{self.pk} - {self.user}"


class Notification(models.Model):
    TYPES = [
        ("booking_request", "Booking Request"),
        ("booking_request_overdue", "Booking Request Overdue"),
        ("booking_approved", "Booking Approved"),
        ("booking_rejected", "Booking Rejected"),
        ("booking_expired", "Booking Hold Expired"),
        ("booking_confirmed", "Booking Confirmed"),
        ("booking_cancelled", "Booking Cancelled"),
        ("payment_received", "Payment Received"),
        ("payment_review", "Payment Requires Review"),
        ("review_received", "Guest Review Received"),
        ("review_replied", "Review Reply Posted"),
        ("refund_processing", "Refund Processing"),
        ("refund_succeeded", "Refund Completed"),
        ("refund_failed", "Refund Failed"),
    ]

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications"
    )

    booking = models.ForeignKey(
        Booking,
        on_delete=models.CASCADE,
        related_name="notifications",
        null=True,
        blank=True,
    )

    waterpark_booking = models.ForeignKey(
        "waterpark.WaterparkBooking",
        on_delete=models.CASCADE,
        related_name="notifications",
        null=True,
        blank=True,
    )

    hall_booking = models.ForeignKey(
        "weddinghall.HallBooking",
        on_delete=models.CASCADE,
        related_name="notifications",
        null=True,
        blank=True,
    )

    notification_type = models.CharField(
        max_length=30,
        choices=TYPES
    )

    title = models.CharField(max_length=180)
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(booking__isnull=False, waterpark_booking__isnull=True, hall_booking__isnull=True)
                    | models.Q(booking__isnull=True, waterpark_booking__isnull=False, hall_booking__isnull=True)
                    | models.Q(booking__isnull=True, waterpark_booking__isnull=True, hall_booking__isnull=False)
                ),
                name="notif_one_booking_type",
            ),
        ]

    def __str__(self):
        return f"{self.title} - {self.recipient}"


class Payment(models.Model):
    STATUS = [
        ("created", "Created"),
        ("authorized", "Authorized"),
        ("captured", "Captured"),
        ("failed", "Failed"),
        ("refunded", "Refunded"),
        ("late_paid_review", "Late Payment Review"),
        ("amount_mismatch_review", "Captured Amount Mismatch - Review Required"),
    ]

    booking = models.ForeignKey(
        Booking,
        on_delete=models.PROTECT,
        related_name="payments",
        null=True,
        blank=True,
    )

    waterpark_booking = models.ForeignKey(
        "waterpark.WaterparkBooking",
        on_delete=models.PROTECT,
        related_name="payments",
        null=True,
        blank=True,
    )

    hall_booking = models.ForeignKey(
        "weddinghall.HallBooking",
        on_delete=models.PROTECT,
        related_name="payments",
        null=True,
        blank=True,
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="payments"
    )

    provider = models.CharField(
        max_length=30,
        default="razorpay"
    )

    provider_account = models.CharField(
        max_length=10,
        choices=[("konkan", "Konkan Kinara"), ("rajgad", "Rajgad Resort")],
        default="konkan",
        db_index=True,
        help_text="Merchant account that owns this Razorpay payment.",
    )

    provider_mode = models.CharField(
        max_length=10,
        choices=[("test", "Test"), ("live", "Live")],
        default="test",
        db_index=True,
        help_text="Razorpay credential mode used to create this payment.",
    )

    provider_order_id = models.CharField(
        max_length=100,
        unique=True,
        null=True,
        blank=True
    )

    provider_payment_id = models.CharField(
        max_length=100,
        unique=True,
        null=True,
        blank=True
    )

    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    # Keep the expected order amount above unchanged; these fields record
    # what the provider actually captured when the values do not match.
    captured_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )

    captured_currency = models.CharField(
        max_length=3,
        blank=True,
    )

    currency = models.CharField(
        max_length=3,
        default="INR"
    )

    status = models.CharField(
        max_length=30,
        choices=STATUS,
        default="created"
    )

    receipt = models.CharField(
        max_length=100,
        blank=True
    )

    method = models.CharField(
        max_length=40,
        blank=True
    )

    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(booking__isnull=False, waterpark_booking__isnull=True, hall_booking__isnull=True)
                    | models.Q(booking__isnull=True, waterpark_booking__isnull=False, hall_booking__isnull=True)
                    | models.Q(booking__isnull=True, waterpark_booking__isnull=True, hall_booking__isnull=False)
                ),
                name="payment_one_booking_type",
            ),
        ]

    def __str__(self):
        if self.booking_id is not None:
            booking_label = f"Hotel Booking #{self.booking_id}"
        elif self.waterpark_booking_id is not None:
            booking_label = f"Waterpark Booking #{self.waterpark_booking_id}"
        else:
            booking_label = f"Wedding Hall Booking #{self.hall_booking_id}"

        return f"Payment #{self.pk} - {booking_label}"


class PaymentReceipt(models.Model):
    payment = models.OneToOneField(
        Payment,
        on_delete=models.PROTECT,
        related_name="digital_receipt"
    )

    receipt_number = models.CharField(
        max_length=50,
        unique=True
    )

    snapshot = models.JSONField()

    issued_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-issued_at"]

    def __str__(self):
        return self.receipt_number


class PaymentWebhookEvent(models.Model):
    provider_event_id = models.CharField(
        max_length=150,
        unique=True
    )

    event_type = models.CharField(max_length=100)
    processed = models.BooleanField(default=False)
    received_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-received_at"]

    def __str__(self):
        return f"{self.event_type} - {self.provider_event_id}"


class RefundRequest(models.Model):
    STATUS = [
        ("pending", "Pending Review"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
        ("processing", "Processing"),
        ("succeeded", "Succeeded"),
        ("failed", "Failed"),
    ]

    payment = models.ForeignKey(
        Payment,
        on_delete=models.PROTECT,
        related_name="refund_requests"
    )

    requester = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="refund_requests"
    )

    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    reason = models.TextField()

    status = models.CharField(
        max_length=20,
        choices=STATUS,
        default="pending"
    )

    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="reviewed_refund_requests",
        null=True,
        blank=True
    )

    review_notes = models.TextField(blank=True)

    provider_refund_id = models.CharField(
        max_length=100,
        unique=True,
        null=True,
        blank=True
    )

    requested_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-requested_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="refund_amount_positive"
            )
        ]

    def __str__(self):
        return (
            f"Refund #{self.pk} - Payment #{self.payment_id} "
            f"- {self.amount} - {self.status}"
        )


class DashboardRecordVisibility(models.Model):
    RECORD_TYPES = [
        ("notification", "Notification"),
        ("booking", "Booking"),
        ("payment", "Payment"),
        ("refund", "Refund"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="dashboard_record_visibility",
    )
    record_type = models.CharField(max_length=20, choices=RECORD_TYPES)
    record_id = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "record_type", "record_id"],
                name="uniq_dash_record_visibility",
            )
        ]
        indexes = [
            models.Index(
                fields=["user", "record_type"],
                name="dash_vis_user_type_idx",
            )
        ]

    def __str__(self):
        return f"{self.user_id}: {self.record_type} #{self.record_id}"




