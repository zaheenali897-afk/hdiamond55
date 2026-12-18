from django.contrib import admin

from .models import Appointment

admin.site.register(Appointment, list_display=("name", "date", "time", "kind", "status"), list_filter=("status", "kind"))
