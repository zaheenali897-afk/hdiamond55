"""Cash on delivery stays as it was (now managed in Dashboard › Payments), and a list of currencies to choose from. Pounds are the
only currency in use until a provider that takes others is switched on."""
from decimal import Decimal

from django.db import migrations

ACTIVE = [("GBP", "British pound", "£", 2), ("USD", "US dollar", "$", 2), ("EUR", "Euro", "€", 2), ("CAD", "Canadian dollar", "CA$", 2),
          ("AUD", "Australian dollar", "A$", 2), ("AED", "UAE dirham", "", 2), ("SAR", "Saudi riyal", "", 2), ("PKR", "Pakistani rupee", "Rs ", 2)]
OTHERS = [("CHF", "Swiss franc", "", 2), ("NZD", "New Zealand dollar", "NZ$", 2), ("SGD", "Singapore dollar", "S$", 2),
          ("HKD", "Hong Kong dollar", "HK$", 2), ("JPY", "Japanese yen", "¥", 0), ("INR", "Indian rupee", "₹", 2), ("SEK", "Swedish krona", "", 2),
          ("NOK", "Norwegian krone", "", 2), ("DKK", "Danish krone", "", 2), ("PLN", "Polish złoty", "", 2), ("CZK", "Czech koruna", "", 2),
          ("ZAR", "South African rand", "R ", 2), ("TRY", "Turkish lira", "", 2), ("MYR", "Malaysian ringgit", "RM ", 2),
          ("THB", "Thai baht", "", 2), ("QAR", "Qatari riyal", "", 2), ("NGN", "Nigerian naira", "₦", 2), ("KES", "Kenyan shilling", "", 2),
          ("EGP", "Egyptian pound", "", 2), ("MAD", "Moroccan dirham", "", 2)]


def add(apps, schema_editor):
    Currency, Provider = apps.get_model("payments", "Currency"), apps.get_model("payments", "PaymentProvider")
    for i, (code, name, symbol, decimals) in enumerate(ACTIVE + OTHERS):
        Currency.objects.get_or_create(code=code, defaults={
            "name": name, "symbol": symbol, "decimals": decimals, "sort_order": i, "is_active": i < len(ACTIVE),
            "rate": Decimal(1) if code == "GBP" else None})
    Provider.objects.get_or_create(code="cod", defaults={
        "adapter": "cod", "name": "Cash on Delivery", "is_enabled": True, "is_live": True, "currencies": ["GBP"], "sort_order": 90,
        "description": "Pay when your order is delivered or collected. We'll call to confirm."})


class Migration(migrations.Migration):
    dependencies = [("payments", "0001_initial")]
    operations = [migrations.RunPython(add, migrations.RunPython.noop)]
