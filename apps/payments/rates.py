"""Daily exchange rates for currencies set to “Automatic”. European Central Bank first; ExchangeRate-API for the currencies the
ECB doesn't publish (such as AED, SAR, PKR). Rates only change what the customer is shown before ordering: an order
keeps the amount and the rate it was placed with."""
import json
import logging
import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from django.db.models import Q
from django.utils import timezone

from .gateways.base import GatewayError, fetch
from .models import BASE, Currency

log = logging.getLogger(__name__)
ECB = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
OPEN = f"https://open.er-api.com/v6/latest/{BASE}"
ECB_NAME, OPEN_NAME = "European Central Bank", "ExchangeRate-API"
EVERY, RETRY = timedelta(hours=12), timedelta(minutes=30)
JUMP = Decimal("0.2")  # a bigger change since the last rate is not believed


def _ecb():
    text = fetch("GET", ECB, name=ECB_NAME, timeout=4, headers={"Accept": "application/xml"}).decode("utf-8", "replace")
    day = re.search(r"time=['\"](\d{4}-\d\d-\d\d)['\"]", text)
    if not day or timezone.localdate() - date.fromisoformat(day[1]) > timedelta(days=7):
        raise GatewayError(f"{ECB_NAME}: no recent rates.")
    euro = {"EUR": Decimal(1), **{c: Decimal(r) for c, r in re.findall(r"currency=['\"]([A-Z]{3})['\"]\s+rate=['\"]([\d.]+)['\"]", text)}}
    return {code: rate / euro[BASE] for code, rate in euro.items()} if euro.get(BASE) else {}


def _open():
    answer = json.loads(fetch("GET", OPEN, name=OPEN_NAME, timeout=4))
    if answer.get("result") != "success" or answer.get("base_code") != BASE:
        raise GatewayError(f"{OPEN_NAME}: no rates.")
    return {code: Decimal(str(rate)) for code, rate in answer["rates"].items()}


def refresh(force=False):
    """Fetch new rates when they are due. Returns what went wrong, in the owner's words. Never raises."""
    now = timezone.now()
    due = Currency.objects.filter(is_active=True, source=Currency.Source.AUTO).exclude(code=BASE)
    if not force:
        due = due.filter(Q(rate_at=None) | Q(rate_at__lt=now - EVERY)).filter(Q(rate_tried_at=None) | Q(rate_tried_at__lt=now - RETRY))
    waiting = {c.code: c for c in due}
    if not waiting:
        return []
    Currency.objects.filter(code__in=waiting).update(rate_tried_at=now)  # other visitors don't wait for the same thing
    problems = []
    for name, source in ((ECB_NAME, _ecb), (OPEN_NAME, _open)):
        if not waiting:
            break
        try:
            rates = source()
        except (GatewayError, ValueError, KeyError, TypeError, AttributeError, InvalidOperation) as error:
            log.warning("Exchange rates from %s failed (%s).", name, type(error).__name__)
            problems.append(f"{name} could not be read.")
            continue
        for code in set(rates) & set(waiting):
            rate, currency = rates[code].quantize(Decimal("0.000001")), waiting.pop(code)
            if rate <= 0 or (currency.rate and currency.is_fresh and abs(rate / currency.rate - 1) > JUMP):
                problems.append(f"{code}: the new rate ({rate.normalize():f}) is very different, so the old one is kept. If it is right, set it yourself.")
                continue
            Currency.objects.filter(pk=currency.pk).update(rate=rate, rate_at=now, rate_from=name)
    return problems + [f"{code}: no rate found." for code in sorted(waiting)]
