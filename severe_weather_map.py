"""
Apr 29, 2026 Mid-Atlantic Severe Weather Outlook Map
County-level resolution with SPC-style risk zones
"""

import json
import requests
import folium
from folium import GeoJson, GeoJsonTooltip
import geopandas as gpd
import pandas as pd
from pathlib import Path

# ---------------------------------------------------------------------------
# SPC-style color scheme
# ---------------------------------------------------------------------------
RISK_COLORS = {
    "TSTM":    {"fill": "#c1e9c1", "stroke": "#7bbf7b", "label": "TSTM (Thunder)"},
    "MRGL":    {"fill": "#66c57f", "stroke": "#2e8b57", "label": "Marginal (MRGL)"},
    "NSVR":    {"fill": "#C0DD97", "stroke": "#7aaa3e", "label": "Near-Severe (NSVR)"},
    "SLGT":    {"fill": "#f6f67d", "stroke": "#c8b400", "label": "Slight (SLGT)"},
    "ENH":     {"fill": "#e8a22b", "stroke": "#b87000", "label": "Enhanced (ENH)"},
    "MDT":     {"fill": "#e8001c", "stroke": "#a80014", "label": "Moderate (MDT)"},
    "HIGH":    {"fill": "#ff00ff", "stroke": "#cc00cc", "label": "High"},
    None:      {"fill": "#ffffff", "stroke": "#cccccc", "label": "No Risk"},
}

NSVR_TOOLTIP = (
    "Near-Severe: MMC-aware CAPE discount applied — "
    "kinematics support severe but thermodynamic realization is uncertain."
)

# ---------------------------------------------------------------------------
# Risk assignments — county FIPS codes
# Based on Apr 29 2026 outlook: CAPE axis along Shenandoah/Leesburg corridor,
# DC metro fringe, Carolinas near-severe pocket, TSTM for PA/NJ
# ---------------------------------------------------------------------------

# NSVR — Near-Severe: DC/MD corridor reclassified from ENH
# MMC-aware CAPE discount — kinematics support severe, thermodynamic realization uncertain
NSVR_FIPS = {
    # DC
    "11001",  # District of Columbia
    # Maryland
    "24031",  # Montgomery County MD
    "24033",  # Prince George's County MD
    "24027",  # Howard County MD
    "24005",  # Baltimore County MD
    "24510",  # Baltimore city MD
    # Virginia
    "51013",  # Arlington VA
    "51059",  # Fairfax County VA
    "51600",  # Fairfax city VA
    "51610",  # Falls Church city VA
    "51510",  # Alexandria city VA
    "51107",  # Loudoun County VA (Leesburg)
}

# ENH — Enhanced: inner Shenandoah CAPE axis (thermodynamically cleaner than metro)
ENH_FIPS = {
    # Virginia — Shenandoah corridor
    "51061",  # Fauquier County VA
    "51187",  # Warren County VA
    "51069",  # Frederick County VA
    "51840",  # Winchester city VA
    "51043",  # Clarke County VA
    "51163",  # Rockingham County VA (Shenandoah)
    "51165",  # Rockbridge County VA
    "51171",  # Shenandoah County VA
    "51157",  # Rappahannock County VA
    # Maryland
    "24021",  # Frederick County MD
    "24003",  # Anne Arundel County MD
    "24009",  # Calvert County MD
    "24017",  # Charles County MD
    # West Virginia
    "54027",  # Hampshire County WV
    "54031",  # Hardy County WV
    "54065",  # Morgan County WV
    "54003",  # Berkeley County WV
    "54037",  # Jefferson County WV
}

