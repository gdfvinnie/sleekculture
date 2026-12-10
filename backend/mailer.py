"""
Transactional email: order confirmations and payment receipts.

Two transports, chosen by environment variables, so the store is not tied to a
vendor:

  SMTP     your own mailbox (e.g. the one cPanel gives you for the domain).
           Nothing else to sign up for and no DNS records to add.
  Resend   an HTTPS API, for hosts where outbound SMTP is blocked.

With neither configured nothing is sent and checkout still works — a missing
mail setup must never break an order. `MAIL_PROVIDER=console` writes the
message to disk instead of sending it, which is how the flow is tested.

Every send happens on a background thread with a timeout: a slow mail server
must not stall a customer's checkout request.
"""

import json
import os
import smtplib
import ssl
import threading
import urllib.error
import urllib.request
from datetime import datetime
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
from pathlib import Path

from database import DATA_DIR

SYMBOLS = {
    "NGN": "\u20a6",
    "USD": "$",
    "GBP": "\u00a3",
    "EUR": "\u20ac",
    "GHS": "GH\u20b5",
    "ZAR": "R",
    "KES": "KSh",
    "CAD": "CA$",
    "AUD": "A$",
    "NZD": "NZ$",
    "JPY": "\u00a5",
    "INR": "\u20b9",
    "AED": "\u062f.\u0625",
    "SGD": "S$",
    "KRW": "\u20a9",
    "MXN": "MX$",
    "SEK": "kr",
    "BRL": "R$",
    "CHF": "CHF",
    "NOK": "kr",
    "DKK": "kr",
    "SAR": "SAR",
    "EGP": "E\u00a3",
}

ZERO_DECIMAL = {"NGN", "JPY", "KRW", "KES", "INR"}


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

def _env(name, default=""):
    return (os.environ.get(name) or default).strip()


def _provider():
    """'smtp', 'resend', 'console', or '' when nothing is configured."""
    explicit = _env("MAIL_PROVIDER").lower()
    if explicit in ("smtp", "resend", "console"):
        return explicit
    if _env("RESEND_API_KEY"):
        return "resend"
    if _env("SMTP_HOST"):
        return "smtp"
    return ""


def mail_configured() -> bool:
    return _provider() != ""


def mail_status() -> dict:
    provider = _provider()
    return {
        "configured": provider != "",
        "provider": provider,
        "from": _env("MAIL_FROM") or _env("SMTP_USER"),
    }


def _sender() -> tuple:
    address = _env("MAIL_FROM") or _env("SMTP_USER") or "orders@sleekculture.ng"
    name = _env("MAIL_FROM_NAME", "sleekculture")
    return address, name


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------

def money(amount, code="NGN"):
    """Format an amount in `amount`'s major units for the given currency."""
    code = (code or "USD").upper()
    digits = 0 if code in ZERO_DECIMAL else 2
    symbol = SYMBOLS.get(code, code + " ")
    try:
        value = float(amount)
    except (TypeError, ValueError):
        value = 0.0
    body = f"{value:,.{digits}f}"
    return f"{symbol}{body}" if len(symbol) <= 2 else f"{body} {symbol}"


def _escape(value) -> str:
    text = "" if value is None else str(value)
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


# ---------------------------------------------------------------------------
# Transports
# ---------------------------------------------------------------------------

def _smtp_send(message: EmailMessage) -> None:
    host = _env("SMTP_HOST")
    port = int(_env("SMTP_PORT") or 465)
    user = _env("SMTP_USER")
    password = _env("SMTP_PASS")
    secure = _env("SMTP_SECURE", "ssl").lower()

    if secure in ("ssl", "tls", "1", "true"):
        with smtplib.SMTP_SSL(host, port, timeout=15, context=ssl.create_default_context()) as server:
            if user:
                server.login(user, password)
            server.send_message(message)
        return

    with smtplib.SMTP(host, port, timeout=15) as server:
        server.ehlo()
        try:
            server.starttls(context=ssl.create_default_context())
            server.ehlo()
        except smtplib.SMTPException:
            pass
        if user:
            server.login(user, password)
        server.send_message(message)


