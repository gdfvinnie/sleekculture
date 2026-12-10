# Deploying sleekculture on Hosting.com

Hosting.com shared plans are **cPanel on Linux** with **Phusion Passenger**, which
supports Python WSGI apps through cPanel → **Setup Python App**. This project is
exactly that: one Flask process that serves both the API and the built
storefront, so the whole store runs on one Hosting.com account — no Vercel, no
Node runtime, no external services required.

Nothing here changes your existing deployments. Leave Vercel and GitHub Pages
running until this one is verified.

---

## 1. Framework and technologies

| Layer | Technology | Notes |
| --- | --- | --- |
| Frontend | React 18 + Vite 5 + Tailwind CSS | Static build, output `frontend/dist` |
| Routing | React Router **HashRouter** (`#/shop`) | No `.htaccess` rewrites needed — deep links work on any server |
| Data fetching | TanStack Query, `fetch` to `/api/*` | Same origin, cookies included |
| Backend | Python 3 **Flask** (WSGI) | Entry `backend/app.py`, `backend/wsgi.py` |
| Server | **Phusion Passenger** (cPanel) | WSGI only — not async, no Uvicorn/Gunicorn needed |
| Database | **SQLite** (`data/sleekculture.db`) | File-based; no MySQL setup required |
| Sessions | httpOnly cookies + server-side session rows | bcrypt password hashes |
| Payments | Paystack (optional, server-verified) | Needs outbound HTTPS to `api.paystack.co` |

Python version: Hosting.com's selector offers 3.9–3.12. **Pick 3.11 or 3.12**
(3.9 is past end-of-life). All dependencies support them.

---

## 2. Build settings

Node is not available on shared hosting, so build the frontend **on your own
computer** and upload the result.

```bash
cd frontend
npm ci
SITE_URL=https://yourdomain.com npm run build     # Windows Git Bash: same line
```

| Setting | Value |
| --- | --- |
| Build command | `npm run build` (inside `frontend/`) |
| Output directory | `frontend/dist` |
| Build env var | `SITE_URL=https://yourdomain.com` (no trailing slash; apex or `www`, whichever you will actually serve) |
| `BASE_PATH` | leave unset — the site will live at the domain root |

`SITE_URL` is baked into the canonical tag, `og:` tags, `robots.txt` and
`sitemap.xml`. If you deploy to a sub-folder (e.g. `example.com/store`), use
`SITE_URL=https://example.com/store BASE_PATH=/store`.

The backend also reads `frontend/dist` at runtime; there is no server-side build
step.

---

## 3. What to upload

### 3a. Ready-made package

`sleekculture-hostingcom.zip` (repo root) is built for exactly this host. It already
contains the compiled storefront, the Flask backend, a **clean** database holding
the 16 current products plus your store settings, and the 16 product photos. It
contains **no** admin account, customers, orders, newsletter addresses, `.env`,
passwords or API keys — the admin is created on first boot from your `.env`.

Upload it to your home directory (not into `public_html`) and extract there:

```
/home/USERNAME/
├── public_html/              ← stays EMPTY (delete any default index.html)
├── virtualenv/               ← created by cPanel
└── sleekculture/             ← the zip extracts to this folder
    ├── passenger_wsgi.py     ← Passenger entrypoint (callable: application)
    ├── backend/              ← Flask API + requirements.txt
    ├── frontend/dist/        ← index.html, assets/, media/ (served by Flask)
    ├── data/                 ← sleekculture.db + uploads/ (whole datastore)
    ├── .env.example          ← copy to .env and fill in (never upload .env)
    ├── DEPLOYMENT_GUIDE.md   ← this guide
    └── README-DEPLOY.txt
```

cPanel → **File Manager** → open `/home/USERNAME` → **Upload** the zip → right-click
→ **Extract** → delete the zip afterwards.

If Hosting.com has enabled SSH for your account, `scp` is faster:

```bash
scp sleekculture-hostingcom.zip USER@your-server:/home/USER/
ssh USER@your-server 'cd ~ && unzip sleekculture-hostingcom.zip'
```

### 3b. What goes where

| Path | Where it lives | Never put it in |
| --- | --- | --- |
| `passenger_wsgi.py` | `/home/USER/sleekculture/` | `public_html` |
| `backend/` | `/home/USER/sleekculture/backend/` | `public_html` |
| `frontend/dist/` | `/home/USER/sleekculture/frontend/dist/` | `public_html` |
| `data/` (DB + photos) | `/home/USER/sleekculture/data/` | `public_html` |
| `.env` | `/home/USER/sleekculture/.env` | anywhere public / git |
| `public_html/` | leave empty; Passenger serves the app | — |

**Why nothing in `public_html`:** the database, uploads and `.env` would be
world-readable, and Passenger needs the application root outside the docroot.
Flask serves `frontend/dist` itself, so the docroot has nothing to do.

