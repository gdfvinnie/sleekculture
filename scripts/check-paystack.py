#!/usr/bin/env python3
"""
Verify the Paystack keys before taking a single test payment.

    python scripts/check-paystack.py

Reads PAYSTACK_SECRET_KEY / PAYSTACK_PUBLIC_KEY from the environment or the
project-root .env (the same way backend/app.py does), then asks Paystack for
the account balance. That proves:

  * the secret key is valid and in good standing
  * whether you are in TEST or LIVE mode
  * which currency the account settles in (put it in PAYSTACK_CURRENCY)

It never prints a key — only its mode and prefix — and it creates no
transactions, so running it is free.
"""

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_env() -> None:
    env_file = ROOT / ".env"
    if not env_file.is_file():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def masked(key: str) -> str:
    if not key:
        return "(not set)"
    return key[:8] + "..."


def fail(message: str) -> None:
    print(f"[paystack] FAIL: {message}")
    raise SystemExit(1)


def main() -> None:
    load_env()
    secret = (os.environ.get("PAYSTACK_SECRET_KEY") or "").strip()
    public = (os.environ.get("PAYSTACK_PUBLIC_KEY") or "").strip()
    charge_currency = (os.environ.get("PAYSTACK_CURRENCY") or "NGN").strip().upper()

    print(f"secret key: {masked(secret)}")
    print(f"public key: {masked(public)}")
    print(f"PAYSTACK_CURRENCY: {charge_currency}")

    if not secret:
        fail("PAYSTACK_SECRET_KEY is not set. Add it to .env, then rerun.")
    if not public:
        fail("PAYSTACK_PUBLIC_KEY is not set (needed for the on-page card window).")

    for name, value in (("secret", secret), ("public", public)):
        if not value.startswith(("sk_", "pk_")):
            fail(f"the {name} key does not look like a Paystack key (sk_/pk_).")

    secret_live = secret.startswith("sk_live_")
    public_live = public.startswith("pk_live_")
    mode = "LIVE" if secret_live else "TEST"
    print(f"mode: {mode}")

    if secret_live != public_live:
        fail(
            "secret and public keys are from different modes "
            f"({mode} vs {'LIVE' if public_live else 'TEST'}). Use the pair from one dashboard."
        )
    if secret_live:
        print("[paystack] WARNING: these are LIVE keys. Any payment you make now takes real money.")

    req = urllib.request.Request(
        "https://api.paystack.co/balance",
        headers={"Authorization": f"Bearer {secret}", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = ""
        try:
            raw = exc.read().decode("utf-8", "replace")
        except (OSError, ValueError):
            raw = ""
        message = ""
        try:
            message = (json.loads(raw) or {}).get("message") or ""
        except (ValueError, TypeError):
            message = raw.strip()[:120]
        hint = " (is the key copied in full?)" if exc.code in (401, 403) else ""
        fail(f"Paystack rejected the key (HTTP {exc.code}): {message or 'no message'}{hint}")
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        fail(f"could not reach Paystack ({exc}). Check the server's outbound network.")

    if not payload.get("status"):
        fail(payload.get("message") or "Paystack returned an unsuccessful response.")

    balances = payload.get("data") or []
    currencies = []
    for entry in balances:
        currency = (entry.get("currency") or "").upper()
        if currency:
            currencies.append(currency)
        amount = entry.get("balance")
        if isinstance(amount, (int, float)):
            print(f"balance: {currency} {amount / 100:,.2f}")

    if currencies and charge_currency not in currencies:
        print(
            f"[paystack] NOTE: the account settles in {', '.join(currencies)}, but "
            f"PAYSTACK_CURRENCY={charge_currency}. Set PAYSTACK_CURRENCY to "
            f"{currencies[0]} or the gateway will reject the charge."
        )
    else:
        print(f"[paystack] OK: key valid, account settles in {', '.join(currencies) or charge_currency}.")

    print("\nNext: place a test order and pay with 4084 0840 8408 4081 (CVV 408, any future expiry).")


if __name__ == "__main__":
    main()
