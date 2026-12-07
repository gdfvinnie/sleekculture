"""
Production entrypoint used by the Docker image (Render, Railway, Fly, a VPS).

Serves the whole site — storefront, API and /#/admin — through waitress, a
production WSGI server, on the port the platform provides:

    PORT=10000 python serve.py

`backend/app.py` still runs the Flask dev server for local development.
"""

import os

from waitress import serve

from app import app

if __name__ == "__main__":
    # Render (and most PaaS hosts) inject PORT. 10000 is Render's default.
    port = int(os.environ.get("PORT") or 10000)
    print(f"[server] sleekculture on http://0.0.0.0:{port}")
    serve(app, host="0.0.0.0", port=port, threads=8, channel_timeout=120)
