# Generated for Hotel in Konkan notification support.
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("bookings", "0012_notification_waterpark_booking_and_more"),
        ("weddinghall", "0001_initial"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="notification",
            name="notif_one_booking_type",
        ),
        migrations.AddField(
            model_name="notification",
            name="hall_booking",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="notifications",
                to="weddinghall.hallbooking",
            ),
        ),
        migrations.AddConstraint(
            model_name="notification",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(booking__isnull=False, waterpark_booking__isnull=True, hall_booking__isnull=True)
                    | models.Q(booking__isnull=True, waterpark_booking__isnull=False, hall_booking__isnull=True)
                    | models.Q(booking__isnull=True, waterpark_booking__isnull=True, hall_booking__isnull=False)
                ),
                name="notif_one_booking_type",
            ),
        ),
    ]
