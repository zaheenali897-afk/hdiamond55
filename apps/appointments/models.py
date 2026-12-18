from django.conf import settings
from django.db import models


class Appointment(models.Model):
    class Kind(models.TextChoices):
        IN_PERSON = "in_person", "In person — Hatton Garden"
        VIDEO = "video", "Video call"

    class Slot(models.TextChoices):
        S1000 = "10:00", "10:00"
        S1130 = "11:30", "11:30"
        S1300 = "13:00", "13:00"
        S1430 = "14:30", "14:30"
        S1600 = "16:00", "16:00"

    class Status(models.TextChoices):
        REQUESTED = "requested", "Requested"
        CONFIRMED = "confirmed", "Confirmed"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="appointments")
    name = models.CharField(max_length=120)
    email = models.EmailField()
    phone = models.CharField(max_length=40)
    kind = models.CharField("Appointment type", max_length=20, choices=Kind.choices, default=Kind.IN_PERSON)
    date = models.DateField()
    time = models.CharField(max_length=5, choices=Slot.choices)
    interest = models.CharField("Interested in", max_length=120, blank=True)
    message = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.REQUESTED, db_index=True)
    staff_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "time"]

    def __str__(self):
        return f"{self.name} — {self.date:%d %b %Y} {self.time}"
