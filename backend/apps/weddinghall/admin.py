from django.contrib import admin
from .models import HallProfile, HallImage, DecorationPackage, ShootService, HallSlot, HallBooking

admin.site.register(HallProfile)
admin.site.register(HallImage)
admin.site.register(DecorationPackage)
admin.site.register(ShootService)
admin.site.register(HallSlot)
admin.site.register(HallBooking)
