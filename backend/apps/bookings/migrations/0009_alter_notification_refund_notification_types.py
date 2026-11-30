from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("bookings", "0008_alter_notification_notification_type"),
    ]

    operations = [
        migrations.AlterField(
            model_name="notification",
            name="notification_type",
            field=models.CharField(
                max_length=30,
                choices=[
                    ("booking_request", "Booking Request"),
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
                ],
            ),
        ),
    ]
