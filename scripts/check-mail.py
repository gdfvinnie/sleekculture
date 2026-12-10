#!/usr/bin/env python3
"""
Prove the order-email settings work before a customer depends on them.

    python scripts/check-mail.py                      # send to MAIL_FROM / SMTP_USER
    python scripts/check-mail.py --to you@gmail.com   # send somewhere you can read
    python scripts/check-mail.py --print-only         # show the resolved config

Reads the same project-root .env that backend/app.py reads, then reports:

  * which transport is active (smtp / resend / console / none)
  * the host, port, security mode and sender - never the password
  * whether required values are present and plausible
  * the result of actually sending one message, with a fix for the common
    failures (wrong password, blocked port, TLS mode mismatch, bad host)

It sends one short message and nothing else: no orders are created and no
customer data is touched. Run it on the server after editing .env and
restarting the app.
"""

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))


def load_env() -> None:
    """Same rules as backend/app.py: real environment wins, .env fills gaps."""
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


def show(label: str, value: str) -> None:
    print(f"  {label:<14} {value or '(not set)'}")


def advice(error: str) -> list:
    """Turn a raw transport error into the change that usually fixes it."""
    text = error.lower()
    hints = []
    if "535" in error or "authentication" in text or ("auth" in text and "fail" in text):
        hints.append(
            "The mailbox rejected the password. SMTP_USER must be the FULL "
            "address (orders@yourdomain.com) and SMTP_PASS the mailbox "
            "password - not your cPanel login."
        )
    if "timed out" in text or "timeout" in text:
        hints.append(
            "No answer from the mail server. Port 465 is often blocked on shared "
            "hosting: try SMTP_PORT=587 with SMTP_SECURE=starttls."
        )
    if "certificate" in text or "ssl" in text or "tls" in text:
        hints.append(
            "TLS mismatch. Use SMTP_PORT=465 with SMTP_SECURE=ssl, or "
            "SMTP_PORT=587 with SMTP_SECURE=starttls."
        )
    if "name or service not known" in text or "getaddrinfo" in text or "nodename" in text:
        hints.append(
            "The hostname did not resolve. On cPanel the outgoing server is "
            "usually mail.yourdomain.com - check cPanel -> Email Accounts -> "
            "Connect Devices for the exact value."
        )
    if "connection refused" in text:
        hints.append(
            "Nothing is listening on that host/port. Confirm the SMTP host and "
            "port with your host's support or the Connect Devices panel."
        )
    if "554" in error or "sender" in text or ("from" in text and "reject" in text):
        hints.append(
            "The server refused the sender. MAIL_FROM should be the same "
            "mailbox you authenticate with (or an alias on that domain)."
        )
    return hints


def main() -> int:
    parser = argparse.ArgumentParser(description="Check the order-email settings")
    parser.add_argument("--to", default="", help="test recipient (default: MAIL_FROM or SMTP_USER)")
    parser.add_argument("--print-only", action="store_true", help="only print the resolved settings")
    args = parser.parse_args()

    load_env()
    import mailer  # after .env is loaded, exactly like the app

    status = mailer.mail_status()
    provider = status["provider"] or "none"

    print("[mail] resolved configuration")
    show("transport", provider)
    show("from", status["from"] or "(not set)")
    show("from name", os.environ.get("MAIL_FROM_NAME", "sleekculture"))
    show("reply-to", os.environ.get("MAIL_REPLY_TO", ""))
    if provider == "smtp":
        show("smtp host", os.environ.get("SMTP_HOST", ""))
        show("smtp port", os.environ.get("SMTP_PORT", "465 (default)"))
        show("security", os.environ.get("SMTP_SECURE", "ssl (default)"))
        show("smtp user", os.environ.get("SMTP_USER", ""))
        show("smtp pass", "(set)" if os.environ.get("SMTP_PASS") else "(NOT SET)")
    elif provider == "resend":
        show("resend key", "(set)" if os.environ.get("RESEND_API_KEY") else "(NOT SET)")

    problems = []
    if provider == "none":
        problems.append(
            "No transport configured: set SMTP_HOST (+ SMTP_USER/SMTP_PASS) or "
            "RESEND_API_KEY. Orders still work; they just send no email."
        )
    if provider == "smtp":
        if not os.environ.get("SMTP_HOST"):
            problems.append("SMTP_HOST is empty.")
        if not os.environ.get("SMTP_USER"):
            problems.append("SMTP_USER is empty (use the full mailbox address).")
        if not os.environ.get("SMTP_PASS"):
            problems.append("SMTP_PASS is empty (the mailbox password, not the cPanel one).")
        sender = (os.environ.get("MAIL_FROM") or os.environ.get("SMTP_USER") or "").lower()
        user = (os.environ.get("SMTP_USER") or "").lower()
        if sender and user and sender.split("@")[-1] != user.split("@")[-1]:
            problems.append(
                f"MAIL_FROM ({sender}) and SMTP_USER ({user}) are on different "
                "domains; most shared hosts refuse that as forged mail."
            )
    if provider == "resend" and not os.environ.get("MAIL_FROM"):
        problems.append("MAIL_FROM is required with Resend (a domain you verified there).")

    if problems:
        print("\n[mail] configuration problems")
        for item in problems:
            print(f"  - {item}")
    else:
        print("\n[mail] configuration looks complete")

    if args.print_only:
        return 1 if problems else 0

    # A send cannot succeed without these, so don't pretend it might.
    blocking = {
        "none": True,
        "smtp": not (os.environ.get("SMTP_HOST") and os.environ.get("SMTP_USER")
                     and os.environ.get("SMTP_PASS")),
        "resend": not os.environ.get("RESEND_API_KEY"),
    }[provider]
    if blocking:
        print("\n[mail] not sending: fix the items above, then run this again.")
        return 1

    to = args.to or status["from"] or os.environ.get("SMTP_USER") or ""
    print(f"\n[mail] sending a test message to {to or '(nothing)'} ...")
    ok, detail = mailer.send_test_email(to)
    if ok:
        print(f"[mail] PASS - {detail}")
        print("[mail] Check that inbox (and spam). If it arrived, place a test order")
        print("       and look for '[mail] sent' in the app's stderr.log.")
        return 0

    print(f"[mail] FAIL - {detail}")
    for hint in advice(detail):
        print(f"  -> {hint}")
    if provider == "console":
        print("  -> Console transport writes to data/mail-outbox/*.txt instead of sending.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
