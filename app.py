"""
Flask web server for the live SPC severe weather map.
Caches the generated HTML for CACHE_TTL seconds, then regenerates.
"""

import os
import time
import threading
import logging
from flask import Flask, Response, jsonify, request
from map_generator import generate_map

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

app = Flask(__name__)

CACHE_TTL = int(os.environ.get("CACHE_TTL_SECONDS", 3600))  # default 1 hour

_cache: dict = {"html": None, "generated_at": 0.0, "error": None}
_lock = threading.Lock()


def _refresh(day: int = 1) -> str:
    log.info("Generating map for Day %d...", day)
    html = generate_map(day)
    with _lock:
        _cache["html"] = html
        _cache["generated_at"] = time.time()
        _cache["error"] = None
    log.info("Map generation complete (%.1f KB).", len(html) / 1024)
    return html


def _get_html(day: int = 1) -> str:
    with _lock:
        age = time.time() - _cache["generated_at"]
        cached = _cache["html"]

    if cached is None or age > CACHE_TTL:
        return _refresh(day)
    return cached


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    day = int(request.args.get("day", 1))
    day = max(1, min(day, 3))
    try:
        html = _get_html(day)
        return Response(html, mimetype="text/html")
    except Exception as exc:
        log.exception("Map generation failed")
        return Response(
            f"<h2>Map unavailable</h2><pre>{exc}</pre>"
            "<p>SPC data may not be published yet, or there's no active outlook. "
            "<a href='/refresh'>Retry</a></p>",
            status=503,
            mimetype="text/html",
        )


@app.route("/refresh")
def refresh():
    day = int(request.args.get("day", 1))
    day = max(1, min(day, 3))
    with _lock:
        _cache["generated_at"] = 0.0  # expire cache
    try:
        _refresh(day)
        return jsonify({"status": "ok", "day": day})
    except Exception as exc:
        log.exception("Refresh failed")
        return jsonify({"status": "error", "detail": str(exc)}), 503


@app.route("/health")
def health():
    with _lock:
        age = time.time() - _cache["generated_at"]
        has_map = _cache["html"] is not None
    return jsonify({
        "status": "ok",
        "map_cached": has_map,
        "cache_age_seconds": round(age) if has_map else None,
        "cache_ttl_seconds": CACHE_TTL,
    })


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
