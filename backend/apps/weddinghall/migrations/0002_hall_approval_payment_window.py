from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("weddinghall", "0001_initial"),
        ("bookings", "0014_payment_provider_mode"),
    ]

    operations = [
        migrations.AddField(
            model_name="hallbooking",
            name="approved_amount",
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=12, null=True),
        ),
        migrations.AddField(
            model_name="hallbooking",
            name="payment_expires_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name="hallbooking",
            name="status",
            field=models.CharField(
                choices=[
                    ("pending", "Pending Owner Review"),
                    ("approved", "Approved"),
                    ("rejected", "Rejected"),
                    ("cancelled", "Cancelled"),
                    ("confirmed", "Confirmed"),
                    ("payment_review", "Payment Requires Review"),
                    ("payment_expired", "Payment Window Expired"),
                ],
                db_index=True, default="pending", max_length=20,
            ),
        ),
        migrations.RemoveConstraint(
            model_name="hallbooking",
            name="wh_one_active_booking_slot",
        ),
        migrations.AddConstraint(
            model_name="hallbooking",
            constraint=models.UniqueConstraint(
                condition=models.Q(status__in=["pending", "approved", "confirmed", "payment_review"]),
                fields=("slot",), name="wh_one_active_booking_slot",
            ),
        ),
    ]
