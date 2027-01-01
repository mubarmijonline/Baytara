"""Kashier payment gateway, through the hosted payment page (HPP).

Checkout is a signed link to checkout.kashier.io: no API call, no Secret key. The link
carries an order hash, HMAC-SHA256 over "/?payment={mid}.{order}.{amount}.{currency}"
with the Payment API key, exactly as Kashier's own demo builds it
(Kashier-payments/Php-Checkout-Demo, backend.php). Kashier answers two ways, both signed
with the same key and both settled through one idempotent path:

  * the browser redirect back (hppCallback.php: every query param except `signature`
    and `mode`, in the order received, raw, joined "k=v&k=v");
  * the server-to-server webhook (`x-kashier-signature` over the fields named in
    data.signatureKeys). Kashier's own SDKs disagree on whether those are sorted, so
    both orders are accepted.

Why not the payment-sessions API this file used first: it needs the Secret key, and the
one issued for this account is refused by both Kashier environments, while the Merchant
ID and Payment API key work. The same HPP design runs in production in another of our
systems (docs: /projects/monitor_portal/docs/kashier-integration.md).

Keys, admin-managed as Setting rows so they can be pasted in without a deploy. Test and
live have their own rows, and each mode reads only its own: with one shared row, switching to
live while the test key was still in it signed every customer's link with the test key, and
`mode` is not part of what is signed, so a buyer could have turned that link into a test
payment and paid with a published test card (2026-12-31).
  secret_kashier_merchant_id  -> merchantId (MID-xxxx-xxx), the same in both modes
  secret_kashier_api_key      -> test Payment API key: signs the link, verifies both answers
  secret_kashier_secret       -> test Secret key: looks orders up (fetch_orders)
  secret_kashier_live_api_key -> the same two for live
  secret_kashier_live_secret
  kashier_mode                -> "live" | "test" (default)
Matching KASHIER_* env vars are fallbacks.

Refunds and lost notices are read from Kashier's own order list
(developers.kashier.io/docs/accept-payments/order-reconciliation). Seen in the sandbox on
2026-12-31: after a refund the order's `status` stays CAPTURED and `totalRefundedAmount` is
the running total, so the total is what is read and the status never is.
"""
import hashlib
import hmac
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request


class KashierError(Exception):
    pass


def _setting(key):
    try:
        from ..extensions import db
        from ..models import Setting
        row = db.session.get(Setting, key)
        return row.value if row and row.value else None
    except Exception:  # noqa: BLE001 — outside app context / table missing
        return None


def _merchant_id():
    return _setting("secret_kashier_merchant_id") or os.environ.get("KASHIER_MERCHANT_ID")


def mode():
    return "live" if (_setting("kashier_mode") or os.environ.get("KASHIER_MODE")) == "live" else "test"


# mode -> (setting, environment) for each key
_API_KEYS = {"test": ("secret_kashier_api_key", "KASHIER_API_KEY"),
             "live": ("secret_kashier_live_api_key", "KASHIER_LIVE_API_KEY")}
_SECRETS = {"test": ("secret_kashier_secret", "KASHIER_SECRET_KEY"),
            "live": ("secret_kashier_live_secret", "KASHIER_LIVE_SECRET_KEY")}


def _key(rows, in_mode):
    setting, env = rows[in_mode or mode()]
    return (_setting(setting) or os.environ.get(env) or "").strip()


def _api_key(in_mode=None):
    return _key(_API_KEYS, in_mode)


def _secret_key(in_mode=None):
    return _key(_SECRETS, in_mode)


def configured():
    """Whether a checkout link can be signed right now, with the current mode's own key."""
    return bool(_merchant_id() and _api_key())


CHECKOUT = "https://checkout.kashier.io"
ORDER_PREFIX = "BT-"
# Params Kashier adds to the redirect that are not part of the signed string.
_RETURN_UNSIGNED = ("signature", "mode")


def order_id_for(payment_id):
    """Our order id on Kashier. Prefixed so another system on the same merchant account
    can never collide with ours, and so an id that is not ours is recognisably not ours."""
    return f"{ORDER_PREFIX}{payment_id}"


def payment_id_from(order_id):
    """The Payment id inside one of our order ids, or None."""
    value = str(order_id or "")
    if value.startswith(ORDER_PREFIX) and value[len(ORDER_PREFIX):].isdigit():
        return int(value[len(ORDER_PREFIX):])
    return None


def _hmac(message, in_mode=None):
    return hmac.new(_api_key(in_mode).encode(), message.encode(), hashlib.sha256).hexdigest()


def _same(expected, given):
    # As bytes: compare_digest raises on a str that is not plain ASCII, which a caller may send.
    return hmac.compare_digest(expected.encode(), str(given).encode())


