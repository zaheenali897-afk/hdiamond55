"""Ways to pay are managed in Dashboard › Payments (apps/payments). This only finds the name for orders placed before that."""
from apps.payments.gateways import get as get_gateway  # noqa: F401
