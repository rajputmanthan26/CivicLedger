import threading
import time
import requests
from flask import Blueprint, current_app, jsonify, request

from ..security import sanitize_text

geo_bp = Blueprint("geo", __name__, url_prefix="/api/geo")

# Simple in-memory TTL cache + 1.1s rate guard to respect public geocoding policies
_CACHE: dict[str, tuple[float, list]] = {}
_CACHE_TTL_SECONDS = 300
_LAST_UPSTREAM_TS = 0.0
_LOCK = threading.Lock()


@geo_bp.get("/search")
def geocode_search():
    q = sanitize_text(request.args.get("q"), 140)
    if len(q) < 3:
        return jsonify({"error": "Enter at least 3 characters to search location."}), 400

    cache_key = q.lower()
    now = time.time()

    with _LOCK:
        cached = _CACHE.get(cache_key)
        if cached and (now - cached[0]) < _CACHE_TTL_SECONDS:
            return jsonify({"results": cached[1], "cached": True})

    geocoder_url = current_app.config.get("GEOCODER_URL", "https://nominatim.openstreetmap.org/search")

    global _LAST_UPSTREAM_TS
    with _LOCK:
        elapsed = time.time() - _LAST_UPSTREAM_TS
        if elapsed < 1.1:
            time.sleep(1.1 - elapsed)
        _LAST_UPSTREAM_TS = time.time()

    try:
        resp = requests.get(
            geocoder_url,
            params={"q": q, "format": "json", "limit": 5, "countrycodes": "in"},
            headers={"User-Agent": "CivicLedgerAcademicPrototype/1.0 (civicledger-edu)"},
            timeout=6,
        )
        resp.raise_for_status()
        raw = resp.json()
        results = [
            {
                "display_name": item.get("display_name"),
                "latitude": float(item["lat"]),
                "longitude": float(item["lon"]),
            }
            for item in raw
            if "lat" in item and "lon" in item
        ]
        with _LOCK:
            _CACHE[cache_key] = (time.time(), results)
        return jsonify({"results": results, "cached": False})
    except Exception as exc:
        return jsonify({"results": [], "warning": f"Geocoder unreachable ({exc}). Select location directly on the map."}), 200