# SLGT — Slight: broader Shenandoah valley, outer MD, parts of VA
SLGT_FIPS = {
    # Virginia outer ring
    "51015",  # Augusta County VA
    "51025",  # Brunswick County VA
    "51033",  # Caroline County VA
    "51047",  # Culpeper County VA
    "51093",  # Isle of Wight VA
    "51095",  # James City VA
    "51099",  # King George VA
    "51109",  # Louisa VA
    "51113",  # Madison VA
    "51117",  # Mecklenburg VA
    "51119",  # Middlesex VA
    "51121",  # Montgomery VA
    "51125",  # Nelson VA
    "51137",  # Orange VA
    "51139",  # Page VA
    "51145",  # Powhatan VA
    "51147",  # Prince Edward VA
    "51149",  # Prince George VA
    "51153",  # Prince William VA
    "51177",  # Spotsylvania VA
    "51179",  # Stafford VA
    "51183",  # Sussex VA
    "51185",  # Tazewell VA
    "51193",  # Westmoreland VA
    "51199",  # York VA
    "51680",  # Lynchburg city VA
    "51700",  # Newport News city VA
    "51710",  # Norfolk city VA
    "51720",  # Portsmouth city VA
    "51730",  # Richmond city VA
    "51735",  # Poquoson city VA
    "51740",  # Roanoke city VA
    "51760",  # Richmond city VA (dup removed below)
    "51770",  # Roanoke County VA city
    "51790",  # Staunton city VA
    "51820",  # Waynesboro city VA
    "51830",  # Williamsburg VA
    # Maryland outer
    "24001",  # Allegany County MD
    "24011",  # Caroline County MD
    "24013",  # Carroll County MD
    "24015",  # Cecil County MD
    "24019",  # Dorchester County MD
    "24023",  # Garrett County MD
    "24025",  # Harford County MD
    "24027",  # Howard County MD
    "24029",  # Kent County MD
    "24035",  # Queen Anne's County MD
    "24037",  # St. Mary's County MD
    "24039",  # Somerset County MD
    "24041",  # Talbot County MD
    "24043",  # Washington County MD
    "24045",  # Wicomico County MD
    "24047",  # Worcester County MD
    # West Virginia Panhandle / eastern
    "54001",  # Barbour County WV
    "54007",  # Braxton WV
    "54011",  # Cabell WV
    "54015",  # Clay WV
    "54017",  # Doddridge WV
    "54023",  # Grant WV
    "54033",  # Harrison WV
    "54039",  # Kanawha WV
    "54049",  # Marion WV
    "54053",  # Mason WV
    "54055",  # McDowell WV
    "54057",  # Mercer WV
    "54059",  # Mineral WV
    "54061",  # Mingo WV
    "54063",  # Monongalia WV
    "54067",  # Monroe WV
    "54069",  # Nicholas WV
    "54071",  # Ohio WV
    "54073",  # Pendleton WV
    "54075",  # Pleasants WV
    "54077",  # Pocahontas WV
    "54079",  # Preston WV
    "54083",  # Putnam WV
    "54085",  # Raleigh WV
    "54087",  # Randolph WV
    "54089",  # Ritchie WV
    "54091",  # Roane WV
    "54093",  # Summers WV
    "54095",  # Taylor WV
    "54097",  # Tucker WV
    "54099",  # Tyler WV
    "54101",  # Upshur WV
    "54103",  # Wayne WV
    "54105",  # Webster WV
    "54107",  # Wetzel WV
    "54109",  # Wirt WV
    "54111",  # Wood WV
    "54113",  # Wyoming WV
    # Delaware
    "10001",  # Kent County DE
    "10003",  # New Castle County DE
    "10005",  # Sussex County DE
    # North Carolina — Carolinas near-severe pocket
    "37001",  # Alamance NC
    "37003",  # Alexander NC
    "37007",  # Anson NC
    "37025",  # Cabarrus NC
    "37027",  # Caldwell NC
    "37035",  # Catawba NC
    "37037",  # Chatham NC
    "37039",  # Cherokee NC
    "37045",  # Cleveland NC
    "37057",  # Davidson NC
    "37059",  # Davie NC
    "37067",  # Forsyth NC
    "37071",  # Gaston NC
    "37073",  # Gates NC (tidewater)
    "37077",  # Granville NC
    "37081",  # Guilford NC
    "37083",  # Halifax NC
    "37085",  # Harnett NC
    "37097",  # Iredell NC
    "37099",  # Jackson NC
    "37105",  # Lee NC
    "37109",  # Lincoln NC
    "37113",  # Macon NC
    "37115",  # Madison NC
    "37119",  # Mecklenburg NC (Charlotte)
    "37123",  # Montgomery NC
    "37125",  # Moore NC
    "37129",  # New Hanover NC
    "37135",  # Orange NC
    "37137",  # Pamlico NC
    "37151",  # Randolph NC
    "37157",  # Rockingham NC
    "37159",  # Rowan NC
    "37161",  # Rutherford NC
    "37167",  # Stanly NC
    "37169",  # Stokes NC
    "37171",  # Surry NC
    "37173",  # Swain NC
    "37175",  # Transylvania NC
    "37179",  # Union NC
    "37181",  # Vance NC
    "37183",  # Wake NC (Raleigh)
    "37185",  # Warren NC
    "37189",  # Watauga NC
    "37193",  # Wilkes NC
    "37197",  # Yadkin NC
    # South Carolina — Carolinas pocket
    "45001",  # Abbeville SC
    "45003",  # Aiken SC
    "45013",  # Beaufort SC
    "45019",  # Charleston SC
    "45021",  # Cherokee SC
    "45023",  # Chester SC
    "45025",  # Chesterfield SC
    "45027",  # Clarendon SC
    "45029",  # Colleton SC
    "45031",  # Darlington SC
    "45035",  # Dorchester SC
    "45037",  # Edgefield SC
    "45039",  # Fairfield SC
    "45041",  # Florence SC
    "45045",  # Georgetown SC
    "45049",  # Greenwood SC
    "45051",  # Horry SC
    "45053",  # Jasper SC
    "45055",  # Kershaw SC
    "45057",  # Lancaster SC
    "45059",  # Laurens SC
    "45061",  # Lee SC
    "45063",  # Lexington SC
    "45067",  # Marion SC
    "45069",  # Marlboro SC
    "45071",  # Newberry SC
    "45073",  # Oconee SC
    "45075",  # Orangeburg SC
    "45077",  # Pickens SC
    "45079",  # Richland SC (Columbia)
    "45081",  # Saluda SC
    "45083",  # Spartanburg SC
    "45085",  # Sumter SC
    "45087",  # Union SC
    "45089",  # Williamsburg SC
    "45091",  # York SC
}

