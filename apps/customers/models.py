from django.conf import settings
from django.db import models


class Address(models.Model):
    """A saved shipping address. Customers can keep several; one is the default."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="addresses")
    full_name = models.CharField(max_length=120)
    phone = models.CharField(max_length=40)
    line1 = models.CharField("Address line 1", max_length=200)
    line2 = models.CharField("Address line 2", max_length=200, blank=True)
    city = models.CharField(max_length=100)
    postcode = models.CharField(max_length=20)
    country = models.CharField(max_length=60, default="United Kingdom")
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_default", "-created_at"]
        verbose_name_plural = "addresses"

    def __str__(self):
        return f"{self.full_name}, {self.line1}, {self.city} {self.postcode}"

    def save(self, *args, **kwargs):
        if not self.pk and not Address.objects.filter(user=self.user).exists():
            self.is_default = True  # first address becomes the default
        super().save(*args, **kwargs)
        if self.is_default:
            Address.objects.filter(user=self.user).exclude(pk=self.pk).update(is_default=False)


class LoginThrottle(models.Model):
    """Counter of recent wrong passwords (see throttle.py). Temporary, and separate from sessions and bags.
    `key` is a one-way hash: no email, username or IP address is stored."""

    key = models.CharField(max_length=64, unique=True, editable=False)
    failures = models.PositiveIntegerField(default=0)
    expires_at = models.DateTimeField(db_index=True)

    def __str__(self):
        return f"{self.key[:8]}… ({self.failures})"
