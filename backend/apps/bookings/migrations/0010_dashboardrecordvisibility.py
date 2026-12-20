from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("bookings", "0009_alter_notification_refund_notification_types"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="DashboardRecordVisibility",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("record_type", models.CharField(choices=[("notification", "Notification"), ("booking", "Booking"), ("payment", "Payment"), ("refund", "Refund")], max_length=20)),
                ("record_id", models.PositiveBigIntegerField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="dashboard_record_visibility", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ["-created_at"],
                "indexes": [
                    models.Index(fields=["user", "record_type"], name="dash_vis_user_type_idx"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("user", "record_type", "record_id"), name="uniq_dash_record_visibility"),
                ],
            },
        ),
    ]