# MRGL — Marginal: transition zone, PA/NJ fringe
MRGL_FIPS = {
    # Pennsylvania southern tier
    "42001",  # Adams PA
    "42003",  # Allegheny PA
    "42005",  # Armstrong PA
    "42007",  # Beaver PA
    "42011",  # Berks PA
    "42013",  # Blair PA
    "42015",  # Bradford PA
    "42017",  # Bucks PA
    "42019",  # Butler PA
    "42021",  # Cambria PA
    "42025",  # Carbon PA
    "42027",  # Centre PA
    "42029",  # Chester PA
    "42031",  # Clarion PA
    "42033",  # Clearfield PA
    "42035",  # Clinton PA
    "42037",  # Columbia PA
    "42039",  # Crawford PA
    "42041",  # Cumberland PA
    "42043",  # Dauphin PA
    "42045",  # Delaware PA
    "42047",  # Elk PA
    "42049",  # Erie PA
    "42051",  # Fayette PA
    "42053",  # Forest PA
    "42055",  # Franklin PA
    "42057",  # Fulton PA
    "42059",  # Greene PA
    "42061",  # Huntingdon PA
    "42063",  # Indiana PA
    "42065",  # Jefferson PA
    "42067",  # Juniata PA
    "42069",  # Lackawanna PA
    "42071",  # Lancaster PA
    "42073",  # Lawrence PA
    "42075",  # Lebanon PA
    "42077",  # Lehigh PA
    "42079",  # Luzerne PA
    "42081",  # Lycoming PA
    "42083",  # McKean PA
    "42085",  # Mercer PA
    "42087",  # Mifflin PA
    "42089",  # Monroe PA
    "42091",  # Montgomery PA
    "42093",  # Montour PA
    "42095",  # Northampton PA
    "42097",  # Northumberland PA
    "42099",  # Perry PA
    "42101",  # Philadelphia PA
    "42103",  # Pike PA
    "42105",  # Potter PA
    "42107",  # Schuylkill PA
    "42109",  # Snyder PA
    "42111",  # Somerset PA
    "42113",  # Sullivan PA
    "42115",  # Susquehanna PA
    "42117",  # Tioga PA
    "42119",  # Union PA
    "42121",  # Venango PA
    "42123",  # Warren PA
    "42125",  # Washington PA
    "42127",  # Wayne PA
    "42129",  # Westmoreland PA
    "42131",  # Wyoming PA
    "42133",  # York PA
    # New Jersey
    "34001",  # Atlantic NJ
    "34003",  # Bergen NJ
    "34005",  # Burlington NJ
    "34007",  # Camden NJ
    "34009",  # Cape May NJ
    "34011",  # Cumberland NJ
    "34013",  # Essex NJ
    "34015",  # Gloucester NJ
    "34017",  # Hudson NJ
    "34019",  # Hunterdon NJ
    "34021",  # Mercer NJ
    "34023",  # Middlesex NJ
    "34025",  # Monmouth NJ
    "34027",  # Morris NJ
    "34029",  # Ocean NJ
    "34031",  # Passaic NJ
    "34033",  # Salem NJ
    "34035",  # Somerset NJ
    "34037",  # Sussex NJ
    "34039",  # Union NJ
    "34041",  # Warren NJ
    # Georgia — Carolinas fringe south
    "13013",  # Barrow GA
    "13015",  # Bartow GA
    "13047",  # Cherokee GA
    "13057",  # Cherokee GA dupe — Chattooga
    "13059",  # Clarke GA
    "13067",  # Cobb GA
    "13077",  # Coweta GA
    "13089",  # DeKalb GA
    "13097",  # Douglas GA
    "13113",  # Fayette GA
    "13117",  # Forsyth GA
    "13121",  # Fulton GA (Atlanta)
    "13135",  # Gwinnett GA
    "13139",  # Hall GA
    "13143",  # Haralson GA
    "13147",  # Hart GA
    "13149",  # Heard GA
    "13151",  # Henry GA
    "13159",  # Jasper GA
    "13169",  # Jones GA
    "13177",  # Lee GA
    "13179",  # Liberty GA
    "13185",  # Lowndes GA
    "13187",  # Lumpkin GA
    "13195",  # Madison GA
    "13199",  # Meriwether GA
    "13205",  # Monroe GA
    "13211",  # Morgan GA
    "13217",  # Newton GA
    "13223",  # Paulding GA
    "13227",  # Pickens GA
    "13231",  # Pike GA
    "13233",  # Polk GA
    "13247",  # Rockdale GA
    "13255",  # Spalding GA
    "13257",  # Stephens GA
    "13261",  # Sumter GA
    "13281",  # Towns GA
    "13291",  # Union GA
    "13295",  # Walker GA
    "13297",  # Walton GA
    "13299",  # Ware GA
    "13307",  # Webster GA
    "13313",  # White GA
    "13315",  # Whitfield GA
    "13317",  # Wilkes GA
    "13321",  # Worth GA
}

