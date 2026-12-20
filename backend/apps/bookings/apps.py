from django.apps import AppConfig


class BookingsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.bookings"

    def ready(self):
        # Register notification email post-commit signal handlers.
        from . import signals  # noqa: F401
