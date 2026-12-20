# Initial Rajgad Resort wedding/function hall schema.
import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = [
        ('hotels', '0007_room_total_rooms'),
        ('accounts', '0005_emailotp'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.CreateModel(
            name='HallProfile',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('title', models.CharField(default='Mangal Karyalay', max_length=180)),
                ('description', models.TextField(blank=True)),
                ('address', models.CharField(blank=True, max_length=255)),
                ('guest_capacity', models.PositiveIntegerField(blank=True, null=True)),
                ('rental_price', models.DecimalField(blank=True, decimal_places=2, max_digits=12, null=True, validators=[django.core.validators.MinValueValidator(0)])),
                ('amenities', models.JSONField(blank=True, default=list)),
                ('wedding_shoot_video_url', models.URLField(blank=True, max_length=1000)),
                ('is_published', models.BooleanField(default=False)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('hotel', models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name='wedding_hall', to='hotels.hotel')),
            ],
        ),
        migrations.CreateModel(
            name='DecorationPackage',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=150)), ('description', models.TextField(blank=True)),
                ('price', models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True, validators=[django.core.validators.MinValueValidator(0)])),
                ('image_url', models.URLField(blank=True, max_length=1000)), ('is_active', models.BooleanField(default=True)),
                ('display_order', models.PositiveSmallIntegerField(default=0)),
                ('hall', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='decoration_packages', to='weddinghall.hallprofile')),
            ], options={'ordering': ['display_order', 'name']},
        ),
        migrations.CreateModel(
            name='HallImage',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('image_url', models.URLField(max_length=1000)), ('cloudinary_public_id', models.CharField(blank=True, max_length=255, null=True, unique=True)),
                ('alt_text', models.CharField(blank=True, max_length=255)), ('caption', models.CharField(blank=True, max_length=255)),
                ('display_order', models.PositiveIntegerField(default=0)), ('created_at', models.DateTimeField(auto_now_add=True)),
                ('hall', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='images', to='weddinghall.hallprofile')),
            ], options={'ordering': ['display_order', '-created_at']},
        ),
        migrations.CreateModel(
            name='ShootService',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('title', models.CharField(max_length=150)), ('description', models.TextField(blank=True)),
                ('video_url', models.URLField(blank=True, max_length=1000)),
                ('price', models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True, validators=[django.core.validators.MinValueValidator(0)])),
                ('is_active', models.BooleanField(default=True)),
                ('hall', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='shoot_services', to='weddinghall.hallprofile')),
            ],
        ),
        migrations.CreateModel(
            name='HallSlot',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('date', models.DateField()), ('start_time', models.TimeField()), ('end_time', models.TimeField()),
                ('is_available', models.BooleanField(default=True)), ('notes', models.CharField(blank=True, max_length=255)),
                ('hall', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='slots', to='weddinghall.hallprofile')),
            ], options={'ordering': ['date', 'start_time']},
        ),
        migrations.CreateModel(
            name='HallBooking',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('event_type', models.CharField(max_length=100)), ('expected_guests', models.PositiveIntegerField(validators=[django.core.validators.MinValueValidator(1)])),
                ('customer_notes', models.TextField(blank=True)), ('status', models.CharField(choices=[('pending', 'Pending Owner Review'), ('approved', 'Approved'), ('rejected', 'Rejected'), ('cancelled', 'Cancelled')], db_index=True, default='pending', max_length=20)),
                ('decision_note', models.TextField(blank=True)), ('reviewed_at', models.DateTimeField(blank=True, null=True)), ('created_at', models.DateTimeField(auto_now_add=True)),
                ('customer', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='wedding_hall_bookings', to=settings.AUTH_USER_MODEL)),
                ('hall', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='bookings', to='weddinghall.hallprofile')),
                ('reviewed_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='reviewed_hall_bookings', to=settings.AUTH_USER_MODEL)),
                ('slot', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='bookings', to='weddinghall.hallslot')),
            ], options={'ordering': ['-created_at']},
        ),
        migrations.AddConstraint(model_name='hallslot', constraint=models.UniqueConstraint(fields=('hall', 'date', 'start_time', 'end_time'), name='wh_unique_hall_slot')),
        migrations.AddConstraint(model_name='hallslot', constraint=models.CheckConstraint(condition=models.Q(('end_time__gt', models.F('start_time'))), name='wh_slot_end_after_start')),
        migrations.AddConstraint(model_name='hallbooking', constraint=models.UniqueConstraint(condition=models.Q(('status__in', ['pending', 'approved'])), fields=('slot',), name='wh_one_active_booking_slot')),
    ]