def _signed_in(check):
    """Which mode's key signed an answer, or None. `check(mode)` compares one of them. Never
    taken from the answer's own `mode`, which is not signed."""
    return next((m for m in ("live", "test") if _api_key(m) and check(m)), None)


BRAND_COLOR = "#3048A0"


def checkout_url(amount, currency, order_id, redirect_url, webhook_url, language="ar", card_only=False):
    """The hosted-checkout link. Signed here; nothing is sent to Kashier until the buyer
    opens it. The amount is formatted once and used for both the hash and the query, which
    is the only way to keep the two byte-identical. `card_only` leaves out the mobile
    wallets, which only work with an Egyptian line."""
    if not configured():
        raise KashierError("not_configured")
    amount_str = f"{float(amount):.2f}"
    params = {
        "merchantId": _merchant_id(),
        "orderId": order_id,
        "amount": amount_str,
        "currency": currency,
        "hash": _hmac(f"/?payment={_merchant_id()}.{order_id}.{amount_str}.{currency}"),
        "mode": mode(),
        "merchantRedirect": redirect_url,
        "serverWebhook": webhook_url,
        "allowedMethods": "card" if card_only else "card,wallet",
        "display": "ar" if language == "ar" else "en",
        # The page's buttons and outlines. Read from the query by the page itself; not signed.
        "brandColor": BRAND_COLOR,
    }
    # "/?" rather than "?": WhatsApp's link detector on iOS cut a host-only URL at the
    # "?" in the other system, and the hash covers a fixed string, so the slash is free.
    return CHECKOUT + "/?" + urllib.parse.urlencode(params)


def verify_return(query_pairs):
    """Verify the browser redirect back from the hosted page.

    `query_pairs` must be in the order received (request.args.items(multi=True)): the
    signed string is the params joined in that order. Returns the same normalized dict as
    the webhook, with ok=True only when the signature checks out, and `mode` naming the key
    that signed it.
    """
    sent, parts, data = "", [], {}
    for key, value in query_pairs:
        if key == "signature":
            sent = value
            continue
        data[key] = value
        if key in _RETURN_UNSIGNED:
            continue
        parts.append(f"{key}={value}")
    result = _normalize({
        "status": data.get("paymentStatus"),
        "amount": data.get("amount"),
        "currency": data.get("currency"),
        "merchantOrderId": data.get("merchantOrderId"),
        "kashierOrderId": data.get("orderId"),
        "transactionId": data.get("transactionId"),
        "method": data.get("cardBrand") or data.get("paymentMethod") or "",
    })
    whole = _RETURN_SIGNED <= set(data) and all(_FIELD.fullmatch(key) for key in data)
    result["mode"] = _signed_in(lambda m: _same(_hmac("&".join(parts), m), sent)) \
        if sent and whole else None
    result["ok"] = result["mode"] is not None
    if not result["ok"]:
        result["reason"] = "bad_signature"
    return result


def _signature_payload(data, keys):
    """The string Kashier signed: the named fields, values URL-encoded, joined as a query
    string, in the order given."""
    return "&".join(
        f"{key}={urllib.parse.quote(str(data.get(key, '')), safe='')}" for key in keys
    )


# The checkout link carries an HMAC made with this same key, over "/?payment=MID.BT-5.990.00.EGP",
# and every buyer can read it in their address bar. A notice names its own signed fields, so one
# naming a field "/?payment" carried a valid signature while its status, order and amount were
# made up: a free course, or anyone else's refund (found in review, 2026-12-31, before launch).
# So names must look like names, what we act on must be among them, and nothing else is read.
_FIELD = re.compile(r"[A-Za-z][A-Za-z0-9]*")
_WEBHOOK_SIGNED = {"status", "amount", "currency", "merchantOrderId"}
_RETURN_SIGNED = {"paymentStatus", "amount", "currency", "merchantOrderId"}


def verify_webhook(payload, header_signature):
    """Verify `x-kashier-signature` over the webhook body.

    Returns a normalized dict with ok=True only when the signature checks out. Kashier's
    own documentation says never to treat anything else as settlement.
    """
    payload = payload if isinstance(payload, dict) else {}
    data = payload.get("data")
    keys = data.get("signatureKeys") if isinstance(data, dict) else None
    if not isinstance(keys, list) or not keys or not header_signature:
        return {"ok": False, "reason": "unsigned"}
    if not all(isinstance(k, str) and _FIELD.fullmatch(k) for k in keys) or not _WEBHOOK_SIGNED <= set(keys):
        return {"ok": False, "reason": "incomplete_signature"}
    data = {key: data.get(key, "") for key in keys}
    result = _normalize(data, event=payload.get("event"))
    # Kashier's PHP SDK sorts the keys and its Python SDK keeps them as given; accept
    # either rather than bet on which one built this account's webhooks.
    result["mode"] = _signed_in(lambda m: any(
        _same(_hmac(_signature_payload(data, order), m), header_signature)
        for order in (sorted(keys), list(keys))
    ))
    result["ok"] = result["mode"] is not None
    if not result["ok"]:
        result["reason"] = "bad_signature"
    return result