# TSTM — general thunderstorm: rest of PA, NJ, NY southern tier, OH eastern
TSTM_FIPS = {
    # New York — downstate / Hudson Valley / Long Island
    "36001",  # Albany NY
    "36005",  # Bronx NY
    "36007",  # Broome NY
    "36009",  # Cattaraugus NY
    "36011",  # Cayuga NY
    "36013",  # Chautauqua NY
    "36015",  # Chemung NY
    "36017",  # Chenango NY
    "36019",  # Clinton NY
    "36021",  # Columbia NY
    "36023",  # Cortland NY
    "36025",  # Delaware NY
    "36027",  # Dutchess NY
    "36029",  # Erie NY
    "36031",  # Essex NY
    "36033",  # Franklin NY
    "36035",  # Fulton NY
    "36037",  # Genesee NY
    "36039",  # Greene NY
    "36041",  # Hamilton NY
    "36043",  # Herkimer NY
    "36045",  # Jefferson NY
    "36047",  # Kings NY (Brooklyn)
    "36049",  # Lewis NY
    "36051",  # Livingston NY
    "36053",  # Madison NY
    "36055",  # Monroe NY
    "36057",  # Montgomery NY
    "36059",  # Nassau NY
    "36061",  # New York NY (Manhattan)
    "36063",  # Niagara NY
    "36065",  # Oneida NY
    "36067",  # Onondaga NY
    "36069",  # Ontario NY
    "36071",  # Orange NY
    "36073",  # Orleans NY
    "36075",  # Oswego NY
    "36077",  # Otsego NY
    "36079",  # Putnam NY
    "36081",  # Queens NY
    "36083",  # Rensselaer NY
    "36085",  # Richmond NY (Staten Island)
    "36087",  # Rockland NY
    "36089",  # St. Lawrence NY
    "36091",  # Saratoga NY
    "36093",  # Schenectady NY
    "36095",  # Schoharie NY
    "36097",  # Schuyler NY
    "36099",  # Seneca NY
    "36101",  # Steuben NY
    "36103",  # Suffolk NY (Long Island)
    "36105",  # Sullivan NY
    "36107",  # Tioga NY
    "36109",  # Tompkins NY
    "36111",  # Ulster NY
    "36113",  # Warren NY
    "36115",  # Washington NY
    "36117",  # Wayne NY
    "36119",  # Westchester NY
    "36121",  # Wyoming NY
    "36123",  # Yates NY
    # Ohio eastern
    "39009",  # Athens OH
    "39019",  # Carroll OH
    "39029",  # Columbiana OH
    "39031",  # Coshocton OH
    "39039",  # Cuyahoga OH (Cleveland)
    "39051",  # Geauga OH
    "39055",  # Guernsey OH
    "39059",  # Hancock OH
    "39067",  # Harrison OH
    "39073",  # Hocking OH
    "39079",  # Jackson OH
    "39081",  # Jefferson OH
    "39083",  # Knox OH
    "39087",  # Lawrence OH
    "39089",  # Licking OH
    "39091",  # Logan OH
    "39099",  # Mahoning OH
    "39101",  # Marion OH
    "39105",  # Meigs OH
    "39111",  # Monroe OH
    "39115",  # Morgan OH
    "39119",  # Muskingum OH
    "39121",  # Noble OH
    "39127",  # Perry OH
    "39131",  # Pike OH
    "39133",  # Portage OH
    "39135",  # Preble OH
    "39139",  # Richland OH
    "39141",  # Ross OH
    "39151",  # Stark OH
    "39155",  # Trumbull OH
    "39157",  # Tuscarawas OH
    "39159",  # Union OH
    "39163",  # Vinton OH
    "39165",  # Warren OH
    "39167",  # Washington OH
    "39169",  # Wayne OH
    "39175",  # Wood OH
    "39183",  # Delaware OH
    "39035",  # Cuyahoga duplicate check — keep
    # Tennessee — fringe
    "47001",  # Anderson TN
    "47009",  # Blount TN
    "47011",  # Bradley TN
    "47013",  # Campbell TN
    "47019",  # Carter TN
    "47025",  # Claiborne TN
    "47029",  # Cocke TN
    "47035",  # Cumberland TN
    "47037",  # Davidson TN (Nashville area — western edge)
    "47051",  # Franklin TN
    "47057",  # Grainger TN
    "47059",  # Greene TN
    "47063",  # Hamblen TN
    "47065",  # Hamilton TN (Chattanooga)
    "47067",  # Hancock TN
    "47073",  # Hawkins TN
    "47077",  # Henderson TN
    "47089",  # Jefferson TN
    "47091",  # Johnson TN
    "47093",  # Knox TN (Knoxville)
    "47105",  # Loudon TN
    "47107",  # McMinn TN
    "47111",  # Meigs TN
    "47121",  # Meigs TN — Monroe TN
    "47123",  # Montgomery TN
    "47129",  # Morgan TN
    "47141",  # Pickett TN
    "47143",  # Polk TN
    "47145",  # Putnam TN
    "47151",  # Robertson TN
    "47153",  # Rutherford TN
    "47155",  # Scott TN
    "47159",  # Sequatchie TN
    "47163",  # Sevier TN
    "47165",  # Shelby TN
    "47167",  # Smith TN
    "47171",  # Sullivan TN
    "47173",  # Sumner TN
    "47179",  # Unicoi TN
    "47181",  # Union TN
    "47187",  # Washington TN
    "47189",  # Wayne TN
    "47199",  # Wilson TN
}


