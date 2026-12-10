#!/usr/bin/env python3
"""Build the Hosting.com (cPanel + Phusion Passenger) upload package.

    python scripts/package-hostingcom.py
    python scripts/package-hostingcom.py --site-url https://www.sleekculture.ng
    python scripts/package-hostingcom.py --skip-build   # reuse frontend/dist

What it produces: sleekculture-hostingcom.zip, which extracts to a single
`sleekculture/` folder ready to upload to the cPanel home directory.

The package contains the compiled storefront, the Flask backend, the product
photos and a *clean* SQLite database (catalogue + store settings only). It
never contains .env, admin accounts, customer accounts, orders, sessions or
newsletter subscribers — those must be created on the server.
"""

import argparse
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND = os.path.join(ROOT, "backend")
FRONTEND = os.path.join(ROOT, "frontend")
DEV_DB = os.path.join(ROOT, "data", "sleekculture.db")
DEV_UPLOADS = os.path.join(ROOT, "data", "uploads")
STAGE = os.path.join(ROOT, ".deploy", "sleekculture")
OUT_ZIP = os.path.join(ROOT, "sleekculture-hostingcom.zip")

BACKEND_FILES = [
    "app.py",
    "wsgi.py",
    "database.py",
    "products.py",
    "orders.py",
    "admin_auth.py",
    "customer_auth.py",
    "customer_session_guard.py",
    "analytics.py",
    "currency.py",
    "mailer.py",
    "uploads.py",
    "security.py",
    "web_search.py",
    "fallback_products.json",
    "requirements.txt",
]

README = """SLEEKCULTURE - Hosting.com (cPanel) deployment
================================================

Upload this whole `sleekculture` folder to your cPanel home directory,
NOT into public_html. Full instructions: DEPLOYMENT_GUIDE.md

1. cPanel -> Setup Python App -> Create Application
     Python version ....... 3.11 or 3.12
     Application root ..... sleekculture
     Application URL ...... your domain, path left empty
     Application startup .. passenger_wsgi.py
     Application entry .... application
2. In the app's "Command" box, install dependencies:
     source /home/USER/virtualenv/sleekculture/3.12/bin/activate && pip install -r /home/USER/sleekculture/backend/requirements.txt
3. Create /home/USER/sleekculture/.env from .env.example and set at least
     ADMIN_EMAIL=you@example.com
     ADMIN_PASSWORD=<a strong new password>
     COOKIE_SECURE=0        (switch to 1 after HTTPS is live)
     PAYSTACK_PUBLIC_KEY=pk_...   (card payments; public, safe in browser)
     PAYSTACK_SECRET_KEY=sk_...   (card payments; server only, never expose)
     PAYSTACK_CURRENCY=NGN        (currency your Paystack account settles in)
   Optional: order emails (receipts). Create a mailbox in cPanel -> Email
   Accounts, then add:
     MAIL_FROM=orders@yourdomain.com
     SMTP_HOST=mail.yourdomain.com
     SMTP_PORT=465
     SMTP_USER=orders@yourdomain.com
     SMTP_PASS=<mailbox password>
   Without these the store runs normally and simply sends no email.
   chmod 600 .env
4. Restart the application, then sign in at https://yourdomain/#/admin

public_html must stay empty - Passenger serves the app at the domain root.
Never move backend/, data/ or .env into public_html.

The database in data/sleekculture.db holds the catalogue and store settings
only: no admin account, no customers, no orders. Back up data/ regularly.
"""


def run_build(site_url):
    print(f"[build] vite build (SITE_URL={site_url})")
    env = dict(os.environ, SITE_URL=site_url)
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    if not npm:
        sys.exit("[build] npm not found - install Node or pass --skip-build")
    result = subprocess.run([npm, "run", "build"], cwd=FRONTEND, env=env)
    if result.returncode != 0:
        sys.exit(f"[build] failed with exit code {result.returncode}")
    dist = os.path.join(FRONTEND, "dist")
    if not os.path.isfile(os.path.join(dist, "index.html")):
        sys.exit("[build] frontend/dist/index.html missing after build")


def copy_backend():
    target = os.path.join(STAGE, "backend")
    os.makedirs(target, exist_ok=True)
    for name in BACKEND_FILES:
        src = os.path.join(BACKEND, name)
        if not os.path.isfile(src):
            sys.exit(f"[stage] missing backend file: {name}")
        shutil.copy2(src, os.path.join(target, name))
    shutil.copy2(os.path.join(ROOT, "passenger_wsgi.py"), os.path.join(STAGE, "passenger_wsgi.py"))
    for doc in ("DEPLOYMENT_GUIDE.md", ".env.example"):
        src = os.path.join(ROOT, doc)
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(STAGE, doc))
    # Helper scripts referenced by the guide (read-only, no secrets).
    scripts_dir = os.path.join(STAGE, "scripts")
    os.makedirs(scripts_dir, exist_ok=True)
    for name in ("check-paystack.py", "check-mail.py"):
        src = os.path.join(ROOT, "scripts", name)
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(scripts_dir, name))

    with open(os.path.join(STAGE, "README-DEPLOY.txt"), "w", encoding="utf-8") as f:
        f.write(README)


