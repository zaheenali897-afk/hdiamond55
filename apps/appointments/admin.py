from django.contrib import admin

from .models import Appointment
from .services import save_and_notify


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ("name", "date", "time", "kind", "status")
    list_filter = ("status", "kind")

    def save_model(self, request, obj, form, change):
        save_and_notify(obj, lambda: super(AppointmentAdmin, self).save_model(request, obj, form, change))