def _resend_send(message: EmailMessage) -> None:
    api_key = _env("RESEND_API_KEY")
    payload = {
        "from": f"{_env('MAIL_FROM_NAME', 'sleekculture')} <{_env('MAIL_FROM')}>",
        "to": [addr.strip() for addr in str(message["To"]).split(",") if addr.strip()],
        "subject": message["Subject"],
        "html": _part(message, "html"),
        "text": _part(message, "plain"),
    }
    req = urllib.request.Request(
        "https://api.resend.com/emails",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        resp.read()


def _console_send(message: EmailMessage) -> None:
    outbox = Path(DATA_DIR) / "mail-outbox"
    outbox.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    safe_to = "".join(c if c.isalnum() or c in ".-@" else "_" for c in (message["To"] or "unknown"))
    body = _part(message, "plain")
    (outbox / f"{stamp}-{safe_to}.txt").write_text(
        f"To: {message['To']}\nFrom: {message['From']}\n"
        f"Subject: {message['Subject']}\n\n{body}\n",
        encoding="utf-8",
    )


def _part(message: EmailMessage, subtype: str) -> str:
    for part in message.walk():
        if part.get_content_type() == f"text/{subtype}":
            payload = part.get_payload(decode=True)
            return payload.decode(part.get_content_charset() or "utf-8", "replace") if payload else ""
    return ""


def _build(to: str, subject: str, html: str, text: str) -> EmailMessage:
    address, name = _sender()
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = formataddr((name, address))
    message["To"] = to
    reply_to = _env("MAIL_REPLY_TO")
    if reply_to:
        message["Reply-To"] = reply_to
    message["Date"] = formatdate(localtime=True)
    message["Message-ID"] = make_msgid(domain=address.split("@")[-1] or "sleekculture.ng")
    message.set_content(text)
    message.add_alternative(html, subtype="html")
    return message


def _deliver(message: EmailMessage) -> None:
    provider = _provider()
    try:
        if provider == "smtp":
            _smtp_send(message)
        elif provider == "resend":
            _resend_send(message)
        elif provider == "console":
            _console_send(message)
        else:
            return
        print(f"[mail] sent '{message['Subject']}' to {message['To']}", flush=True)
    except Exception as exc:  # never bubble into the request path
        print(f"[mail] FAILED '{message['Subject']}' to {message['To']}: {exc}", flush=True)


def _send_async(message: EmailMessage) -> None:
    threading.Thread(target=_deliver, args=(message,), daemon=True).start()


# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------

def _layout(title: str, intro: str, body_rows: str, footer_note: str) -> str:
    return f"""<!doctype html>
<html><body style="margin:0;padding:0;background:#f4f4f4;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f4f4f4;padding:28px 12px;">
 <tr><td align="center">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0"
         style="max-width:560px;background:#ffffff;border:1px solid #e5e5e5;
                font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:#1a1a1a;">
   <tr><td style="padding:22px 28px;border-bottom:1px solid #e5e5e5;">
     <div style="font-size:20px;letter-spacing:6px;font-weight:700;">SLEEKCULTURE</div>
   </td></tr>
   <tr><td style="padding:26px 28px 8px;">
     <div style="font-size:22px;letter-spacing:2px;text-transform:uppercase;">{_escape(title)}</div>
     <p style="margin:10px 0 0;font-size:14px;line-height:1.6;color:#555;">{intro}</p>
   </td></tr>
   <tr><td style="padding:10px 28px 0;">{body_rows}</td></tr>
   <tr><td style="padding:22px 28px 26px;">
     <p style="margin:0;font-size:12px;line-height:1.6;color:#777;">{footer_note}</p>
   </td></tr>
   <tr><td style="padding:16px 28px;border-top:1px solid #e5e5e5;background:#fafafa;">
     <p style="margin:0;font-size:11px;letter-spacing:2px;color:#888;">SLEEKCULTURE &middot; LAGOS &rarr; WORLDWIDE</p>
   </td></tr>
  </table>
 </td></tr>
</table>
</body></html>"""


def _items_rows(items, currency, rate) -> tuple:
    rows = []
    lines = []
    for item in items:
        qty = int(item.get("quantity") or 1)
        # Orders created here store the unit price in minor units (`unitPrice`);
        # orders read back through the API expose it in major units (`price`).
        if item.get("unitPrice") is not None:
            unit_usd = float(item["unitPrice"]) / 100.0
        else:
            unit_usd = float(item.get("price") or 0)
        unit = unit_usd * rate
        line_total = unit * qty
        label = f"{item.get('name', 'Item')}"
        variant = " / ".join(
            [p for p in (item.get("size"), item.get("color")) if p]
        )
        rows.append(
            "<tr>"
            f'<td style="padding:10px 0;border-bottom:1px solid #eee;font-size:13px;">'
            f"<strong>{_escape(label)}</strong><br>"
            f'<span style="color:#777;font-size:12px;">{_escape(variant)} &times; {qty}</span></td>'
            f'<td align="right" style="padding:10px 0;border-bottom:1px solid #eee;font-size:13px;white-space:nowrap;">'
            f"{money(line_total, currency)}</td></tr>"
        )
        lines.append(f"- {label} ({variant}) x{qty}: {money(line_total, currency)}")
    return "".join(rows), "\n".join(lines)


def _totals_rows(subtotal_usd, shipping_fee_usd, total_usd, currency, rate) -> str:
    """All amounts arrive in major units (10.50 USD), as the API returns them."""

    def row(label, value, bold=False):
        weight = "700" if bold else "400"
        return (
            "<tr>"
            f'<td style="padding:4px 0;font-size:13px;font-weight:{weight};">{label}</td>'
            f'<td align="right" style="padding:4px 0;font-size:13px;font-weight:{weight};white-space:nowrap;">{value}</td>'
            "</tr>"
        )

    shipping = "Free" if not shipping_fee_usd else money(shipping_fee_usd * rate, currency)
    return (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-top:8px;">'
        + row("Subtotal", money(subtotal_usd * rate, currency))
        + row("Delivery", shipping)
        + row("Total", money(total_usd * rate, currency), bold=True)
        + "</table>"
    )


def _order_context(order: dict):
    """Work out which currency to print the receipt in, and at what rate.

    Returns (display_currency, rate, charged) where `rate` converts USD into
    the currency the customer was quoted in, and `charged` is
    (amount, currency) actually taken by the gateway — which differs when the
    store settles in NGN but the shopper browsed in EUR.

    The order's `total` is in major USD units; `displayTotal` and
    `chargeAmount` are minor units in their own currencies.
    """
    total_usd = float(order.get("total") or 0)
    display_currency = (order.get("currency") or "USD").upper()
    display_total = order.get("displayTotal")
    charge_amount = order.get("chargeAmount")
    charge_currency = (order.get("chargeCurrency") or display_currency).upper()

    if display_total and total_usd:
        rate = (float(display_total) / 100.0) / total_usd
    elif charge_amount and total_usd:
        # Orders from before display totals were stored: print in the currency
        # that was actually charged, which is still truthful.
        display_currency = charge_currency
        rate = (float(charge_amount) / 100.0) / total_usd
    else:
        display_currency, rate = "USD", 1.0

    charged = None
    if charge_amount:
        charged = (float(charge_amount) / 100.0, charge_currency)
    elif total_usd:
        charged = (total_usd, "USD")
    return display_currency, rate, charged


def _support_email() -> str:
    """Read the support address without needing a Flask request context (the
    send happens on a background thread)."""
    try:
        from database import DB_PATH
        import sqlite3

        conn = sqlite3.connect(DB_PATH)
        try:
            row = conn.execute(
                "SELECT value FROM admin_settings WHERE key = 'supportEmail'"
            ).fetchone()
        finally:
            conn.close()
        if row and row[0]:
            return json.loads(row[0]) if row[0].startswith('"') else row[0]
    except Exception:
        pass
    return "sleekculture.ng@gmail.com"


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def send_test_email(to: str) -> tuple:
    """Send one short message now, returning (ok, detail).

    Order emails run in the background and swallow failures so a mail server
    can never break a sale. This is the opposite: synchronous, and it hands the
    error back, so `scripts/check-mail.py` can tell you exactly what is wrong
    before an order depends on these settings.
    """
    to = (to or "").strip()
    if "@" not in to:
        return False, "Give a valid test address with --to."
    provider = _provider()
    if not provider:
        return False, (
            "No mail transport configured. Set SMTP_HOST (or RESEND_API_KEY, "
            "or MAIL_PROVIDER=console) and run again."
        )
    html = _layout(
        "Mail check",
        "This is a test message from your sleekculture store. Receipts and "
        "order confirmations will look like this, with the customer's items "
        "and totals filled in.",
        '<p style="margin:0;font-size:13px;color:#333;">Delivery: '
        f"{_escape(provider)} transport, from {_escape(_sender()[0])}.</p>",
        "If you received this, order emails are working.",
    )
    text = (
        "SLEEKCULTURE - mail check\n\n"
        "This is a test message from your sleekculture store.\n"
        f"Transport: {provider}\nFrom: {_sender()[0]}\n"
    )
    message = _build(to, "sleekculture mail check", html, text)
    try:
        if provider == "smtp":
            _smtp_send(message)
        elif provider == "resend":
            _resend_send(message)
        else:
            _console_send(message)
    except Exception as exc:  # reported, not raised: the caller prints advice
        return False, f"{type(exc).__name__}: {exc}"
    return True, f"handed to the {provider} transport"


def send_order_confirmation(order: dict) -> None:
    """Sent the moment an order is placed (payment may still be pending)."""
    if not mail_configured():
        return
    shipping = order.get("shipping") or {}
    to = (shipping.get("email") or "").strip()
    if not to:
        return

    currency, rate, _charged = _order_context(order)
    items_html, items_text = _items_rows(order.get("items") or [], currency, rate)
    body = (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0">'
        + items_html
        + "</table>"
        + _totals_rows(order.get("subtotal") or 0, order.get("shippingFee") or 0,
                       order.get("total") or 0, currency, rate)
    )
    method = order.get("paymentMethod") or "card"
    if method in ("card", "paystack"):
        next_step = "We'll email your receipt as soon as the payment is confirmed."
    else:
        next_step = (
            "We'll send payment details and confirm your order as soon as payment is received."
        )

    title = f"Order {order.get('orderNumber')}"
    intro = (
        f"Thank you — we've received your order. {next_step}"
    )
    html = _layout(
        title,
        _escape(intro),
        body,
        f"Delivering to {_escape(shipping.get('fullName') or '')}, "
        f"{_escape(shipping.get('address') or '')}, "
        f"{_escape(shipping.get('city') or '')}, {_escape(shipping.get('country') or '')}."
        f"<br>Questions? Reply to this email or write to {_escape(_support_email())}.",
    )
    text = (
        f"SLEEKCULTURE — order {order.get('orderNumber')}\n\n"
        f"{intro}\n\n{items_text}\n\n"
        f"Total: {money((order.get('total') or 0) * rate, currency)}\n"
        f"Delivering to: {shipping.get('fullName', '')}, {shipping.get('address', '')}, "
        f"{shipping.get('city', '')}, {shipping.get('country', '')}\n"
    )
    _send_async(_build(to, f"sleekculture order {order.get('orderNumber')}", html, text))


def send_payment_receipt(order: dict) -> None:
    """Sent once, when an order's payment is confirmed."""
    if not mail_configured():
        return
    shipping = order.get("shipping") or {}
    to = (shipping.get("email") or "").strip()
    if not to:
        return

    currency, rate, charged = _order_context(order)
    total_text = money((order.get("total") or 0) * rate, currency)
    items_html, items_text = _items_rows(order.get("items") or [], currency, rate)

    # When the card/bank charge happens in another currency (a Nigerian account
    # settling in NGN while the shopper browsed in EUR) both figures are shown,
    # so the receipt matches both the quote and the bank statement.
    charged_note = ""
    if charged and charged[1] != currency:
        charged_note = (
            f"<br><strong>Charged:</strong> {money(charged[0], charged[1])}"
            f" <span style=\"color:#777;\">({charged[1]})</span>"
        )

    body = (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0">'
        + items_html
        + "</table>"
        + _totals_rows(order.get("subtotal") or 0, order.get("shippingFee") or 0,
                       order.get("total") or 0, currency, rate)
        + '<p style="margin:14px 0 0;font-size:13px;color:#333;">'
        f"<strong>Paid:</strong> {total_text}{charged_note}"
        f"<br><strong>Method:</strong> {_escape((order.get('paymentMethod') or '').replace('_', ' ').title())}"
        "</p>"
    )
    html = _layout(
        f"Receipt — {order.get('orderNumber')}",
        f"Payment received. This is your receipt for {total_text}. "
        "We'll email you again when your order ships.",
        body,
        f"Keep this email for your records. Questions? Write to {_escape(_support_email())} "
        f"with order number {_escape(order.get('orderNumber') or '')}.",
    )
    charged_text = ""
    if charged and charged[1] != currency:
        charged_text = f"Charged: {money(charged[0], charged[1])} ({charged[1]})\n"
    text = (
        f"SLEEKCULTURE — receipt\n\nOrder: {order.get('orderNumber')}\n"
        f"Paid: {total_text}\n{charged_text}Method: {order.get('paymentMethod')}\n\n"
        f"{items_text}\n"
    )
    _send_async(_build(to, f"Your sleekculture receipt — {order.get('orderNumber')}", html, text))
