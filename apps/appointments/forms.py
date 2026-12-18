import datetime

from django import forms

from .models import Appointment


class AppointmentForm(forms.ModelForm):
    class Meta:
        model = Appointment
        fields = ["name", "email", "phone", "kind", "date", "time", "interest", "message"]
        widgets = {
            "date": forms.DateInput(attrs={"type": "date"}),
            "kind": forms.RadioSelect,
            "message": forms.Textarea(attrs={"rows": 4, "placeholder": "Tell us about the piece you have in mind, budget, or bring references."}),
            "interest": forms.TextInput(attrs={"placeholder": "e.g. Engagement ring, wedding bands"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["date"].widget.attrs["min"] = (datetime.date.today() + datetime.timedelta(days=1)).isoformat()

    def clean_date(self):
        date = self.cleaned_data["date"]
        if date <= datetime.date.today():
            raise forms.ValidationError("Please choose a date from tomorrow onwards.")
        if date.weekday() == 0:
            raise forms.ValidationError("The workshop is closed on Mondays. Please choose another day.")
        return date

    def clean(self):
        cleaned = super().clean()
        date, time = cleaned.get("date"), cleaned.get("time")
        if date and time and Appointment.objects.filter(date=date, time=time).exclude(
                status=Appointment.Status.CANCELLED).exists():
            self.add_error("time", "That time is already booked. Please choose another slot.")
        return cleaned
