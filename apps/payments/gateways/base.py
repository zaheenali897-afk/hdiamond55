"""What a payment provider has to be able to do.

Money rules, the same for every provider:
- The customer pays on the provider's own page. Card numbers never reach this website.
- Nothing the browser brings back is believed. `check` asks the provider itself (or verifies its signature), and
  services.settle compares amount and currency before an order becomes paid."""
import json
import logging
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from decimal import Decimal
from http.client import HTTPException

log = logging.getLogger(__name__)
TIMEOUT = 12  # seconds

PAID, WAITING, FAILED = "paid", "waiting", "failed"


class GatewayError(Exception):
    """Something is wrong at the provider or with the settings. The text is for the owner, never for customers."""
    status, details = 0, {}


class BadSignature(GatewayError):
    pass


@dataclass(frozen=True)
class Key:
    name: str
    label: str
    help: str = ""
    secret: bool = True
    required: bool = True
    long: bool = False


@dataclass(frozen=True)
class Method:
    key: str
    label: str
    icon: str = "fa-regular fa-credit-card"
    note: str = ""
    merchants: frozenset = None       # merchant countries it is available to (None: all of the provider's)
    customers: frozenset = None       # customer countries (None: all of the provider's)
    not_currencies: frozenset = frozenset()
    device: str = ""                  # "apple": only shown where Apple Pay works

    def open_to_merchant(self, country):
        return self.merchants is None or country in self.merchants

    def fits(self, provider, billing, currency):
        return (self.open_to_merchant(provider.merchant_country) and (self.customers is None or billing in self.customers)
                and currency not in self.not_currencies)


@dataclass
class Go:
    """Where the browser goes to pay. With `form` it is a POST (some providers need that)."""
    url: str
    reference: str = ""
    form: dict = field(default_factory=dict)


@dataclass
class Result:
    state: str
    reference: str = ""     # the provider's number of the payment
    amount: Decimal = None  # what was really paid
    currency: str = ""
    note: str = ""


class Gateway:
    key = label = about = ""
    order = 50
    online = True
    keys = ()
    methods = ()
    merchant_countries = None   # where the provider opens merchant accounts (None: no known limit)
    customer_countries = None   # who can pay (None: everywhere, less `not_customers`)
    not_customers = frozenset()
    currencies = None           # None: every currency
    settlement = ""             # what the owner should know about payouts
    source = ""                 # official page the limits above come from
    webhook_help = ""
    defaults = {}
    hosts = ()                  # where the customer's browser is sent (for the Content-Security-Policy)
    not_merchants = frozenset()
    needs_trial = False         # True: one finished test payment is needed before live mode

    def takes_merchant(self, code):
        return code not in self.not_merchants and (self.merchant_countries is None or code in self.merchant_countries)

    def takes_customer(self, code):
        return code not in self.not_customers and (self.customer_countries is None or code in self.customer_countries)

    def takes_currency(self, code, merchant_country=""):
        return self.currencies is None or code in self.currencies

    def test(self, provider):
        """Try the saved keys; GatewayError when they don't work. May return facts about the account, e.g. its currencies."""

    def start(self, provider, payment, urls):
        """Prepare the payment at the provider -> Go. urls: "return" and "cancel"."""
        raise NotImplementedError

    def check(self, provider, payment, data=None):
        """The real state at the provider -> Result. `data`: what the browser brought back."""
        return Result(WAITING)

    def cancel(self, provider, payment):
        """Stop an unfinished payment, so it can't be paid any more. True when that is certain."""
        return False

    def webhook(self, provider, request):
        """Check the signature (BadSignature), then return (reference or token of the payment, data for `check`) or None."""
        return None


def minor(amount, decimals=2):
    return int((amount * 10 ** decimals).to_integral_exact())


def fetch(method, url, *, headers=None, data=None, name="The provider", timeout=TIMEOUT):
    """An HTTPS request -> bytes. Errors never contain keys."""
    if not url.startswith("https://"):
        raise GatewayError("Only https addresses are allowed.")
    headers = {"Accept": "application/json", "User-Agent": "Mozilla/5.0 (compatible; shop-checkout)", **(headers or {})}
    try:
        with _open(urllib.request.Request(url, data=data, headers=headers, method=method), timeout=timeout) as answer:
            return answer.read(2_000_000)
    except urllib.error.HTTPError as exc:
        try:
            details = json.loads(exc.read(200_000))
        except ValueError:
            details = {}
        error = GatewayError(f"{name} refused the request (HTTP {exc.code}).")
        error.status, error.details = exc.code, details if isinstance(details, dict) else {}
        raise error from None
    except (OSError, HTTPException) as exc:  # no connection, timeout, broken answer
        log.warning("%s could not be reached (%s).", name, type(exc).__name__)
        raise GatewayError(f"{name} could not be reached. Try again in a moment.") from None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Keys are sent in headers, so a request is never repeated at another address."""

    def redirect_request(self, *args):
        return None


_open = urllib.request.build_opener(_NoRedirect).open


def call(method, url, *, as_json=None, headers=None, data=None, name="The provider"):
    """An HTTPS request -> decoded JSON object."""
    if as_json is not None:
        data, headers = json.dumps(as_json).encode(), {"Content-Type": "application/json", **(headers or {})}
    body = fetch(method, url, headers=headers, data=data, name=name)
    try:
        answer = json.loads(body) if body.strip() else {}
    except ValueError:
        answer = None
    if not isinstance(answer, dict):
        raise GatewayError(f"{name} sent an answer that can't be read.")
    return answer
