"""Appointment emails: request received (customer + staff) and confirmed (customer)."""
from django.db import transaction

from apps.website.emails import send_email, send_staff_email
from apps.website.models import SiteSettings

from .models import Appointment


def _details(appt):
    return f"Date: {appt.date:%A %d %B %Y}\nTime: {appt.time}\nType: {appt.get_kind_display()}\n"


def _contact(site):
    return f"\nNeed to change something? Call {site.phone} or email {site.email}.\n\n{site.site_name}\n{site.address}\n"


def send_request_emails(appt):
    site = SiteSettings.load()
    # The visitor's own message is not repeated here: anyone can type any email address into the form.
    send_email("We've received your appointment request",
               f"Hello {appt.name},\n\nThank you. We've received your appointment request:\n\n{_details(appt)}\n"
               "This is not confirmed yet. We'll email you again once it is.\n" + _contact(site),
               appt.email, reply_to=site.email)
    send_staff_email(f"New appointment request: {appt.date:%d %b %Y} at {appt.time}",
                     f"New appointment request from the website.\n\n{_details(appt)}\nName: {appt.name}\n"
                     f"Email: {appt.email}\nPhone: {appt.phone}\nInterested in: {appt.interest or '-'}\n\n"
                     f"Message:\n{appt.message or '-'}\n\nConfirm it in Dashboard › Appointments (set the status to "
                     "Confirmed): the customer is then emailed automatically.\n", reply_to=appt.email)


def send_confirmation_email(appt):
    site = SiteSettings.load()
    send_email("Your appointment is confirmed",
               f"Hello {appt.name},\n\nYour appointment is confirmed:\n\n{_details(appt)}" + _contact(site),
               appt.email, reply_to=site.email)


def save_and_notify(appt, save):
    """Run `save()` and email the customer only if this save changed the status to Confirmed.
    The row is locked while the old status is read, so two staff saving together send one email."""
    with transaction.atomic():
        old_status = (Appointment.objects.select_for_update().filter(pk=appt.pk).values_list("status", flat=True).first()
                      if appt.pk else None)
        result = save()
        if appt.status == Appointment.Status.CONFIRMED and old_status != Appointment.Status.CONFIRMED:
            transaction.on_commit(lambda: send_confirmation_email(appt))
    return result