### 3c. Rebooting an existing site (keeping data)

Skip the packaged `data/` and upload your own `data/` folder instead (from the
repo root, or a cPanel backup) — it holds products, orders, customers and image
uploads. Never mix an old DB with a newer schema without a backup first.

---

## 4. Create the Python application in cPanel

1. cPanel → **Software** → **Setup Python App** → **CREATE APPLICATION**.
2. **Python version:** 3.11 or 3.12.
3. **Application root:** `sleekculture` (the folder from step 3).
4. **Application URL:** choose your domain and leave the path **empty**, so the
   store owns the whole domain (`https://yourdomain.com/`).
5. **Application startup file:** `passenger_wsgi.py`
   **Application entry point:** `application`
   (Leave both blank if the form requires nothing here — Passenger then uses the
   `passenger_wsgi.py` we ship.)
6. **Passenger log file:** `stderr.log` (useful for diagnosis).
7. Click **CREATE**. cPanel builds a virtualenv and creates a stub
   `passenger_wsgi.py`.

**Replace that stub** with the one from this repo (File Manager → edit
`passenger_wsgi.py`), which is:

```python
import os, sys
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.join(PROJECT_ROOT, "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)
from wsgi import app as application
```

---

## 5. Install dependencies and configure

In the Setup Python App screen, copy the **"Enter to the virtual environment"**
command (it looks like
`source /home/USER/virtualenv/sleekculture/3.12/bin/activate && cd /home/USER/sleekculture`)
and run it over SSH, then:

```bash
pip install -r backend/requirements.txt
```

No SSH? The same screen has **Run Pip Install** — point it at
`backend/requirements.txt`.

Create the config file in the app root (`/home/USER/sleekculture/.env`):

```bash
cat > ~/sleekculture/.env <<'EOF'
ADMIN_EMAIL=jnrvinnie@gmail.com
ADMIN_PASSWORD=REPLACE-WITH-A-NEW-STRONG-PASSWORD
COOKIE_SECURE=1
PORT=3001
EOF
chmod 600 ~/sleekculture/.env
```

| Variable | Value on Hosting.com |
| --- | --- |
| `ADMIN_EMAIL` / `ADMIN_PASSWORD` | Read **only on first boot** to create the admin. Afterwards change it in Admin → Settings. |
| `COOKIE_SECURE` | `1` — **only after HTTPS works** (step 7). With `1` over plain HTTP, sign-in silently fails. |
| `CURRENCY` rates | Fetched automatically from a public rate feed and cached for an hour; no key needed. With no outbound network the store falls back to bundled rates rather than breaking. |
| `DATA_DIR` | Leave unset → `/home/USER/sleekculture/data`. Persistent across restarts; this is your whole datastore. |
| `PORT` | Ignored by Passenger; harmless. |
| `PAYSTACK_PUBLIC_KEY` | `pk_test_…` / `pk_live_…` from Paystack → Settings → API Keys. Safe in the browser; needed for the on-page card window. |
| `PAYSTACK_SECRET_KEY` | `sk_test_…` / `sk_live_…`. Server-only — every payment is verified with it before an order is marked paid. Never expose it. |
| `PAYSTACK_CURRENCY` | `NGN` for a Nigerian Paystack account. Customer totals are shown in their own currency and converted to this at payment time. |
| `SMTP_*` / `MAIL_FROM` | Order emails. See section 12. Optional — with none set the store sends no email. |
| `EXA_API_KEY` | Optional admin web search. |

Make sure the app can write to `data/`:

```bash
mkdir -p ~/sleekculture/data/uploads && chmod 755 ~/sleekculture/data ~/sleekculture/data/uploads
```

The packaged `data/sleekculture.db` already holds your 16 products, so the first
request just starts the app — no catalogue is seeded. If you deploy with an
**empty** `data/` instead (e.g. you deleted it), the app creates the schema and
seeds `backend/fallback_products.json`, which carries the same 16 products and
stores the same photos into `data/uploads`, so the store looks correct either
way. The packaged `data/` is still preferable because it also holds your store
settings.

Your admin account does not exist yet — it is created once, on the first boot,
from `ADMIN_EMAIL` / `ADMIN_PASSWORD`. That is why those two values must be set
before you visit the site, and why no password ever ships inside the zip.

---

## 6. Restart and test

cPanel → Setup Python App → **RESTART** (do this after every code or env change —
Passenger caches the process).

Check, in this order:

| URL | Expected |
| --- | --- |
| `https://yourdomain.com/` | Homepage, hero image, product grid |
| `https://yourdomain.com/api/products` | JSON array (proves the Python app is running) |
| `https://yourdomain.com/#/shop` | Category page |
| `https://yourdomain.com/#/product/<id>` | Product detail with sizes/colours |
| `https://yourdomain.com/robots.txt` | Shows your domain in the Sitemap line |
| `https://yourdomain.com/#/admin` | Admin sign-in; use the `.env` credentials |

