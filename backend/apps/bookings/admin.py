
from django.contrib import admin, messages
from django.utils import timezone

from .models import (
    Booking,
    Payment,
    PaymentReceipt,
    PaymentWebhookEvent,
    RefundRequest,
)


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "hotel",
        "check_in",
        "check_out",
        "status",
    )

    list_filter = ("status",)


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "booking",
        "user",
        "amount",
        "currency",
        "status",
        "paid_at",
    )

    list_filter = ("status", "provider", "currency")
    search_fields = (
        "provider_order_id",
        "provider_payment_id",
        "user__username",
    )

    readonly_fields = (
        "created_at",
        "paid_at",
    )


@admin.register(PaymentReceipt)
class PaymentReceiptAdmin(admin.ModelAdmin):
    list_display = (
        "receipt_number",
        "payment",
        "issued_at",
    )

    search_fields = (
        "receipt_number",
        "payment__provider_payment_id",
    )

    readonly_fields = (
        "payment",
        "receipt_number",
        "snapshot",
        "issued_at",
    )


@admin.register(PaymentWebhookEvent)
class PaymentWebhookEventAdmin(admin.ModelAdmin):
    list_display = (
        "provider_event_id",
        "event_type",
        "processed",
        "received_at",
    )

    list_filter = ("event_type", "processed")
    search_fields = ("provider_event_id",)

    readonly_fields = (
        "provider_event_id",
        "event_type",
        "received_at",
        "processed_at",
    )


@admin.register(RefundRequest)
class RefundRequestAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "payment",
        "requester",
        "amount",
        "status",
        "requested_at",
        "reviewed_by",
    )

    list_filter = (
        "status",
        "requested_at",
    )

    search_fields = (
        "requester__username",
        "payment__provider_payment_id",
        "payment__provider_order_id",
        "reason",
    )

    readonly_fields = (
        "payment",
        "requester",
        "amount",
        "reason",
        "status",
        "reviewed_by",
        "review_notes",
        "provider_refund_id",
        "requested_at",
        "reviewed_at",
        "processed_at",
    )

    ordering = ("-requested_at",)

    actions = (
        "approve_refund_requests",
        "reject_refund_requests",
    )

    def can_review_refunds(self, request):
        return (
            request.user.is_superuser
            or request.user.has_perm(
                "bookings.change_refundrequest"
            )
        )

    @admin.action(description="Approve selected pending refund requests")
    def approve_refund_requests(self, request, queryset):
        if not self.can_review_refunds(request):
            self.message_user(
                request,
                "You do not have permission to approve refunds.",
                level=messages.ERROR,
            )
            return

        eligible = queryset.filter(
            status="pending"
        ).exclude(
            requester=request.user
        )

        excluded_self = queryset.filter(
            status="pending",
            requester=request.user,
        ).count()

        count = eligible.update(
            status="approved",
            reviewed_by=request.user,
            reviewed_at=timezone.now(),
            review_notes="Approved by staff through Django Admin.",
        )

        if count:
            self.message_user(
                request,
                f"{count} refund request(s) approved. "
                "No payment provider refund was initiated.",
                level=messages.SUCCESS,
            )

        if excluded_self:
            self.message_user(
                request,
                f"{excluded_self} request(s) skipped because "
                "reviewers cannot approve their own requests.",
                level=messages.WARNING,
            )

        if count == 0 and excluded_self == 0:
            self.message_user(
                request,
                "No pending refund requests were eligible for approval.",
                level=messages.WARNING,
            )

    @admin.action(description="Reject selected pending refund requests")
    def reject_refund_requests(self, request, queryset):
        if not self.can_review_refunds(request):
            self.message_user(
                request,
                "You do not have permission to reject refunds.",
                level=messages.ERROR,
            )
            return

        eligible = queryset.filter(
            status="pending"
        ).exclude(
            requester=request.user
        )

        excluded_self = queryset.filter(
            status="pending",
            requester=request.user,
        ).count()

        count = eligible.update(
            status="rejected",
            reviewed_by=request.user,
            reviewed_at=timezone.now(),
            review_notes="Rejected by staff through Django Admin.",
        )

        if count:
            self.message_user(
                request,
                f"{count} refund request(s) rejected.",
                level=messages.SUCCESS,
            )

        if excluded_self:
            self.message_user(
                request,
                f"{excluded_self} request(s) skipped because "
                "reviewers cannot review their own requests.",
                level=messages.WARNING,
            )

        if count == 0 and excluded_self == 0:
            self.message_user(
                request,
                "No pending refund requests were eligible for rejection.",
                level=messages.WARNING,
            )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return self.can_review_refunds(request)

    def has_delete_permission(self, request, obj=None):
        return False
