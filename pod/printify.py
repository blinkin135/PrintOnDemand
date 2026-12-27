"""Small Printify client using only the standard library."""
import base64
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE = "https://api.printify.com/v1"


class PrintifyError(RuntimeError):
    pass


def call(method, path, body=None):
    # In a Claude cloud session the proxy adds the saved token; elsewhere set PRINTIFY_API_TOKEN.
    headers = {"User-Agent": "PrintOnDemand-pipeline", "Content-Type": "application/json"}
    if token := os.environ.get("PRINTIFY_API_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    data = None if body is None else json.dumps(body).encode()
    for attempt in range(4):
        req = urllib.request.Request(f"{BASE}/{path}", data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                raw = r.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:600]
            # Only 429 is retried for writes, so a timeout can't create a duplicate product.
            if attempt < 3 and (e.code == 429 or (method == "GET" and e.code >= 500)):
                time.sleep(10 * (attempt + 1))
                continue
            raise PrintifyError(f"{method} {path}: HTTP {e.code} {detail}") from None


def upload(path):
    path = Path(path)
    return call("POST", "uploads/images.json",
                {"file_name": path.name, "contents": base64.b64encode(path.read_bytes()).decode()})["id"]


def us_shipping(blueprint, provider):
    """Highest listed US first-item shipping per variant."""
    out = {}
    data = call("GET", f"catalog/blueprints/{blueprint}/print_providers/{provider}/shipping.json")
    for p in data["profiles"]:
        if "US" in p["countries"]:
            for v in p["variant_ids"]:
                out[v] = max(out.get(v, 0), p["first_item"]["cost"])
    return out