If `/` returns the Hosting.com "It works!" page, the Application URL is not
mapped to the Python app. If `/api/products` returns HTML, the frontend build is
missing from `frontend/dist`.

---

## 7. Domain, DNS and SSL

1. **Point the domain at Hosting.com.** Either set the domain's nameservers to
   the pair Hosting.com shows in cPanel → *Domains* (recommended), or keep your
   current DNS and add an `A` record for `@` pointing at the account's server IP
   plus a `CNAME` for `www`. Use exactly the values the dashboard prints — they
   are account-specific.
2. **Add the domain in cPanel → Domains** so the account answers for it.
3. **SSL:** cPanel → **SSL/TLS Status** → *Run AutoSSL* (free Let's Encrypt
   certificate). Wait for "issued".
4. **Force HTTPS:** cPanel → Domains → the domain's settings → enable
   **Force HTTPS Redirect**.
5. Only now set `COOKIE_SECURE=1` in `.env` and **RESTART** the app.
6. Change the admin password in Admin → Settings, since the `.env` value was
   typed once and seeding only happens on first boot.

DNS propagation can take an hour; check with `nslookup yourdomain.com`.

---

## 8. Static-only alternative (no Python)

If you only want the storefront (browsing, cart, checkout simulated in the
visitor's browser, no admin/accounts/real orders):

1. Build with `SITE_URL=https://yourdomain.com npm run build`.
2. Upload the **contents of `frontend/dist`** into `public_html`.
3. Hosting.com already serves `index.html`; add nothing.

The storefront detects the missing backend and shows demo mode automatically.
This is a fallback, not the recommended route — orders are not saved on the
server.

---

## 9. Shared-hosting characteristics to know

| Topic | Reality on shared hosting |
| --- | --- |
| Concurrency | Passenger runs your app in a single account process group; fine for low-traffic stores, and it can hit CPU/memory limits under load (503/508 errors). |
| Async servers | Not used. The app is plain WSGI; `waitress` is installed but Passenger drives it. |
| Background threads | The session-purge thread works, but may be killed between requests; expired sessions are also filtered on read, so nothing breaks. |
| SQLite | Writes via WAL mode; fine for this workload. Back up `data/` regularly — it is the entire datastore. |
| Outbound HTTPS | Needed for Paystack (`api.paystack.co`) and Exa. Usually allowed; if payments fail with a connection error, ask support to open it. |
| Uploads | Images up to 2 MB, requests capped at 16 MB. Both are app-side, not PHP settings. |
| Email | The app does **not** send email yet. Order confirmations on-screen only. |
| Backups | cPanel → Backup / Backup Wizard, plus copy `data/` before any migration. |

---

## 10. Troubleshooting

| Symptom | Cause / fix |
| --- | --- |
| "It works!" page | Application URL not mapped, or app not created for that domain. |
| 500 on every page | Missing dependency: activate the venv and `pip install -r backend/requirements.txt`, then RESTART. |
| `ModuleNotFoundError: wsgi` | `passenger_wsgi.py` is in the wrong folder — it must sit beside `backend/`. |
| Blank page, 404s on assets | Built with a wrong `SITE_URL`/`BASE_PATH`, or `frontend/dist` not uploaded. Rebuild and re-upload. |
| Sign-in appears to work then forgets you | `COOKIE_SECURE=1` while the site is still HTTP. Fix SSL, or set `COOKIE_SECURE=0` temporarily. |
| Images uploaded in admin don't show | `data/uploads` missing or not writable (`chmod 755`). |
| Login says "database is locked" | Two processes writing at once during a long request; retry. Rare in normal use. |
| Changes don't appear | Passenger caches code — RESTART the app, and hard-refresh the browser for hashed assets. |
| `stderr.log` grows huge | Truncate it via File Manager; it logs every request line. |

---

## 11. Testing card payments

Card payments stay switched off until both Paystack keys are in `.env`. Nothing
breaks in the meantime — checkout simply offers bank transfer and pay on
delivery only.

1. Paystack dashboard → **Settings → API Keys & Webhooks** → copy the **test**
   keys (`pk_test_…`, `sk_test_…`).
2. Put them in `~/sleekculture/.env`:

   ```bash
   PAYSTACK_PUBLIC_KEY=pk_test_xxxxxxxx
   PAYSTACK_SECRET_KEY=sk_test_xxxxxxxx
   PAYSTACK_CURRENCY=NGN
   ```

   `chmod 600 .env`, then **RESTART** the application.
3. Confirm the account and currency:

   ```bash
   source ~/virtualenv/sleekculture/3.12/bin/activate
   python ~/sleekculture/scripts/check-paystack.py
   ```

   It prints the mode (TEST/LIVE), the balance per currency, and complains if
   `PAYSTACK_CURRENCY` doesn't match what the account settles in.
4. Open the site, add a product, go to checkout and choose **Debit / Credit
   Card**. Pay with Paystack's test card:

   | Scenario | Card | Details |
   | --- | --- | --- |
   | Success | `4084 0840 8408 4081` | CVV `408`, any future expiry |
   | Declined | `4084 0800 0000 5408` | CVV `001` |
   | PIN + OTP | `5060 6666 6666 6666 666` | CVV `123`, PIN `1234`, OTP `123456` |

5. A successful payment must end on the order confirmation with payment status
   **paid**, and the order must show as paid in Admin → Orders. A declined card
   must leave the order **pending** with a visible error.

Only when all of that passes, replace both keys with `pk_live_…`/`sk_live_…`,
RESTART, and do one small real purchase to confirm.

**Never** put the secret key in `frontend/`, in a git commit, or in a chat
message. It belongs in `.env` on the server only.

---

## 12. Order emails (confirmations and receipts)

The store sends two emails: an acknowledgement when an order is placed, and a
receipt when payment is confirmed (either by Paystack verification or when you
mark a bank-transfer order paid in Admin → Orders). Each is sent exactly once.

With no mail settings the store still works and sends nothing — email is an
optional layer, not a dependency.

**Option A - your own mailbox (recommended on cPanel).** No third-party
signup, no DNS records to add.

1. cPanel -> **Email Accounts** -> **+ Create**.
   - Domain: your domain; Username: `orders` (so the address is
     `orders@yourdomain.com`).
   - Password: generate a strong one and save it - it goes in `.env`, not
     anywhere else.
   - Mailbox quota: 250 MB is plenty; the store only sends.
   - **Create**.
2. Still in **Email Accounts**, click **Connect Devices** next to the new
   mailbox. It shows the exact outgoing server and port your host wants
   (usually `mail.yourdomain.com`, port 465 SSL or 587 STARTTLS). Use those
   values rather than guessing.
3. Add to the `.env` in the application root (the folder *above*
   `public_html`), then **restart the app** (cPanel -> Setup Python App ->
   Restart, or `touch tmp/restart.txt`):

   ```bash
   MAIL_FROM=orders@yourdomain.com
   MAIL_FROM_NAME=sleekculture
   SMTP_HOST=mail.yourdomain.com
   SMTP_PORT=465
   SMTP_USER=orders@yourdomain.com
   SMTP_PASS=<the mailbox password>
   SMTP_SECURE=ssl          # starttls if you use port 587
   MAIL_REPLY_TO=sleekculture.ng@gmail.com
   ```

   `MAIL_FROM` must be the same domain as `SMTP_USER`, or the mail server
   refuses the message as forged mail.
4. **Prove it before a customer tests it.** From cPanel -> **Terminal** (or
   SSH), in the application root:

   ```bash
   source /home/USERNAME/virtualenv/sleekculture/3.12/bin/activate
   python scripts/check-mail.py --to you@example.com
   ```

   It prints the resolved transport, host and port (never the password), then
   sends one short test message and explains any failure: wrong mailbox
   password, blocked port 465, TLS mode mismatch, or a hostname that does not
   resolve. `PASS` means the settings work; check the inbox, including spam.
5. **Place one real test order** and look for `[mail] sent` in the app's
   error log (`stderr.log` in the application root). The customer receives an
   acknowledgement immediately; the receipt follows when you mark the order
   paid (Admin -> Orders -> payment status **paid**).

**Make sure mail is trusted (SPF/DKIM).** In cPanel open **Email
Deliverability** -> your domain -> **Repair** (or **Enable**). This adds the
SPF and DKIM DNS records that stop Gmail/Outlook filing receipts as spam.
Existing DNS records may need a minute to propagate.

**Option B - Resend (if outbound SMTP is blocked).** Create a Resend account,
verify the sending domain, then set `RESEND_API_KEY` and `MAIL_FROM` instead of
the `SMTP_*` values.

**Test it locally first.** Add `MAIL_PROVIDER=console` and place an order: the
message is written to `data/mail-outbox/*.txt` instead of being sent, which
proves the templates and the triggers without touching a mail server.

**If mail stops working**, run `python scripts/check-mail.py --print-only`
first - it shows which values the running app would use and flags missing
ones. A send failure is logged and never blocks the sale.

---

## 13. After Hosting.com is verified

1. Run the checklist in section 6 on the real domain, including a test order.
2. Then, and only then, retire the old deployments (Vercel project, GitHub
   Pages) — or keep them as a staging copy.
3. Submit `https://yourdomain.com/sitemap.xml` in Google Search Console.

Your GitHub repository, Vercel project and existing source are untouched by
everything in this document.
