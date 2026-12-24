from django.db import migrations, models
import django.db.models.deletion


def assign_existing_merchant_accounts(apps, schema_editor):
    # All payments created before merchant separation used the shared legacy
    # credentials. Preserve that exact account identity so in-flight orders,
    # verification, webhooks and refunds continue to use their original keys.
    Payment = apps.get_model("bookings", "Payment")
    Payment.objects.all().update(provider_account="konkan")



class Migration(migrations.Migration):
    dependencies = [
        ("bookings", "0014_payment_provider_mode"),
        ("weddinghall", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="payment",
            name="hall_booking",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                related_name="payments", to="weddinghall.hallbooking",
            ),
        ),
        migrations.AddField(
            model_name="payment",
            name="provider_account",
            field=models.CharField(
                choices=[("konkan", "Konkan Kinara"), ("rajgad", "Rajgad Resort")],
                db_index=True, default="konkan",
                help_text="Merchant account that owns this Razorpay payment.",
                max_length=10,
            ),
        ),
        migrations.RemoveConstraint(
            model_name="payment",
            name="payment_one_booking_type",
        ),
        migrations.AddConstraint(
            model_name="payment",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(booking__isnull=False, waterpark_booking__isnull=True, hall_booking__isnull=True)
                    | models.Q(booking__isnull=True, waterpark_booking__isnull=False, hall_booking__isnull=True)
                    | models.Q(booking__isnull=True, waterpark_booking__isnull=True, hall_booking__isnull=False)
                ),
                name="payment_one_booking_type",
            ),
        ),
        migrations.RunPython(assign_existing_merchant_accounts, migrations.RunPython.noop),
    ]
