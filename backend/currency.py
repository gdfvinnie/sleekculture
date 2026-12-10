"""
Currency conversion.

The catalogue stores every price in USD — that is the single source of truth.
This module converts those USD amounts into whatever currency the visitor has
selected, using live rates from a free, key-less provider (open.er-api.com),
cached for an hour so a busy storefront does not hammer it.

If the provider cannot be reached the last good rates are used, and if this
process has never reached it the bundled fallback table is used. The rate
source is returned with every response so the storefront (and the admin) can
tell whether a rate is live or stale.

Server-side money never trusts the browser: order creation converts with
`to_charge_amount()` using these same rates, so a manipulated rate or amount
sent by a client has no effect.
"""

import json
import os
import threading
import time
import urllib.error
import urllib.request

from flask import Blueprint, jsonify

currency_bp = Blueprint("currency", __name__)

BASE_CURRENCY = "USD"

RATES_URL = "https://open.er-api.com/v6/latest/USD"
CACHE_SECONDS = 60 * 60  # 1 hour
FETCH_TIMEOUT = 6

# Currencies the storefront offers. `decimals` is how many fraction digits are
# shown and how the charge amount is rounded.
SUPPORTED = {
    "USD": {"decimals": 2},
    "NGN": {"decimals": 0},
    "GBP": {"decimals": 2},
    "EUR": {"decimals": 2},
    "GHS": {"decimals": 2},
    "ZAR": {"decimals": 2},
    "KES": {"decimals": 0},
    "CAD": {"decimals": 2},
    "AUD": {"decimals": 2},
    "JPY": {"decimals": 0},
    "INR": {"decimals": 0},
    "AED": {"decimals": 2},
    "SGD": {"decimals": 2},
    "KRW": {"decimals": 0},
    "MXN": {"decimals": 2},
    "SEK": {"decimals": 2},
    "BRL": {"decimals": 2},
    "NZD": {"decimals": 2},
    "CHF": {"decimals": 2},
    "NOK": {"decimals": 2},
    "DKK": {"decimals": 2},
    "SAR": {"decimals": 2},
    "EGP": {"decimals": 2},
}

# Currencies Paystack can actually charge on a given merchant account. A
# Nigerian merchant account settles in NGN, so that is the default here; set
# PAYSTACK_CURRENCY to USD/GHS/ZAR/KES only if your Paystack account is
# enabled for it. The customer's display currency is converted to this.
PAYSTACK_CURRENCIES = ("NGN", "GHS", "ZAR", "KES", "USD")

SETTLEMENT_CURRENCY = (os.environ.get("PAYSTACK_CURRENCY") or "NGN").upper()
if SETTLEMENT_CURRENCY not in PAYSTACK_CURRENCIES:
    SETTLEMENT_CURRENCY = "NGN"

# Last-resort table (approx. rates, updated by hand only if the API is down on
# a cold start). Clearly labelled as the fallback in the API response.
FALLBACK_RATES = {
    "USD": 1.0,
    "NGN": 1550.0,
    "GBP": 0.79,
    "EUR": 0.92,
    "GHS": 15.2,
    "ZAR": 18.3,
    "KES": 129.0,
    "CAD": 1.37,
    "AUD": 1.52,
    "JPY": 157.0,
    "INR": 83.5,
    "AED": 3.67,
    "SGD": 1.34,
    "KRW": 1380.0,
    "MXN": 17.1,
    "SEK": 10.6,
    "BRL": 5.4,
    "NZD": 1.65,
    "CHF": 0.89,
    "NOK": 10.7,
    "DKK": 6.9,
    "SAR": 3.75,
    "EGP": 48.0,
}

_lock = threading.Lock()
_state = {
    "rates": None,       # {CODE: rate}
    "fetched_at": 0.0,
    "source": "fallback",
    "error": None,
}


def _fetch_rates():
    """Fetch once. Returns (rates_dict, source) or (None, None) on failure."""
    req = urllib.request.Request(
        RATES_URL,
        headers={"User-Agent": "sleekculture-storefront/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
        return None, f"{type(exc).__name__}: {exc}"
    if not payload.get("result") == "success" and not payload.get("rates"):
        return None, "unexpected response from rate provider"
    raw = payload.get("rates") or {}
    rates = {}
    for code in SUPPORTED:
        value = raw.get(code)
        try:
            value = float(value)
        except (TypeError, ValueError):
            continue
        if value > 0:
            rates[code] = value
    rates["USD"] = 1.0
    if len(rates) < 2:
        return None, "rate provider returned no usable rates"
    return rates, None


def get_rates():
    """
    Returns {"rates": {...}, "base": "USD", "updatedAt": iso, "source": str,
             "stale": bool}
    Never raises: a cold start with a dead network uses FALLBACK_RATES.
    """
    now = time.time()
    with _lock:
        fresh = (
            _state["rates"] is not None
            and (now - _state["fetched_at"]) < CACHE_SECONDS
        )
        if not fresh:
            rates, error = _fetch_rates()
            if rates:
                _state["rates"] = rates
                _state["fetched_at"] = now
                _state["source"] = "live"
                _state["error"] = None
            else:
                _state["error"] = error
                if _state["rates"] is None:
                    _state["rates"] = dict(FALLBACK_RATES)
                    _state["fetched_at"] = now
                    _state["source"] = "fallback"
                # else: keep the previous live rates and let them go stale

        rates = dict(_state["rates"])
        source = _state["source"]
        fetched_at = _state["fetched_at"]
        stale = (now - fetched_at) >= CACHE_SECONDS

    return {
        "base": BASE_CURRENCY,
        "rates": {code: rates[code] for code in SUPPORTED if code in rates},
        "decimals": {code: SUPPORTED[code]["decimals"] for code in SUPPORTED},
        "updatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(fetched_at)),
        "source": source,
        "stale": stale,
        "settlementCurrency": SETTLEMENT_CURRENCY,
    }


def rate_for(code, rates=None):
    """USD → code rate, or None when the code is unknown."""
    code = (code or BASE_CURRENCY).upper()
    if code == BASE_CURRENCY:
        return 1.0
    if code not in SUPPORTED:
        return None
    table = (rates or get_rates())["rates"]
    return table.get(code)


def convert(amount_usd, code):
    """USD amount → float amount in `code`, or None if unsupported."""
    rate = rate_for(code)
    if rate is None:
        return None
    return float(amount_usd) * rate


def charge_currency_for(code=None):
    """The currency Paystack will actually be asked to charge.

    Always the merchant's settlement currency: a Nigerian Paystack account can
    only charge NGN, so quoting USD and charging USD would fail. The shopper
    still sees their local currency — it is converted to NGN here.
    """
    return SETTLEMENT_CURRENCY


def to_charge_amount(total_usd_minor, code):
    """
    USD minor units (cents) → (amount_minor, currency) for the gateway.

    Rounding happens once, here, so the amount shown to Paystack is exactly the
    amount the backend later verifies against.
    """
    code = (code or BASE_CURRENCY).upper()
    charge_currency = charge_currency_for(code)
    rate = rate_for(charge_currency)
    if rate is None:
        rate = 1.0
        charge_currency = BASE_CURRENCY
    # Paystack always takes the amount in the currency's minor unit (kobo,
    # pesewas, cents), even for currencies displayed without decimals.
    usd = total_usd_minor / 100.0
    return int(round(usd * rate * 100)), charge_currency


@currency_bp.get("/api/currency/rates")
def currency_rates():
    return jsonify(get_rates())
