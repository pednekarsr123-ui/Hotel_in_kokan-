from django.contrib import admin

from .models import StayReview


@admin.register(StayReview)
class StayReviewAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "hotel",
        "user",
        "rating",
        "is_published",
        "created_at",
    )
    list_filter = ("is_published", "rating", "hotel")
    search_fields = (
        "title",
        "comment",
        "hotel__name",
        "user__username",
        "user__email",
    )
    readonly_fields = ("created_at", "updated_at", "owner_replied_at")
