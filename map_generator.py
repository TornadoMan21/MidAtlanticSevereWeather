"""
Live SPC Day 1 severe weather map generator.
Fetches SPC categorical outlook GeoJSON, spatially joins to county shapes,
and returns a self-contained Folium HTML string.
"""

import json
import os
import time
import requests
import folium
from folium import GeoJson, GeoJsonTooltip, Element
from shapely.geometry import shape, Point
from pathlib import Path
from datetime import datetime, timezone

# ---------------------------------------------------------------------------
# Data sources
# ---------------------------------------------------------------------------
COUNTY_URL = "https://raw.githubusercontent.com/plotly/datasets/master/geojson-counties-fips.json"
STATE_URL = "https://raw.githubusercontent.com/PublicaMundi/MappingAPI/master/data/geojson/us-states.json"
SPC_URLS = {
    1: "https://www.spc.noaa.gov/products/outlook/day1otlk_cat.lyr.geojson",
    2: "https://www.spc.noaa.gov/products/outlook/day2otlk_cat.lyr.geojson",
    3: "https://www.spc.noaa.gov/products/outlook/day3otlk_cat.lyr.geojson",
}

TMP = Path(os.environ.get("CACHE_DIR", "/tmp"))

# ---------------------------------------------------------------------------
# Risk config
# ---------------------------------------------------------------------------
RISK_ORDER = ["HIGH", "MDT", "ENH", "SLGT", "MRGL", "TSTM"]

RISK_META = {
    "HIGH": {"fill": "#ff00ff", "stroke": "#cc00cc", "label": "High"},
    "MDT":  {"fill": "#e8001c", "stroke": "#a80014", "label": "Moderate"},
    "ENH":  {"fill": "#e8a22b", "stroke": "#b87000", "label": "Enhanced"},
    "SLGT": {"fill": "#f6f67d", "stroke": "#c8b400", "label": "Slight"},
    "MRGL": {"fill": "#66c57f", "stroke": "#2e8b57", "label": "Marginal"},
    "TSTM": {"fill": "#c1e9c1", "stroke": "#7bbf7b", "label": "General Thunder"},
}

TARGET_STATES = {
    "11", "24", "51", "54", "10", "34", "42",
    "36", "37", "45", "13", "47", "39",
}
TARGET_STATE_NAMES = {
    "District of Columbia", "Maryland", "Virginia", "West Virginia",
    "Delaware", "New Jersey", "Pennsylvania", "New York",
    "North Carolina", "South Carolina", "Georgia", "Tennessee", "Ohio",
}


# ---------------------------------------------------------------------------
# Caching helpers
# ---------------------------------------------------------------------------
def _fetch_json(url, cache_path: Path, max_age_hours: float) -> dict:
    if cache_path.exists():
        age_h = (time.time() - cache_path.stat().st_mtime) / 3600
        if age_h < max_age_hours:
            return json.loads(cache_path.read_text())
    resp = requests.get(url, timeout=30, headers={"User-Agent": "SevereWeatherMap/1.0"})
    resp.raise_for_status()
    data = resp.json()
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(data))
    return data


def fetch_counties() -> dict:
    return _fetch_json(COUNTY_URL, TMP / "counties.geojson", max_age_hours=720)


def fetch_states() -> dict:
    return _fetch_json(STATE_URL, TMP / "states.geojson", max_age_hours=720)


def fetch_spc(day: int = 1) -> dict:
    url = SPC_URLS[day]
    return _fetch_json(url, TMP / f"spc_day{day}.geojson", max_age_hours=0.5)


# ---------------------------------------------------------------------------
# Risk label extraction (handles SPC field name variations)
# ---------------------------------------------------------------------------
KNOWN_LABELS = set(RISK_ORDER)

def _extract_label(props: dict) -> str | None:
    for key in ("LABEL", "LABEL2", "label", "CATEGORY", "DN"):
        val = str(props.get(key, "")).strip().upper()
        if val in KNOWN_LABELS:
            return val
    return None


# ---------------------------------------------------------------------------
# Spatial join: SPC polygons → county centroids
# ---------------------------------------------------------------------------
def build_spc_index(spc_geojson: dict) -> list[tuple[str, object]]:
    """Return [(risk_label, shapely_geom), ...] ordered highest→lowest risk."""
    result = []
    for f in spc_geojson.get("features", []):
        label = _extract_label(f.get("properties", {}))
        if label:
            try:
                result.append((label, shape(f["geometry"])))
            except Exception:
                pass
    result.sort(key=lambda x: RISK_ORDER.index(x[0]))
    return result


def county_risk(centroid_xy: tuple, spc_index: list) -> str | None:
    pt = Point(centroid_xy)
    for label, poly in spc_index:
        try:
            if poly.contains(pt):
                return label
        except Exception:
            pass
    return None


