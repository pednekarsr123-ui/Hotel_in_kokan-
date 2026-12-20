
from django.contrib import admin, messages
from django.utils import timezone

from .models import (
    Booking,
    Payment,
    PaymentReceipt,
    PaymentWebhookEvent,
    RefundRequest,
)
from .payment_utils import get_razorpay_credentials
from .refund_utils import submit_or_refresh_provider_refund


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
        "provider_refund_id",
    )

    list_filter = (
        "status",
        "requested_at",
    )

    search_fields = (
        "requester__username",
        "payment__provider_payment_id",
        "payment__provider_order_id",
        "provider_refund_id",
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
        "process_approved_refunds",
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
                "No provider refund has been initiated yet.",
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

    @admin.action(
        description="Process approved refunds through Razorpay Test Mode"
    )
    def process_approved_refunds(self, request, queryset):
        if not self.can_review_refunds(request):
            self.message_user(
                request,
                "You do not have permission to process refunds.",
                level=messages.ERROR,
            )
            return

        # REFUND_ADMIN_TEST_MODE_GUARD
        try:
            key_id, _key_secret = get_razorpay_credentials()
        except Exception:
            self.message_user(
                request,
                "Razorpay credentials are not configured. No refunds were processed.",
                level=messages.ERROR,
            )
            return

        if not isinstance(key_id, str) or not key_id.startswith("rzp_test_"):
            self.message_user(
                request,
                "Refund processing is locked to Razorpay Test Mode in this phase. No refunds were processed.",
                level=messages.ERROR,
            )
            return

        eligible = queryset.filter(
            status__in=("approved", "processing")
        ).exclude(
            requester=request.user
        )

        excluded_self = queryset.filter(
            status__in=("approved", "processing"),
            requester=request.user,
        ).count()

        refund_ids = list(
            eligible.values_list("pk", flat=True)
        )

        succeeded_count = 0
        processing_count = 0
        failed_count = 0
        error_count = 0

        for refund_id in refund_ids:
            try:
                refund = (
                    RefundRequest.objects
                    .select_related("payment")
                    .get(pk=refund_id)
                )

                result = submit_or_refresh_provider_refund(refund)

                if result.status == "succeeded":
                    succeeded_count += 1

                elif result.status == "processing":
                    processing_count += 1

                elif result.status == "failed":
                    failed_count += 1

                self.message_user(
                    request,
                    (
                        f"Refund #{result.pk}: "
                        f"{result.status.upper()}."
                    ),
                    level=(
                        messages.SUCCESS
                        if result.status == "succeeded"
                        else messages.WARNING
                    ),
                )

            except Exception as exc:
                error_count += 1

                self.message_user(
                    request,
                    (
                        f"Refund #{refund_id} could not be processed: "
                        f"{type(exc).__name__}: {str(exc)[:250]}"
                    ),
                    level=messages.ERROR,
                )

        self.message_user(
            request,
            (
                "Refund processing summary — "
                f"Succeeded: {succeeded_count}, "
                f"Processing: {processing_count}, "
                f"Failed: {failed_count}, "
                f"Errors: {error_count}."
            ),
            level=messages.INFO,
        )

        if excluded_self:
            self.message_user(
                request,
                f"{excluded_self} request(s) skipped because "
                "reviewers cannot process their own requests.",
                level=messages.WARNING,
            )

        if not refund_ids and not excluded_self:
            self.message_user(
                request,
                "No approved or processing refunds were selected.",
                level=messages.WARNING,
            )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return self.can_review_refunds(request)

    def has_delete_permission(self, request, obj=None):
        return False