def build_clean_database():
    """Schema + catalogue + store settings, with every account/order removed."""
    data_dir = os.path.join(STAGE, "data")
    uploads_dir = os.path.join(data_dir, "uploads")
    os.makedirs(uploads_dir, exist_ok=True)

    # Create the schema exactly as the app does, with no admin seeding.
    saved_env = {k: os.environ.pop(k, None) for k in ("DATA_DIR", "ADMIN_EMAIL", "ADMIN_PASSWORD")}
    os.environ["DATA_DIR"] = data_dir
    sys.path.insert(0, BACKEND)
    try:
        import database  # noqa: E402

        database.init_db()
        target_path = database.DB_PATH
    finally:
        for key, value in saved_env.items():
            os.environ.pop("DATA_DIR", None)
            if value is not None:
                os.environ[key] = value
        sys.path.remove(BACKEND)

    if not os.path.isfile(DEV_DB):
        sys.exit(f"[db] source catalogue not found: {DEV_DB}")

    src = sqlite3.connect(DEV_DB)
    src.row_factory = sqlite3.Row
    dst = sqlite3.connect(target_path)
    dst.row_factory = sqlite3.Row
    try:
        dst.execute("DELETE FROM products")
        dst.execute("DELETE FROM admin_settings")
        for table in ("products", "admin_settings"):
            rows = src.execute(f"SELECT * FROM {table}").fetchall()
            if not rows:
                continue
            cols = rows[0].keys()
            placeholders = ", ".join("?" for _ in cols)
            dst.executemany(
                f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({placeholders})",
                [tuple(r[c] for c in cols) for r in rows],
            )
        dst.commit()

        # Guarantee the shipped database carries no personal or account data.
        for table in ("admin_users", "admin_sessions", "users", "user_sessions", "orders", "newsletter_subscribers"):
            dst.execute(f"DELETE FROM {table}")
        dst.commit()
        dst.execute("VACUUM")

        # Copy only the photos the catalogue actually references.
        referenced = set()
        for row in dst.execute("SELECT images FROM products"):
            for url in json.loads(row["images"] or "[]"):
                referenced.add(os.path.basename(url))
        missing = []
        for name in sorted(referenced):
            src_file = os.path.join(DEV_UPLOADS, name)
            if os.path.isfile(src_file):
                shutil.copy2(src_file, os.path.join(uploads_dir, name))
            else:
                missing.append(name)
        if missing:
            print(f"[db] WARNING: {len(missing)} referenced image(s) not found: {missing}")
        print(f"[db] {dst.execute('SELECT COUNT(*) FROM products').fetchone()[0]} products, "
              f"{len(referenced) - len(missing)} images")
    finally:
        src.close()
        dst.close()


def write_zip():
    if os.path.exists(OUT_ZIP):
        os.remove(OUT_ZIP)
    count = 0
    with zipfile.ZipFile(OUT_ZIP, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for folder, _dirs, files in os.walk(STAGE):
            for name in sorted(files):
                if name.endswith((".pyc", ".pyo")) or name == ".env":
                    continue
                full = os.path.join(folder, name)
                rel = os.path.relpath(full, os.path.dirname(STAGE))
                zf.write(full, rel.replace(os.sep, "/"))
                count += 1
    return count


def verify(count):
    print("[verify] zip contents")
    with zipfile.ZipFile(OUT_ZIP) as zf:
        bad = zf.testzip()
        if bad:
            sys.exit(f"[verify] corrupt entry: {bad}")
        names = zf.namelist()
    problems = []
    if any(n.endswith("/.env") or n.endswith(".env") for n in names):
        problems.append(".env present")
    if any("__pycache__" in n for n in names):
        problems.append("__pycache__ present")
    if not any(n.endswith("/passenger_wsgi.py") for n in names):
        problems.append("passenger_wsgi.py missing")
    if not any(n.endswith("/frontend/dist/index.html") for n in names):
        problems.append("built index.html missing")
    if not any(n.endswith("/backend/requirements.txt") for n in names):
        problems.append("requirements.txt missing")
    if not any(n.endswith("/scripts/check-paystack.py") for n in names):
        problems.append("scripts/check-paystack.py missing")
    if not any(n.endswith("/scripts/check-mail.py") for n in names):
        problems.append("scripts/check-mail.py missing")
    for p in problems:
        print(f"[verify] FAIL: {p}")
    if problems:
        sys.exit(1)
    size = os.path.getsize(OUT_ZIP) / (1024 * 1024)
    print(f"[verify] OK - {count} files, {size:.2f} MB, no secrets, no bytecode")


def main():
    parser = argparse.ArgumentParser(description="Build the Hosting.com upload package")
    parser.add_argument("--site-url", default="https://sleekculture.ng")
    parser.add_argument("--skip-build", action="store_true")
    args = parser.parse_args()

    if not args.skip_build:
        run_build(args.site_url)
    if not os.path.isfile(os.path.join(FRONTEND, "dist", "index.html")):
        sys.exit("[stage] frontend/dist/index.html missing - build first")

    if os.path.isdir(STAGE):
        shutil.rmtree(STAGE)
    os.makedirs(STAGE, exist_ok=True)

    shutil.copytree(os.path.join(FRONTEND, "dist"), os.path.join(STAGE, "frontend", "dist"))
    copy_backend()
    build_clean_database()
    count = write_zip()
    verify(count)
    print(f"[done] {OUT_ZIP}")


if __name__ == "__main__":
    main()