# ---------------------------------------------------------------------------
# Map builder
# ---------------------------------------------------------------------------
def generate_map(day: int = 1) -> str:
    counties_data = fetch_counties()
    states_data = fetch_states()
    spc_data = fetch_spc(day)

    spc_index = build_spc_index(spc_data)
    active_labels = {lbl for lbl, _ in spc_index}

    # Filter to region and assign risk
    features = [f for f in counties_data["features"] if f["id"][:2] in TARGET_STATES]
    for f in features:
        geom = shape(f["geometry"])
        centroid = (geom.centroid.x, geom.centroid.y)
        risk = county_risk(centroid, spc_index)
        f["properties"]["risk"] = risk or "—"

    county_geojson = {"type": "FeatureCollection", "features": features}

    # State border subset
    state_features = [
        f for f in states_data["features"]
        if f["properties"].get("name") in TARGET_STATE_NAMES
    ]

    # ---------------------------------------------------------------------------
    # Folium map
    # ---------------------------------------------------------------------------
    m = folium.Map(location=[38.9, -77.5], zoom_start=6, tiles=None)
    folium.TileLayer("CartoDB positron", name="Light", control=True).add_to(m)
    folium.TileLayer("CartoDB dark_matter", name="Dark", control=True).add_to(m)

    def style_fn(feature):
        risk = feature["properties"].get("risk")
        meta = RISK_META.get(risk)
        if not meta:
            return {"fillColor": "#ffffff", "color": "#cccccc", "weight": 0.3, "fillOpacity": 0.0}
        return {"fillColor": meta["fill"], "color": meta["stroke"], "weight": 0.8, "fillOpacity": 0.65}

    def highlight_fn(feature):
        return {"weight": 2, "color": "#333333", "fillOpacity": 0.85}

    GeoJson(
        county_geojson,
        name=f"SPC Day {day} Outlook",
        style_function=style_fn,
        highlight_function=highlight_fn,
        tooltip=GeoJsonTooltip(
            fields=["NAME", "STATE", "risk"],
            aliases=["County:", "State:", "Risk:"],
            sticky=True,
            style="font-family: Arial; font-size: 13px;",
        ),
    ).add_to(m)

    folium.GeoJson(
        {"type": "FeatureCollection", "features": state_features},
        name="State Borders",
        style_function=lambda _: {
            "fillColor": "none", "color": "#333333", "weight": 1.8, "fillOpacity": 0,
        },
    ).add_to(m)

    folium.LayerControl(position="topright").add_to(m)

    # Legend
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%MZ")
    risk_rows = "".join(
        f'<div style="display:flex;align-items:center;margin:4px 0;">'
        f'<div style="width:22px;height:16px;background:{RISK_META[lbl]["fill"]};'
        f'border:1px solid {RISK_META[lbl]["stroke"]};margin-right:8px;"></div>'
        f'<b>{lbl}</b>&nbsp;— {RISK_META[lbl]["label"]}</div>\n'
        for lbl in RISK_ORDER if lbl in active_labels
    )

    no_risk_note = (
        '<span style="font-size:11px;color:#aaa;font-style:italic;">'
        'No active outlook for this region.</span>'
        if not active_labels else ""
    )

    m.get_root().html.add_child(Element(f"""
<div style="position:fixed;bottom:40px;left:20px;z-index:9999;
background:rgba(255,255,255,0.95);border:2px solid #444;border-radius:6px;
padding:12px 16px;font-family:Arial,sans-serif;font-size:13px;
box-shadow:2px 2px 8px rgba(0,0,0,0.3);min-width:210px;">
  <b style="font-size:14px;">⛈ SPC Day {day} Outlook</b><br>
  <span style="font-size:10px;color:#888;">Auto-updated · {now_utc}</span>
  <hr style="margin:6px 0;border-color:#ccc;">
  {risk_rows or no_risk_note}
  <hr style="margin:6px 0;border-color:#ccc;">
  <span style="font-size:10px;color:#888;">Hover any county for risk level.</span>
</div>
"""))

    m.get_root().html.add_child(Element(f"""
<div style="position:fixed;top:10px;left:50%;transform:translateX(-50%);z-index:9999;
background:rgba(20,20,20,0.88);color:white;border-radius:6px;padding:8px 20px;
font-family:Arial,sans-serif;font-size:15px;font-weight:bold;
box-shadow:2px 2px 10px rgba(0,0,0,0.5);text-align:center;pointer-events:none;">
  ⛈ Mid-Atlantic Severe Weather Outlook
  <br><span style="font-size:11px;font-weight:normal;color:#ccc;">
    SPC Day {day} Categorical · {now_utc}
  </span>
</div>
"""))

    return m.get_root().render()
