"""One item, two prices: pounds in Egypt, and an optional dollar price everywhere else."""
from flask import has_request_context, request

from .visitor_country import visitor_is_abroad

# The people who set prices see both, wherever they are sitting.
_EDITORS = {"admin", "instructor"}


def usd_price(item):
    return float(item.price_usd) if item.price_usd else None


def applies_abroad(item):
    """The dollar price, when this visitor is the one it is for."""
    return usd_price(item) if visitor_is_abroad() else None


def price_fields(item):
    """`price` and `currency` as this visitor should see them. Every public response that
    names a price goes through a model's to_dict and so through here."""
    if not has_request_context() or request.blueprint in _EDITORS:
        return {"price": float(item.price), "currency": item.currency, "price_usd": usd_price(item)}
    usd = applies_abroad(item)
    if usd:
        return {"price": usd, "currency": "USD"}
    return {"price": float(item.price), "currency": item.currency}
