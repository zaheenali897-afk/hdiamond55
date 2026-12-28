"""A stand-in for the internet: tests never talk to a real provider."""
import io
import json
import urllib.error
from contextlib import contextmanager
from unittest import mock


class Web:
    """web.on("POST", "checkout/sessions", {...}) answers; web.sent lists every request as (method, url, body, headers)."""

    def __init__(self):
        self.answers, self.sent = [], []

    def on(self, method, part, answer=None, status=200):
        self.answers.insert(0, (method, part, answer, status))
        return self

    @contextmanager
    def _open(self, request, timeout=None):
        body = (request.data or b"").decode()
        self.sent.append((request.method, request.full_url, body, {k.lower(): v for k, v in request.header_items()}))
        for method, part, answer, status in self.answers:
            if method == request.method and part in request.full_url:
                break
        else:
            raise OSError(f"no answer for {request.method} {request.full_url}")
        if callable(answer):
            answer = answer(body)
        data = answer if isinstance(answer, bytes) else json.dumps(answer or {}).encode()
        if status >= 400:
            raise urllib.error.HTTPError(request.full_url, status, "no", {}, io.BytesIO(data))
        yield io.BytesIO(data)

    def __enter__(self):
        self.patch = mock.patch("apps.payments.gateways.base._open", self._open)
        self.patch.start()
        return self

    def __exit__(self, *args):
        self.patch.stop()

    def bodies(self, method, part):
        return [body for m, url, body, _ in self.sent if m == method and part in url]


ECB = b"""<Cube time='%s'><Cube currency='USD' rate='1.1700'/><Cube currency='GBP' rate='0.9000'/><Cube currency='JPY' rate='180.00'/>
<Cube currency='AUD' rate='1.8000'/><Cube currency='CAD' rate='1.6200'/></Cube>"""


def with_rates(web):
    """1 GBP = 1.30 USD, 2.00 AUD, 1.80 CAD, 200 JPY, 1.111111 EUR; 370 PKR, 4.77 AED, 4.88 SAR."""
    from django.utils import timezone

    web.on("GET", "ecb.europa.eu", ECB % str(timezone.localdate()).encode())
    return web.on("GET", "open.er-api.com", {"result": "success", "base_code": "GBP", "rates": {"PKR": 370, "AED": 4.77, "SAR": 4.88, "USD": 9}})