def assign_risk(fips):
    if fips in NSVR_FIPS:
        return "NSVR"
    if fips in ENH_FIPS:
        return "ENH"
    if fips in SLGT_FIPS:
        return "SLGT"
    if fips in MRGL_FIPS:
        return "MRGL"
    if fips in TSTM_FIPS:
        return "TSTM"
    return None


def style_function(feature):
    risk = feature["properties"].get("risk")
    colors = RISK_COLORS.get(risk, RISK_COLORS[None])
    if risk is None:
        return {
            "fillColor": colors["fill"],
            "color": colors["stroke"],
            "weight": 0.3,
            "fillOpacity": 0.0,
        }
    return {
        "fillColor": colors["fill"],
        "color": colors["stroke"],
        "weight": 0.8,
        "fillOpacity": 0.65,
    }


def highlight_function(feature):
    return {"weight": 2, "color": "#333333", "fillOpacity": 0.85}


def build_map():
    print("Fetching US county GeoJSON from Census Bureau...")
    # Use Census Bureau cartographic boundary file (20m resolution, fast download)
    url = "https://raw.githubusercontent.com/plotly/datasets/master/geojson-counties-fips.json"

    cache_path = Path("counties.geojson")
    if cache_path.exists():
        print("Using cached county GeoJSON.")
        with open(cache_path) as f:
            counties_geojson = json.load(f)
    else:
        resp = requests.get(url, timeout=60)
        resp.raise_for_status()
        counties_geojson = resp.json()
        with open(cache_path, "w") as f:
            json.dump(counties_geojson, f)
        print("Cached county GeoJSON.")

    # Filter to Mid-Atlantic + SE states of interest
    target_states = {
        "11",  # DC
        "24",  # MD
        "51",  # VA
        "54",  # WV
        "10",  # DE
        "34",  # NJ
        "42",  # PA
        "36",  # NY
        "37",  # NC
        "45",  # SC
        "13",  # GA
        "47",  # TN
        "39",  # OH
    }

    filtered_features = [
        f for f in counties_geojson["features"]
        if f["id"][:2] in target_states
    ]

    # Assign risk levels
    for f in filtered_features:
        risk = assign_risk(f["id"])
        f["properties"]["risk"] = risk
        f["properties"]["fips"] = f["id"]
        f["properties"]["note"] = NSVR_TOOLTIP if risk == "NSVR" else ""

    filtered_geojson = {
        "type": "FeatureCollection",
        "features": filtered_features,
    }

    print(f"Working with {len(filtered_features)} counties.")

    # Center on the DC/Shenandoah region
    m = folium.Map(
        location=[38.9, -77.5],
        zoom_start=6,
        tiles=None,
    )

    # Base tile layers
    folium.TileLayer(
        tiles="CartoDB positron",
        name="Light (CartoDB)",
        control=True,
    ).add_to(m)
    folium.TileLayer(
        tiles="CartoDB dark_matter",
        name="Dark (CartoDB)",
        control=True,
    ).add_to(m)

    # County risk layer
    geo_layer = GeoJson(
        filtered_geojson,
        name="Severe Weather Risk",
        style_function=style_function,
        highlight_function=highlight_function,
        tooltip=GeoJsonTooltip(
            fields=["NAME", "STATE", "risk", "note"],
            aliases=["County:", "State FIPS:", "Risk:", "Note:"],
            localize=True,
            sticky=True,
            labels=True,
            style="font-family: Arial; font-size: 13px; max-width: 280px;",
        ),
    ).add_to(m)

    # State borders overlay (thicker lines)
    state_url = "https://raw.githubusercontent.com/PublicaMundi/MappingAPI/master/data/geojson/us-states.json"
    state_cache = Path("states.geojson")
    if state_cache.exists():
        with open(state_cache) as f:
            states_geojson = json.load(f)
    else:
        resp = requests.get(state_url, timeout=30)
        resp.raise_for_status()
        states_geojson = resp.json()
        with open(state_cache, "w") as f:
            json.dump(states_geojson, f)

    target_state_names = {
        "District of Columbia", "Maryland", "Virginia", "West Virginia",
        "Delaware", "New Jersey", "Pennsylvania", "New York",
        "North Carolina", "South Carolina", "Georgia", "Tennessee", "Ohio"
    }
    state_features = [
        f for f in states_geojson["features"]
        if f["properties"].get("name") in target_state_names
    ]
    folium.GeoJson(
        {"type": "FeatureCollection", "features": state_features},
        name="State Borders",
        style_function=lambda _: {
            "fillColor": "none",
            "color": "#333333",
            "weight": 1.8,
            "fillOpacity": 0,
        },
        highlight_function=lambda _: {"weight": 2.5, "color": "#111111"},
    ).add_to(m)

    # ---------------------------------------------------------------------------
    # Legend
    # ---------------------------------------------------------------------------
    legend_html = """
<div id="spc-legend" style="
    position: fixed;
    bottom: 40px;
    left: 20px;
    z-index: 9999;
    background: rgba(255,255,255,0.95);
    border: 2px solid #444;
    border-radius: 6px;
    padding: 12px 16px;
    font-family: Arial, sans-serif;
    font-size: 13px;
    box-shadow: 2px 2px 8px rgba(0,0,0,0.3);
    min-width: 210px;
">
  <b style="font-size:14px;">⛈ Apr 29, 2026 Outlook</b><br>
  <span style="font-size:11px;color:#666;">SPC-Style Categorical Risk</span>
  <hr style="margin:6px 0; border-color:#ccc;">
  <div style="display:flex;align-items:center;margin:4px 0;">
    <div style="width:22px;height:16px;background:#e8001c;border:1px solid #a80014;margin-right:8px;"></div>
    <b>MDT</b>&nbsp;— Moderate
  </div>
  <div style="display:flex;align-items:center;margin:4px 0;">
    <div style="width:22px;height:16px;background:#e8a22b;border:1px solid #b87000;margin-right:8px;"></div>
    <b>ENH</b>&nbsp;— Enhanced ★ Shenandoah axis
  </div>
  <div style="display:flex;align-items:center;margin:4px 0;">
    <div style="width:22px;height:16px;background:#C0DD97;border:1px solid #7aaa3e;margin-right:8px;"></div>
    <b>NSVR</b>&nbsp;— Near-Severe <span style="font-size:10px;color:#666;">(MMC)</span>
  </div>
  <div style="display:flex;align-items:center;margin:4px 0;">
    <div style="width:22px;height:16px;background:#f6f67d;border:1px solid #c8b400;margin-right:8px;"></div>
    <b>SLGT</b>&nbsp;— Slight
  </div>
  <div style="display:flex;align-items:center;margin:4px 0;">
    <div style="width:22px;height:16px;background:#66c57f;border:1px solid #2e8b57;margin-right:8px;"></div>
    <b>MRGL</b>&nbsp;— Marginal
  </div>
  <div style="display:flex;align-items:center;margin:4px 0;">
    <div style="width:22px;height:16px;background:#c1e9c1;border:1px solid #7bbf7b;margin-right:8px;"></div>
    <b>TSTM</b>&nbsp;— General Thunder
  </div>
  <hr style="margin:6px 0; border-color:#ccc;">
  <span style="font-size:10px;color:#888;">
    Hover county for details.<br>
    ENH: Shenandoah/Leesburg CAPE corridor<br>
    NSVR: DC/MD metro — MMC CAPE discount<br>
    &nbsp;&nbsp;&nbsp;&nbsp;kinematics ✓ | thermodynamics uncertain<br>
    SLGT: Carolinas near-severe pocket
  </span>
</div>
"""
    m.get_root().html.add_child(folium.Element(legend_html))

    # ---------------------------------------------------------------------------
    # Title bar
    # ---------------------------------------------------------------------------
    title_html = """
<div id="map-title" style="
    position: fixed;
    top: 10px;
    left: 50%;
    transform: translateX(-50%);
    z-index: 9999;
    background: rgba(20,20,20,0.88);
    color: white;
    border-radius: 6px;
    padding: 8px 20px;
    font-family: Arial, sans-serif;
    font-size: 15px;
    font-weight: bold;
    letter-spacing: 0.5px;
    box-shadow: 2px 2px 10px rgba(0,0,0,0.5);
    text-align: center;
    pointer-events: none;
">
    ⛈ Mid-Atlantic Severe Weather Outlook &nbsp;|&nbsp; Wednesday, April 29, 2026
    <br><span style="font-size:11px;font-weight:normal;color:#ccc;">
    ENH: Shenandoah/Leesburg CAPE axis &bull; NSVR: DC/MD metro (MMC discount) &bull; SLGT: Carolinas
    </span>
</div>
"""
    m.get_root().html.add_child(folium.Element(title_html))

    # ---------------------------------------------------------------------------
    # Key city markers
    # ---------------------------------------------------------------------------
    cities = [
        (38.9072, -77.0369,  "Washington DC",    "NSVR"),
        (39.0458, -76.6413,  "Baltimore, MD",    "NSVR"),
        (39.0176, -77.0157,  "Silver Spring, MD","NSVR"),
        (39.1157, -77.5636,  "Leesburg, VA",     "ENH ★ CAPE"),
        (38.8951, -78.1753,  "Front Royal, VA",  "ENH Shenandoah"),
        (38.7318, -78.8686,  "Harrisonburg, VA", "ENH Shenandoah"),
        (39.1801, -78.1633,  "Winchester, VA",   "ENH"),
        (38.6270, -77.3308,  "Manassas, VA",     "NSVR"),
        (38.3032, -77.4605,  "Fredericksburg,VA","SLGT"),
        (37.5407, -77.4360,  "Richmond, VA",     "SLGT"),
        (35.2271, -80.8431,  "Charlotte, NC",    "SLGT"),
        (35.7796, -78.6382,  "Raleigh, NC",      "SLGT"),
        (39.9526, -75.1652,  "Philadelphia, PA", "MRGL"),
        (40.7128, -74.0060,  "New York City",    "TSTM"),
    ]

    for lat, lon, name, risk in cities:
        color_map = {
            "NSVR": "#7aaa3e",
            "ENH": "orange", "ENH ★ CAPE": "darkred",
            "ENH Shenandoah": "orange",
            "SLGT": "beige", "MRGL": "green", "TSTM": "lightgreen",
        }
        dot_color = color_map.get(risk, "gray")
        folium.CircleMarker(
            location=[lat, lon],
            radius=5,
            color="#222",
            weight=1,
            fill=True,
            fill_color=dot_color,
            fill_opacity=0.9,
            tooltip=f"<b>{name}</b><br>Risk: {risk}",
        ).add_to(m)
        folium.Marker(
            location=[lat, lon],
            icon=folium.DivIcon(
                html=f'<div style="font-size:10px;font-weight:bold;color:#111;'
                     f'text-shadow:1px 1px 2px white,-1px -1px 2px white;'
                     f'white-space:nowrap;">{name}</div>',
                icon_size=(120, 20),
                icon_anchor=(0, 0),
            ),
        ).add_to(m)

    folium.LayerControl(position="topright").add_to(m)

    out_path = Path("severe_weather_apr29_2026.html")
    m.save(str(out_path))
    print(f"\nMap saved to: {out_path.resolve()}")
    return out_path


if __name__ == "__main__":
    build_map()
