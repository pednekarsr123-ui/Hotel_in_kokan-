from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("bookings", "0015_payment_hall_booking_merchant_account"),
    ]

    operations = [
        migrations.AddField(
            model_name="payment",
            name="captured_amount",
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=12, null=True),
        ),
        migrations.AddField(
            model_name="payment",
            name="captured_currency",
            field=models.CharField(blank=True, max_length=3),
        ),
        migrations.AlterField(
            model_name="payment",
            name="status",
            field=models.CharField(
                choices=[
                    ("created", "Created"),
                    ("authorized", "Authorized"),
                    ("captured", "Captured"),
                    ("failed", "Failed"),
                    ("refunded", "Refunded"),
                    ("late_paid_review", "Late Payment Review"),
                    ("amount_mismatch_review", "Captured Amount Mismatch - Review Required"),
                ],
                default="created",
                max_length=30,
            ),
        ),
    ]
