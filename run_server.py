"""Launcher script for OGSTATS — accessible on both localhost and local Wi-Fi (mobile)."""

import os
import sys
import uvicorn

sys.path.insert(0, os.path.abspath("."))
from ogstats.core.config import get_lan_ipv4  # noqa: E402


if __name__ == "__main__":
    host = os.getenv("OGSTATS_HOST", "0.0.0.0")
    port = int(os.getenv("OGSTATS_PORT", "8000"))
    lan_ip = get_lan_ipv4()

    print("=" * 68)
    print("  OGSTATS — Football & NBA Quantitative Analytics Suite")
    print(f"  En esta PC:      http://localhost:{port}")
    if lan_ip != "127.0.0.1":
        print(f"  En tu celular:   http://{lan_ip}:{port}  (misma red Wi-Fi)")
    print(f"  Swagger Docs:    http://localhost:{port}/docs")
    print("=" * 68)
    uvicorn.run("ogstats.presentation.api.app:app", host=host, port=port, reload=True)
