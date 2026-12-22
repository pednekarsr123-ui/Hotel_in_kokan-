from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("bookings", "0013_notification_hall_booking"),
    ]

    operations = [
        migrations.AddField(
            model_name="payment",
            name="provider_mode",
            field=models.CharField(
                choices=[("test", "Test"), ("live", "Live")],
                db_index=True,
                default="test",
                help_text="Razorpay credential mode used to create this payment.",
                max_length=10,
            ),
        ),
    ]
