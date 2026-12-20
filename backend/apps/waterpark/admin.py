from django.contrib import admin

from .models import (
    WaterparkFacility,
    WaterparkImage,
    WaterparkPackage,
    WaterparkSlot,
    WaterparkBooking,
    WaterparkSettings,
)


@admin.register(WaterparkFacility)
class WaterparkFacilityAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "display_order", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "description")
    prepopulated_fields = {"slug": ("name",)}
    ordering = ("display_order", "name")


@admin.register(WaterparkImage)
class WaterparkImageAdmin(admin.ModelAdmin):
    list_display = (
        "caption",
        "facility",
        "display_order",
        "is_active",
        "uploaded_by",
    )
    list_filter = ("is_active", "facility")
    search_fields = ("caption", "alt_text", "cloudinary_public_id")
    ordering = ("display_order", "-created_at")
    readonly_fields = ("image_url", "cloudinary_public_id", "created_at")


@admin.register(WaterparkPackage)
class WaterparkPackageAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "price_per_person",
        "is_active",
        "display_order",
    )
    list_filter = ("is_active",)
    search_fields = ("name", "description")
    prepopulated_fields = {"slug": ("name",)}
    ordering = ("display_order", "name")


@admin.register(WaterparkSlot)
class WaterparkSlotAdmin(admin.ModelAdmin):
    list_display = (
        "date",
        "start_time",
        "end_time",
        "max_people",
        "max_groups",
        "is_active",
    )
    list_filter = ("date", "is_active")
    ordering = ("date", "start_time")


@admin.register(WaterparkBooking)
class WaterparkBookingAdmin(admin.ModelAdmin):
    list_display = (
        "reference",
        "customer",
        "package",
        "slot",
        "ticket_count",
        "status",
        "created_at",
    )
    list_filter = ("status", "slot__date")
    search_fields = (
        "reference",
        "customer__username",
        "customer__email",
    )
    readonly_fields = (
        "reference",
        "customer",
        "package",
        "slot",
        "ticket_count",
        "unit_price",
        "total_amount",
        "created_at",
        "updated_at",
    )


@admin.register(WaterparkSettings)
class WaterparkSettingsAdmin(admin.ModelAdmin):
    list_display = ("booking_enabled", "pending_request_expiry_hours", "updated_at")
    readonly_fields = ("updated_at",)

    def has_add_permission(self, request):
        return not WaterparkSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False