# Kashier reports the operation separately from its outcome: a SUCCESS on a refund is
# not money arriving. Map the pair, rather than reading `status` on its own.
_REFUND_EVENTS = {"refund", "partial_refund", "void", "reversal"}


def _normalize(data, event=None):
    event = (event or data.get("event") or "pay").lower()
    status = str(data.get("status") or "").upper()
    if event in _REFUND_EVENTS:
        state = "refunded" if status == "SUCCESS" else "failed"
    elif status in ("SUCCESS", "CAPTURED"):
        state = "paid"
    elif status == "PENDING":
        state = "pending"
    else:
        state = "failed"
    return {
        "status": state,
        "event": event,
        "amount": data.get("amount"),
        "currency": data.get("currency"),
        # Kashier echoes our `order` back under one of two names depending on the call;
        # keep both rather than guessing which, and let the caller try each.
        "merchant_order_id": str(data.get("merchantOrderId") or ""),
        "order_reference": str(data.get("orderReference") or ""),
        "kashier_order_id": str(data.get("kashierOrderId") or ""),
        "transaction_id": str(data.get("transactionId") or ""),
        "payment_method": data.get("method") or data.get("channel") or "",
    }


# ------------------------------ Kashier's own record of an order ------------------------------

_API = {"live": "https://api.kashier.io", "test": "https://test-api.kashier.io"}
_PAGE = 100


def secret_refused(secret, in_mode):
    """True only when Kashier says this Secret key is not one of its keys for that mode. A
    timeout or any other answer is not a refusal."""
    try:
        _orders_page(secret, in_mode, "BT-0", None, 1, limit=1)
    except KashierError as e:
        return str(e) == "http_401"
    return False


def _orders_page(secret, in_mode, search, since, page, limit=_PAGE, timeout=10):
    query = {"search": search, "limit": limit, "page": page}
    if since:
        query["startDate"] = since.strftime("%Y-%m-%d")
    request = urllib.request.Request(
        f"{_API[in_mode]}/v3/payment/orders?{urllib.parse.urlencode(query)}",
        headers={"Authorization": secret, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as answer:
            body = json.load(answer)
    except urllib.error.HTTPError as e:
        raise KashierError(f"http_{e.code}") from e
    except (OSError, ValueError) as e:
        raise KashierError(type(e).__name__) from e
    if not isinstance(body, dict) or not isinstance(body.get("data"), list):
        raise KashierError("unexpected_answer")
    return body


def fetch_orders(in_mode, search=ORDER_PREFIX, since=None, timeout=10):
    """{payment id: what Kashier holds} for our orders, newest first. `search` is a partial
    match on Kashier's side ("BT-1" also finds BT-10), so ids are compared exactly here.
    Raises KashierError when Kashier cannot be asked."""
    secret = _secret_key(in_mode)
    if not secret:
        raise KashierError("no_secret_key")
    found = {}
    for page in range(1, 51):
        body = _orders_page(secret, in_mode, search, since, page, timeout=timeout)
        for order in body["data"]:
            pid = payment_id_from(order.get("merchantOrderId"))
            if pid and (search == ORDER_PREFIX or search == order_id_for(pid)):
                # The same order can hold several attempts; the one with money in it counts.
                record = _order_record(order, in_mode)
                if pid not in found or record["captured"] > found[pid]["captured"]:
                    found[pid] = record
        if page >= int((body.get("pagination") or {}).get("pages") or 1):
            break
    return found


def _order_record(order, in_mode):
    def number(value):
        try:
            return round(float(value or 0), 2)
        except (TypeError, ValueError):
            return 0.0

    # A same-day cancellation is a void, which Kashier's docs do not say is in the total.
    voided = sum(number(t.get("amount")) for t in order.get("transactions") or []
                 if t.get("operation") in ("void", "reversal") and t.get("status") == "SUCCESS")
    captured = number(order.get("totalCapturedAmount"))
    returned = number(order.get("totalRefundedAmount")) + voided
    return {
        "mode": in_mode,
        "captured": captured,
        "returned": min(returned, captured) if captured else returned,
        "currency": (order.get("order") or {}).get("currency"),
        "kashier_order_id": str(order.get("orderId") or ""),
        "payment_method": order.get("method") or "",
    }
