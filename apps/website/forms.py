from django import forms

from .models import ContactMessage


class ContactForm(forms.ModelForm):
    website = forms.CharField(required=False, label="Leave this empty",
                              widget=forms.TextInput(attrs={"autocomplete": "off", "tabindex": "-1"}))  # honeypot

    class Meta:
        model = ContactMessage
        fields = ["name", "email", "phone", "subject", "message"]
        widgets = {"message": forms.Textarea(attrs={"rows": 6})}

    def clean_website(self):
        if self.cleaned_data.get("website"):
            raise forms.ValidationError("Spam detected.")
        return ""

    def clean_message(self):
        text = (self.cleaned_data.get("message") or "").strip()
        if len(text) < 10:
            raise forms.ValidationError("Please write a little more (at least 10 characters).")
        if text.count("http://") + text.count("https://") > 3:
            raise forms.ValidationError("Please remove some of the links from your message.")
        return text
