"""TrustWeather AI - Streamlit Operations Dashboard.
Run with: streamlit run trustweather/dashboard/app.py
"""
import json
import hashlib
import io
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

# ---------------------------------------------------------------------------
# Try importing Streamlit; if unavailable (sandbox), emit a clear startup guide
# ---------------------------------------------------------------------------
try:
    import streamlit as st
    HAS_STREAMLIT = True
except ImportError:
    HAS_STREAMLIT = False

# Always import platform modules regardless of Streamlit availability
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

try:
    import pyarrow
    HAS_PYARROW = True
except ImportError:
    HAS_PYARROW = False

from trustweather.config import settings
from trustweather.ingestion.open_meteo import OpenMeteoConnector
from trustweather.ingestion.nasa_eonet import NASAEonetConnector
from trustweather.ingestion.imd_alerts import IMDAlertsConnector
from trustweather.ingestion.replay_connector import ReplayConnector
from trustweather.ingestion.gdelt_reliefweb import ReliefWebConnector
from trustweather.intelligence.intelligence_engine import DisasterIntelligenceEngine
from trustweather.intelligence.text_classifier import DisasterTextClassifier
from trustweather.intelligence.weather_claim_checker import (
    WEATHER_METRICS,
    compare_weather_claim,
)
from trustweather.fusion.fusion_engine import MultimodalFusionEngine
from trustweather.trust.context_checker import ContextConsistencyChecker
from trustweather.trust.video_detector import VideoDeepfakeDetector
from trustweather.dashboard.safe_render import escape_html, safe_https_url
from trustweather.persistence.supabase_reports import (
    SupabaseReportStore,
    SupabaseRequestError,
    SupabaseUnavailableError,
)
from trustweather.api.routes_reports import (
    ModerationUpdate,
    ReportSubmission,
    list_reports_for_moderation,
    moderate_report as moderate_report_api,
)
from fastapi import HTTPException

if not HAS_STREAMLIT:
    print("Streamlit is not installed. Install with: pip install streamlit plotly folium")
    print("Then run: streamlit run trustweather/dashboard/app.py")
    sys.exit(0)

try:
    import plotly.graph_objects as go
    import plotly.express as px
    HAS_PLOTLY = True
except ImportError:
    HAS_PLOTLY = False

try:
    import folium
    from streamlit_folium import st_folium
    HAS_FOLIUM = True
except ImportError:
    HAS_FOLIUM = False

# ─── Page Configuration ─────────────────────────────────────────────────────
st.set_page_config(
    page_title="TrustWeather AI — Emergency Operations",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ─── Custom CSS ─────────────────────────────────────────────────────────────
st.markdown("""
<style>
:root {
    --canvas: #081522;
    --panel: #102235;
    --panel-raised: #142a40;
    --line: rgba(165, 194, 215, 0.16);
    --ink: #edf5fb;
    --muted: #9ab0c2;
    --teal: #57ddc5;
    --blue: #79baff;
    --amber: #f5c46e;
    --red: #ff8290;
}
.stApp {
    color: var(--ink);
    font-family: Inter, "Segoe UI", sans-serif;
    background:
        radial-gradient(ellipse at 82% -10%, rgba(32, 125, 143, .20), transparent 42%),
        radial-gradient(ellipse at 0% 40%, rgba(48, 91, 137, .13), transparent 36%),
        var(--canvas);
}
[data-testid="stHeader"] { background: rgba(8, 21, 34, .72); }
[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #0b1c2b 0%, #0a1725 100%);
    border-right: 1px solid var(--line);
}
[data-testid="stSidebarContent"] { padding-top: 1.2rem; }
.block-container { max-width: 1500px; padding-top: 3rem; padding-bottom: 3rem; }
h1, h2, h3 { color: var(--ink); letter-spacing: -.025em; }
h2 { font-size: 1.8rem !important; }
p, li, label { color: #d3e1ec; }
[data-testid="stCaptionContainer"], [data-testid="stMarkdownContainer"] small { color: var(--muted); }
div[data-testid="stMetric"] {
    min-height: 122px;
    padding: 18px 20px;
    border: 1px solid var(--line);
    border-radius: 18px;
    background: linear-gradient(145deg, rgba(20, 42, 64, .96), rgba(13, 31, 48, .96));
    box-shadow: 0 12px 28px rgba(0, 0, 0, .13);
}
[data-testid="stMetricLabel"] { color: var(--muted); font-size: .82rem; }
[data-testid="stMetricValue"] { color: var(--ink); font-weight: 700; }
[data-testid="stMetricDelta"] { font-size: .78rem; }
.stButton > button, [data-testid="stLinkButton"] a {
    border: 1px solid rgba(87, 221, 197, .38);
    border-radius: 12px;
    color: var(--ink);
    background: rgba(20, 42, 64, .8);
    transition: transform .15s ease, border-color .15s ease, background .15s ease;
}
.stButton > button:hover, [data-testid="stLinkButton"] a:hover {
    border-color: var(--teal);
    color: white;
    background: rgba(31, 77, 91, .86);
    transform: translateY(-1px);
}
.stButton > button[kind="primary"] {
    color: #06221f;
    border-color: transparent;
    background: linear-gradient(100deg, #68e4ce, #8de3c0);
    font-weight: 700;
}
[data-testid="stTextInput"] input, [data-testid="stNumberInput"] input,
[data-testid="stTextArea"] textarea, [data-testid="stSelectbox"] [role="combobox"] {
    border: 1px solid var(--line);
    border-radius: 11px;
    background: rgba(11, 28, 43, .9);
}
[data-testid="stExpander"], [data-testid="stFileUploader"],
[data-testid="stDataFrame"], [data-testid="stTable"] {
    border: 1px solid var(--line);
    border-radius: 15px;
    background: rgba(16, 34, 53, .7);
}
[data-testid="stAlert"] { border-radius: 14px; }
[data-testid="stSlider"] [role="slider"] { accent-color: var(--teal); }
[data-testid="stSidebar"] [data-testid="stRadio"] label {
    margin: .12rem 0;
    padding: .45rem .6rem;
    border-radius: 11px;
    transition: background .15s ease;
}
[data-testid="stSidebar"] [data-testid="stRadio"] label:hover {
    background: rgba(87, 221, 197, .09);
}
[data-testid="stSidebar"] [data-testid="stRadio"] label:has(input:checked) {
    background: rgba(87, 221, 197, .12);
}
hr { border-color: var(--line); }
.top-ribbon {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 1rem;
    margin: .25rem 0 1.5rem;
    padding: 1rem 1.25rem;
    border: 1px solid var(--line);
    border-radius: 18px;
    background: linear-gradient(110deg, rgba(18, 45, 65, .96), rgba(13, 33, 50, .72));
    box-shadow: 0 16px 40px rgba(0, 0, 0, .14);
}
.brand-kicker { color: var(--teal); font-size: .68rem; font-weight: 800; letter-spacing: .16em; }
.brand-title { margin-top: .2rem; color: var(--ink); font-size: 1.18rem; font-weight: 750; }
.mode-pill {
    padding: .42rem .72rem;
    border: 1px solid rgba(245, 196, 110, .35);
    border-radius: 999px;
    color: var(--amber);
    background: rgba(245, 196, 110, .08);
    font-size: .72rem;
    font-weight: 750;
    letter-spacing: .07em;
    white-space: nowrap;
}
.mode-pill.live { border-color: rgba(87, 221, 197, .34); color: var(--teal); background: rgba(87, 221, 197, .08); }
.threat-critical { background: linear-gradient(110deg, rgba(111, 40, 54, .74), rgba(42, 27, 43, .8)); border: 1px solid rgba(255, 130, 144, .45); border-left: 5px solid var(--red); padding: 16px 18px; border-radius: 15px; color: var(--ink); margin: 8px 0; }
.threat-high { background: linear-gradient(110deg, rgba(112, 69, 35, .58), rgba(42, 35, 38, .8)); border: 1px solid rgba(245, 196, 110, .38); border-left: 5px solid var(--amber); padding: 16px 18px; border-radius: 15px; color: var(--ink); margin: 8px 0; }
.threat-medium { background: linear-gradient(110deg, rgba(108, 91, 37, .45), rgba(33, 39, 43, .8)); border: 1px solid rgba(245, 196, 110, .28); border-left: 5px solid var(--amber); padding: 16px 18px; border-radius: 15px; color: var(--ink); margin: 8px 0; }
.threat-low { background: linear-gradient(110deg, rgba(31, 98, 79, .42), rgba(20, 43, 45, .8)); border: 1px solid rgba(87, 221, 197, .3); border-left: 5px solid var(--teal); padding: 16px 18px; border-radius: 15px; color: var(--ink); margin: 8px 0; }
.rumor-card { background: linear-gradient(135deg, rgba(79, 35, 49, .85), rgba(25, 34, 49, .95)); border: 1px solid rgba(255, 130, 144, .48); border-radius: 16px; padding: 18px; color: var(--ink); margin: 8px 0; }
.verified-card { background: linear-gradient(135deg, rgba(20, 73, 69, .65), rgba(19, 43, 53, .95)); border: 1px solid rgba(87, 221, 197, .4); border-radius: 16px; padding: 18px; color: var(--ink); margin: 8px 0; }
.quarantine-banner { background: linear-gradient(100deg, rgba(108, 37, 52, .9), rgba(48, 28, 42, .95)); border: 1px solid rgba(255, 130, 144, .5); border-radius: 15px; padding: 16px; color: var(--ink); font-weight: 650; text-align: left; }
.sidebar-header { font-size: 22px; font-weight: 800; color: var(--teal); }
@media (max-width: 700px) {
    .block-container { padding: 2.8rem 1rem 2rem; }
    .top-ribbon { align-items: flex-start; flex-direction: column; }
    div[data-testid="stMetric"] { min-height: 104px; padding: 14px; }
    h2 { font-size: 1.5rem !important; }
}
</style>
""", unsafe_allow_html=True)

# ─── Sidebar ─────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown('<div class="sidebar-header">🛡️ TrustWeather AI</div>', unsafe_allow_html=True)
    st.caption("National Disaster Intelligence Platform")
    st.divider()

    page = st.radio("Navigation", [
        "🏠 Emergency Status",
        "🗺️ Incident Map",
        "🌧️ Weather Telemetry",
        "📢 Rumor → Reality",
        "👥 Citizen Reports",
        "📰 News & Media Analysis",
        "🔔 Notifications",
        "⚙️ Configuration",
    ])

    st.divider()
    st.caption(f"**Target City:** {settings.TARGET_CITY_NAME}")
    st.caption(f"**Coordinates:** {settings.TARGET_LATITUDE}°N, {settings.TARGET_LONGITUDE}°E")

    force_cyclone = st.toggle("🌀 Cyclone Scenario Mode", value=False,
                               help="Enable to simulate the Cyclone Hyderabad benchmark")
    refresh_data = st.button("↻ Refresh data", use_container_width=True)

    st.divider()
    st.markdown("**Fusion Weights**")
    w_weather = st.slider("Weather", 0.0, 1.0, settings.WEIGHT_FUSION_WEATHER, 0.05)
    w_citizen = st.slider("Citizen", 0.0, 1.0, settings.WEIGHT_FUSION_CITIZEN, 0.05)
    w_social  = st.slider("Social",  0.0, 1.0, settings.WEIGHT_FUSION_SOCIAL,  0.05)
    w_rep     = st.slider("Reputation", 0.0, 1.0, settings.WEIGHT_FUSION_REPUTATION, 0.05)
    w_geo     = st.slider("Geography", 0.0, 1.0, settings.WEIGHT_FUSION_GEOGRAPHY, 0.05)

# ─── Data Fetching ───────────────────────────────────────────────────────────
@st.cache_data(ttl=60)
def fetch_all_data(cyclone_mode: bool, fusion_weights: tuple):
    weather_conn = OpenMeteoConnector()
    weather = weather_conn.fetch(
        latitude=settings.TARGET_LATITUDE,
        longitude=settings.TARGET_LONGITUDE,
        force_cyclone_scenario=cyclone_mode,
    )

    replay = ReplayConnector()
    feed = replay.fetch(limit=100, include_demo=cyclone_mode)
    reports = feed.get("reports", [])

    intel_engine = DisasterIntelligenceEngine()
    intel_results = intel_engine.process_raw_reports(reports, weather_telemetry=weather)

    fusion_engine = MultimodalFusionEngine(
        weight_weather=fusion_weights[0],
        weight_citizen=fusion_weights[1],
        weight_social=fusion_weights[2],
        weight_reputation=fusion_weights[3],
        weight_geo=fusion_weights[4],
    )
    full_feed = fusion_engine.synthesize_emergency_feed(
        intelligence_results=intel_results,
        weather_telemetry=weather,
        emergency_broadcasts=[],
    )

    eonet_data = NASAEonetConnector().fetch(limit=50)
    news_data = ReliefWebConnector().fetch(query=f"{settings.TARGET_CITY_NAME} Telangana", limit=20)
    imd_data = IMDAlertsConnector().fetch()
    source_items = [{
        "id": "weather-current",
        "title": f"Current weather observation — {settings.TARGET_CITY_NAME}",
        "event_type": "weather",
        "evidence_type": "weather_observation",
        "source": weather.get("source"),
        "source_url": weather.get("source_url"),
        "location": weather.get("location"),
        "published_at": None,
        "observed_at": weather.get("observed_at"),
        "retrieved_at": weather.get("retrieved_at"),
        "status": weather.get("status", "unavailable"),
        "availability": weather.get("availability", "unavailable"),
        "is_simulated": bool(weather.get("is_simulated")),
        "is_stale": bool(weather.get("is_stale")),
        "verification_status": "unverified",
        "data": weather.get("current", {}),
        "error": weather.get("error") or weather.get("last_error"),
    }]
    source_items.extend(NASAEonetConnector.filter_nearby(eonet_data.get("events", [])))
    source_items.extend(news_data.get("reports", []))
    source_items.extend(imd_data.get("alerts", []))
    source_items.extend(reports)
    return weather, intel_results, full_feed, reports, source_items, [weather, eonet_data, news_data, imd_data]

if refresh_data:
    fetch_all_data.clear()
    st.rerun()

raw_fusion_weights = (w_weather, w_citizen, w_social, w_rep, w_geo)
if sum(raw_fusion_weights) <= 0:
    st.sidebar.error("At least one fusion weight must be greater than zero.")
    raw_fusion_weights = (
        settings.WEIGHT_FUSION_WEATHER,
        settings.WEIGHT_FUSION_CITIZEN,
        settings.WEIGHT_FUSION_SOCIAL,
        settings.WEIGHT_FUSION_REPUTATION,
        settings.WEIGHT_FUSION_GEOGRAPHY,
    )

weather_data, intel_results, full_feed, raw_reports, source_items, source_health = fetch_all_data(
    force_cyclone, raw_fusion_weights
)

if weather_data.get("is_simulated"):
    mode_class, mode_label = "simulation", "SIMULATION — NOT LIVE"
elif weather_data.get("status") == "unavailable":
    mode_class, mode_label = "simulation", "WEATHER SOURCE UNAVAILABLE"
elif weather_data.get("status") in {"cached", "stale"}:
    mode_class, mode_label = "simulation", f'{weather_data.get("status", "cached").upper()} WEATHER DATA'
else:
    mode_class, mode_label = "live", "LIVE SOURCE RESPONSE"
st.markdown(
    f'<div class="top-ribbon"><div><div class="brand-kicker">TRUSTWEATHER / OPERATIONS CENTER</div>'
    f'<div class="brand-title">Disaster information · {escape_html(settings.TARGET_CITY_NAME)}</div></div>'
    f'<div class="mode-pill {mode_class}">{mode_label}</div></div>',
    unsafe_allow_html=True,
)

with st.expander("Filter updates", expanded=False):
    filter_cols = st.columns(5)
    time_filter = filter_cols[0].selectbox(
        "Time",
        ["Any time", "Last hour", "Last 24 hours", "Last 7 days"],
        index=0,
    )
    location_filter = filter_cols[1].text_input("Location", value="")
    event_options = ["All"] + sorted({str(item.get("event_type") or "unknown") for item in source_items})
    event_filter = filter_cols[2].selectbox("Event type", event_options)
    source_options = ["All"] + sorted({str(item.get("source") or "Unknown") for item in source_items})
    source_filter = filter_cols[3].selectbox("Source", source_options)
    verification_options = ["All"] + sorted({
        str(item.get("verification_status") or "unverified") for item in source_items
    })
    verification_filter = filter_cols[4].selectbox("Verification", verification_options)

time_cutoffs = {
    "Last hour": timedelta(hours=1),
    "Last 24 hours": timedelta(hours=24),
    "Last 7 days": timedelta(days=7),
}
cutoff = datetime.now(timezone.utc) - time_cutoffs[time_filter] if time_filter in time_cutoffs else None
filtered_source_items = []
for item in source_items:
    if location_filter:
        location = item.get("location") or {}
        location_text = " ".join(
            str(value) for value in (
                item.get("locality"),
                location.get("name") if isinstance(location, dict) else None,
                location.get("target_region") if isinstance(location, dict) else None,
                item.get("title"),
            ) if value
        )
        if location_filter.casefold() not in location_text.casefold():
            continue
    if event_filter != "All" and str(item.get("event_type") or "unknown") != event_filter:
        continue
    if source_filter != "All" and str(item.get("source") or "Unknown") != source_filter:
        continue
    if verification_filter != "All" and str(item.get("verification_status") or "unverified") != verification_filter:
        continue
    if cutoff:
        item_time = item.get("published_at") or item.get("observed_at") or item.get("retrieved_at")
        try:
            parsed_time = datetime.fromisoformat(str(item_time).replace("Z", "+00:00"))
            if parsed_time.tzinfo is None:
                parsed_time = parsed_time.replace(tzinfo=timezone.utc)
            if parsed_time < cutoff:
                continue
        except (TypeError, ValueError):
            continue
    filtered_source_items.append(item)

def build_alerts(feed):
    alerts = []
    for incident in feed.get("physical_incidents", []):
        threat_level = incident.get("threat_level", "")
        threat_level = getattr(threat_level, "value", threat_level)
        if threat_level not in {"Critical", "High"}:
            continue
        fingerprint = "|".join((
            "incident",
            str(incident.get("incident_id", "")),
            str(incident.get("event_type", "")),
            str(incident.get("locality", "")),
            str(incident.get("threat_level", "")),
        ))
        alerts.append({
            "id": hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()[:16],
            "title": f'{threat_level} {incident.get("event_type", "incident")} alert',
            "details": (
                f'{incident.get("locality", "Unknown location")} — '
                f'{incident.get("confidence_pct", 0):.1f}% confidence'
            ),
            "kind": "Physical incident",
        })

    for threat in feed.get("information_threats", []):
        fingerprint = "|".join((
            "information-threat",
            str(threat.get("claim_text", "")),
            str(threat.get("claimed_authority", "")),
        ))
        alerts.append({
            "id": hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()[:16],
            "title": "Emergency message quarantined",
            "details": str(threat.get("claim_text", "Unverified emergency message")),
            "kind": "Information threat",
        })
    return alerts

notification_history = st.session_state.setdefault("notification_history", {})
new_alerts = []
for alert in build_alerts(full_feed):
    if alert["id"] not in notification_history:
        notification_history[alert["id"]] = {
            **alert,
            "created_at": full_feed.get("timestamp", ""),
            "read": False,
        }
        new_alerts.append(alert)
    else:
        notification_history[alert["id"]].update(alert)
for alert in new_alerts:
    st.toast(alert["title"], icon="🚨")

@st.cache_data(ttl=300)
def fetch_news_reports():
    return ReliefWebConnector().fetch(query=f"{settings.TARGET_CITY_NAME} Telangana", limit=10)

@st.cache_resource
def get_text_classifier():
    return DisasterTextClassifier()

@st.cache_resource
def get_video_detector():
    return VideoDeepfakeDetector()

@st.cache_data
def get_video_model_evaluation():
    evaluation_path = settings.MODELS_WEIGHTS_DIR / "deepfake_eval.json"
    if not evaluation_path.exists():
        return {}
    with open(evaluation_path, "r", encoding="utf-8") as evaluation_file:
        return json.load(evaluation_file)

# ─── PAGE: Emergency Status ───────────────────────────────────────────────────
if "Emergency Status" in page:
    st.markdown(f"## 🛡️ Emergency Information — {escape_html(settings.TARGET_CITY_NAME)}")
    if force_cyclone:
        st.error("SIMULATION ACTIVE — synthetic reports/weather are shown for demonstration only.")

    # KPI Bar
    col1, col2, col3, col4 = st.columns(4)
    phys_inc = full_feed["physical_incidents"]
    info_threats = full_feed["information_threats"]
    rumor_cards = full_feed["rumor_reality_cards"]
    total_reports = intel_results.get("total_raw_reports", 0)

    with col1:
        st.metric("Incident clusters", len(phys_inc), delta="Unverified reports")
    with col2:
        st.metric("Info Threats", len(info_threats), delta="QUARANTINED")
    with col3:
        st.metric("Citizen Reports", total_reports)
    with col4:
        firewall_q = full_feed["firewall_statistics"]["quarantined_count"]
        st.metric("Firewall Blocks", firewall_q, delta="HELD")

    st.divider()

    st.subheader("Source availability")
    for source_result in source_health:
        source_name = source_result.get("source", "Unknown source")
        source_status = source_result.get("status", "unavailable")
        source_time = source_result.get("retrieved_at") or "retrieval time unavailable"
        detail = source_result.get("error") or source_result.get("last_error") or source_result.get("message")
        st.text(f"{source_name} · {source_status} · Retrieved: {source_time}")
        if detail:
            st.text(str(detail))
        source_url = source_result.get("source_url")
        source_url = safe_https_url(source_url)
        if source_url:
            st.link_button(f"Open {source_name} source", source_url, key=f"source_{source_name}")

    st.subheader("Updates")
    if not filtered_source_items:
        st.info("No source items match the selected filters. Unavailable sources are shown above.")
    for item in filtered_source_items[:50]:
        title = item.get("title") or "Untitled source item"
        with st.expander(str(title)):
            st.text(f"Evidence type: {item.get('evidence_type', 'unknown')}")
            st.text(f"Source: {item.get('source', 'Unknown')}")
            st.text(f"Status: {item.get('status', 'unknown')} · Verification: {item.get('verification_status', 'unverified')}")
            item_location = item.get("location") or {}
            st.text(f"Location: {item.get('locality') or (item_location.get('name') if isinstance(item_location, dict) else None) or 'Not supplied'}")
            if item.get("distance_from_target_km") is not None:
                st.text(f"Approx. distance from target-city center: {item['distance_from_target_km']} km")
            st.text(f"Published: {item.get('published_at') or 'Not supplied'} · Observed: {item.get('observed_at') or 'Not supplied'}")
            st.text(f"Retrieved: {item.get('retrieved_at') or 'Not supplied'}")
            if item.get("is_simulated"):
                st.error("SIMULATED DATA — not a live report.")
            if item.get("is_stale"):
                st.warning("Stale cached item — not current.")
            elif item.get("freshness") == "unknown":
                st.warning("Publication/observation time unavailable; item recency is unknown.")
            if item.get("description"):
                st.text(item["description"])
            if item.get("original_publishers"):
                st.text("Original publisher(s): " + ", ".join(item["original_publishers"]))
            if item.get("data"):
                st.json(item["data"])
            item_url = item.get("source_url")
            item_url = safe_https_url(item_url)
            if item_url:
                st.link_button("Open source item", item_url, key=f"item_{item.get('id', title)}")

    st.divider()
    st.subheader("Unverified incident clusters")
    for inc in phys_inc:
        threat = inc["threat_level"]
        css_class = {
            "Critical": "threat-critical",
            "High": "threat-high",
            "Medium": "threat-medium",
            "Low": "threat-low"
        }.get(threat, "threat-low")

        coordinates = inc.get("coordinates") or {}
        with st.container(border=True):
            st.text(f"{threat} · {str(inc.get('event_type', 'unknown')).upper()} · {inc.get('verification_status', 'unverified')}")
            st.text(f"Location: {inc.get('locality', 'Unknown')} · {coordinates or 'Coordinates unavailable'}")
            st.text(f"Reports: {inc.get('citizen_reports_count', 0)} · Media attachments listed: {inc.get('media_evidence_count', 0)}")
            st.text(inc.get("weather_corroboration", "No authoritative corroboration linked."))

    st.divider()

    # Information Threats
    st.subheader("🚫 Information Threats — Firewall Quarantine Log")
    for threat in info_threats:
        st.text(f"QUARANTINED FOR REVIEW · {threat.get('verification_status', 'unverified')}")
        st.text(f"Claimed authority: {threat.get('claimed_authority', 'Unknown')}")
        st.text(threat.get("claim_text", ""))
        with st.expander("📋 View Quarantine Details"):
            st.code(threat.get("quarantine_reason","")[:500], language=None)

# ─── PAGE: Map ───────────────────────────────────────────────────────────────
elif "Map" in page:
    st.markdown("## 🗺️ Incident Cluster Map — Hyderabad Emergency Operations")

    if HAS_FOLIUM and HAS_PYARROW:
        m = folium.Map(
            location=[settings.TARGET_LATITUDE, settings.TARGET_LONGITUDE],
            zoom_start=12,
            tiles="OpenStreetMap",
        )
        # Add physical incident markers
        for inc in full_feed["physical_incidents"]:
            coords = inc.get("coordinates") or {}
            lat = coords.get("latitude")
            lon = coords.get("longitude")
            if lat is None or lon is None:
                continue
            threat = inc.get("threat_level", "Low")
            color = {"Critical": "red", "High": "orange", "Medium": "yellow", "Low": "green"}.get(threat, "blue")

            folium.CircleMarker(
                location=[lat, lon],
                radius=25,
                color=color,
                fill=True,
                fill_opacity=0.6,
                popup=folium.Popup(
                    f"<b>{escape_html(str(inc.get('event_type','')).upper())}</b><br>"
                    f"Threat: {threat}<br>"
                    f"Verification: {escape_html(str(inc.get('verification_status', 'unverified')))}<br>"
                    f"Reports: {inc.get('citizen_reports_count',0)}",
                    max_width=250,
                ),
                tooltip=escape_html(f"{threat} — {inc.get('locality','Unknown')}"),
            ).add_to(m)

        # Add citizen report dots
        for r in raw_reports[:50]:
            coords = r.get("coordinates") or {}
            lat = coords.get("latitude")
            lon = coords.get("longitude")
            if lat is not None and lon is not None:
                folium.CircleMarker(
                    location=[lat, lon],
                    radius=4,
                    color="#60a5fa",
                    fill=True,
                    fill_opacity=0.5,
                    tooltip=escape_html(str(r.get("locality", ""))),
                ).add_to(m)

        st_folium(m, width=1100, height=580)
    elif not HAS_PYARROW:
        st.warning("The interactive map needs PyArrow. Install project dependencies with: pip install -r requirements.txt")
    else:
        st.warning("Folium not installed. Run: pip install folium streamlit-folium")
        st.info("Map would display incident clusters, citizen report heatmap, and weather stations here.")

# ─── PAGE: Weather Telemetry ──────────────────────────────────────────────────
elif "Weather" in page:
    st.markdown("## 🌧️ Meteorological Telemetry — Open-Meteo")
    curr = weather_data.get("current", {})
    hourly = weather_data.get("hourly_forecast", {})
    st.caption(
        f'{weather_data.get("source", "Unknown source")} · '
        f'Status: {weather_data.get("status", "unavailable")} · '
        f'Observation time: {weather_data.get("observed_at") or "Not supplied"} · '
        f'Retrieved: {weather_data.get("retrieved_at") or "Not available"}'
    )

    def format_reading(value, unit, decimals=1):
        return "—" if value is None else f"{value:.{decimals}f} {unit}"

    col1, col2, col3, col4 = st.columns(4)
    precipitation = curr.get("precipitation_mm")
    col1.metric("🌧️ Precipitation", format_reading(precipitation, "mm"),
                delta="Elevated reading" if isinstance(precipitation, (int, float)) and precipitation > 50 else None)
    col2.metric("💨 Wind Speed", format_reading(curr.get("wind_speed_kmh"), "km/h"))
    col3.metric("🌡️ Temperature", format_reading(curr.get("temperature_c"), "°C"))
    col4.metric("📊 Pressure", format_reading(curr.get("surface_pressure_hpa"), "hPa", 0))

    warning = weather_data.get("weather_warning") or ""
    if "DEMO ONLY" in warning:
        st.warning(warning)
    elif warning:
        st.info(warning)
    if weather_data.get("status") in {"unavailable", "disabled"}:
        st.warning("Weather source unavailable. No current reading is shown.")
    elif weather_data.get("status") in {"cached", "stale"}:
        st.warning("Cached weather is shown and may be stale; do not treat it as current.")
    elif weather_data.get("is_simulated"):
        st.warning("Simulated demonstration data; not a real observation.")
    if "CRITICAL" in warning:
        st.error(f"⚠️ {warning}")

    if HAS_PLOTLY and hourly.get("time"):
        times = hourly["time"][:24]
        precip_vals = hourly.get("precipitation_mm", [0]*24)[:24]
        wind_vals = hourly.get("wind_speed_kmh", [0]*24)[:24]
        temp_vals = hourly.get("temperature_c", [0]*24)[:24]

        fig_rain = go.Figure()
        fig_rain.add_trace(go.Bar(x=times, y=precip_vals, name="Rainfall (mm/hr)",
                                   marker_color="#3b82f6"))
        fig_rain.update_layout(title="24-Hour Rainfall Forecast",
                                xaxis_title="Hour", yaxis_title="mm/hr",
                                template="plotly_dark", height=300,
                                paper_bgcolor="rgba(0,0,0,0)",
                                plot_bgcolor="rgba(16,34,53,0.55)",
                                font=dict(color="#edf5fb"),
                                margin=dict(l=12, r=12, t=48, b=12))
        fig_rain.update_xaxes(gridcolor="rgba(154,176,194,0.14)")
        fig_rain.update_yaxes(gridcolor="rgba(154,176,194,0.14)")
        st.plotly_chart(fig_rain, use_container_width=True)

        col_w, col_t = st.columns(2)
        with col_w:
            fig_wind = go.Figure()
            fig_wind.add_trace(go.Scatter(x=times, y=wind_vals, mode="lines+markers",
                                           name="Wind Speed", line=dict(color="#f97316")))
            fig_wind.update_layout(
                title="Wind Speed (km/h)", template="plotly_dark", height=260,
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(16,34,53,0.55)",
                font=dict(color="#edf5fb"),
                margin=dict(l=12, r=12, t=48, b=12))
            fig_wind.update_xaxes(gridcolor="rgba(154,176,194,0.14)")
            fig_wind.update_yaxes(gridcolor="rgba(154,176,194,0.14)")
            st.plotly_chart(fig_wind, use_container_width=True)
        with col_t:
            fig_temp = go.Figure()
            fig_temp.add_trace(go.Scatter(x=times, y=temp_vals, mode="lines",
                                           fill="tozeroy", name="Temperature", line=dict(color="#22c55e")))
            fig_temp.update_layout(
                title="Temperature °C", template="plotly_dark", height=260,
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(16,34,53,0.55)",
                font=dict(color="#edf5fb"),
                margin=dict(l=12, r=12, t=48, b=12))
            fig_temp.update_xaxes(gridcolor="rgba(154,176,194,0.14)")
            fig_temp.update_yaxes(gridcolor="rgba(154,176,194,0.14)")
            st.plotly_chart(fig_temp, use_container_width=True)
    else:
        st.info("Install Plotly for interactive weather charts: pip install plotly")

# ─── PAGE: Rumor → Reality ────────────────────────────────────────────────────
elif "Rumor" in page:
    st.markdown("## 📢 Rumor → Reality Verification Center")
    st.caption("Messages remain unverified unless an authorized person cites a current official source.")

    if full_feed["rumor_reality_cards"]:
        for card in full_feed["rumor_reality_cards"]:
            st.markdown("---")
            status = card.get("verification_status", "")
            deepfake_prob = card.get("deepfake_probability", 0.0)

            col1, col2 = st.columns([2, 1])
            with col1:
                st.text(f"Claim: {card.get('viral_claim', '')}")
                st.text(f"Verification: {status}")
                st.text(card.get("official_confirmation", ""))
                st.text(card.get("reality_statement", ""))
                st.text(f"Recommended action: {card.get('recommended_action', '')}")
                st.text(f"Source: {card.get('source_url') or 'No source attached'} · Source time: {card.get('source_timestamp') or 'Not supplied'}")
            with col2:
                st.metric("Media analysis", "Not analyzed" if deepfake_prob is None else f"{deepfake_prob:.0%}")
                st.caption(f"Generated: {card.get('timestamp','')}")
    else:
        st.info("No messages were submitted for review. This does not indicate that no claims are circulating.")

# ─── PAGE: Citizen Reports ────────────────────────────────────────────────────
elif "Citizen" in page:
    st.markdown("## 👥 Citizen Reports Feed")
    st.caption("Citizen submissions are not available in the public feed. The local replay is explicitly synthetic demo data.")

    total = intel_results.get("total_raw_reports", 0)
    unique = intel_results.get("unique_reports", 0)
    dups = intel_results.get("duplicates_collapsed", 0)

    col1, col2, col3 = st.columns(3)
    col1.metric("Total Reports", total)
    col2.metric("Unique After Dedup", unique)
    col3.metric("Duplicates Collapsed", dups)

    st.markdown("### Recent Reports")
    if not raw_reports:
        st.info("No citizen reports are loaded. Enable Cyclone Scenario Mode to view bundled synthetic demo reports, or configure Supabase to accept authenticated submissions.")
    for r in raw_reports[:20]:
        with st.expander(f"📍 {r.get('locality','Unknown')} — {r.get('event_type','?').upper()} — {r.get('timestamp','')}"):
            st.text(f"Message: {r.get('text','')}")
            st.text(f"Source: {r.get('source_type','')} · Simulation: {r.get('is_simulated', False)}")
            if r.get("has_media"):
                st.text(f"Media attachment reference: {r.get('media_ref','')}")

    st.divider()
    st.subheader("Submit or review your reports")
    st.caption("Requires Supabase authentication. Your access token is sent only to the configured Supabase Auth/API endpoints; do not enter a service-role key.")
    report_token = st.text_input("Supabase user access token", type="password", key="report_access_token")
    token_fingerprint = hashlib.sha256(report_token.encode("utf-8")).hexdigest() if report_token else None
    previous_fingerprint = st.session_state.get("report_token_fingerprint")
    if previous_fingerprint and token_fingerprint != previous_fingerprint:
        st.session_state.pop("citizen_reports", None)
        for state_key in list(st.session_state):
            if str(state_key).startswith("history_"):
                st.session_state.pop(state_key, None)
    if token_fingerprint:
        st.session_state["report_token_fingerprint"] = token_fingerprint
    report_store = SupabaseReportStore()

    with st.form("submit_citizen_report"):
        report_type = st.selectbox("Event type", ["flood", "cyclone", "storm", "landslide", "fire", "earthquake", "other"])
        report_locality = st.text_input("Locality", max_chars=120)
        report_description = st.text_area("What did you observe?", max_chars=1000)
        report_observed_at = st.text_input(
            "Observed at (optional ISO-8601)",
            placeholder="2026-12-07T08:30:00+05:30",
        )
        report_latitude = st.text_input("Latitude (optional)")
        report_longitude = st.text_input("Longitude (optional)")
        submit_report = st.form_submit_button("Submit report")

    if submit_report:
        if not report_token:
            st.error("Sign in and provide your Supabase user access token.")
        else:
            try:
                report_user = report_store.authenticate(report_token)
                report_data = {
                    "event_type": report_type,
                    "locality": report_locality,
                    "description": report_description,
                }
                if report_latitude.strip() or report_longitude.strip():
                    if not report_latitude.strip() or not report_longitude.strip():
                        raise ValueError("Provide both coordinates or leave both blank.")
                    report_data["latitude"] = float(report_latitude)
                    report_data["longitude"] = float(report_longitude)
                if report_observed_at.strip():
                    report_data["observed_at"] = datetime.fromisoformat(
                        report_observed_at.strip().replace("Z", "+00:00")
                    ).isoformat()
                validated_report = ReportSubmission.model_validate(report_data)
                report_store.submit_report(
                    report_token,
                    report_user["id"],
                    validated_report.model_dump(exclude_none=True),
                )
                st.success("Report submitted with unverified status.")
                st.session_state["citizen_reports"] = report_store.list_reports(
                    report_token, report_user["id"]
                )
            except ValueError as exc:
                st.error(f"Invalid report: {exc}")
            except PermissionError as exc:
                st.error(f"Authentication failed: {exc}")
            except (SupabaseUnavailableError, SupabaseRequestError) as exc:
                st.error(str(exc))

    if st.button("Load my submitted reports", key="load_citizen_reports"):
        if not report_token:
            st.error("Provide a Supabase user access token.")
        else:
            try:
                report_user = report_store.authenticate(report_token)
                st.session_state["citizen_reports"] = report_store.list_reports(
                    report_token, report_user["id"]
                )
                st.session_state["citizen_report_user"] = report_user
            except PermissionError as exc:
                st.error(f"Authentication failed: {exc}")
            except (SupabaseUnavailableError, SupabaseRequestError) as exc:
                st.error(str(exc))

    user_reports = st.session_state.get("citizen_reports", [])
    for submitted_report in user_reports:
        report_id = submitted_report.get("id", "unknown")
        with st.expander(
            f'{submitted_report.get("event_type", "report")} · '
            f'{submitted_report.get("locality", "Location unavailable")} · '
            f'{submitted_report.get("verification_status", "unverified")}'
        ):
            st.text(submitted_report.get("description", ""))
            st.text(f'Observed: {submitted_report.get("observed_at", "Not supplied")} · Created: {submitted_report.get("created_at", "Not supplied")}')
            st.text(f'Verification: {submitted_report.get("verification_status", "unverified")}')
            if submitted_report.get("verification_source_url"):
                st.text(f'Source: {submitted_report["verification_source_url"]} · Source time: {submitted_report.get("verification_source_timestamp")}')
            if st.button("Load update history", key=f"history_{report_id}"):
                try:
                    st.session_state[f"history_{report_id}"] = report_store.report_history(
                        report_token, report_id
                    )
                except PermissionError as exc:
                    st.error(f"Could not load history: {exc}")
                except (SupabaseUnavailableError, SupabaseRequestError) as exc:
                    st.error(str(exc))
            for history_item in st.session_state.get(f"history_{report_id}", []):
                st.text(
                    f'{history_item.get("changed_at")} · {history_item.get("verification_status")} · '
                    f'{history_item.get("note") or ""}'
                )

    if report_token and st.button("Load reports for moderation", key="load_reports_admin"):
        try:
            st.session_state["moderation_reports"] = list_reports_for_moderation(
                authorization=f"Bearer {report_token}"
            )
        except HTTPException as exc:
            st.error(str(exc.detail))
        except (SupabaseUnavailableError, SupabaseRequestError) as exc:
            st.error(str(exc))

    for moderation_report in st.session_state.get("moderation_reports", []):
        moderation_id = moderation_report.get("id", "unknown")
        with st.expander(
            f'Moderate {moderation_report.get("event_type")} · '
            f'{moderation_report.get("locality")} · {moderation_report.get("verification_status")}'
        ):
            st.text(moderation_report.get("description", ""))
            with st.form(f"moderation_{moderation_id}"):
                new_status = st.selectbox(
                    "Moderation status",
                    ["pending_review", "verified", "rejected"],
                    key=f"moderation_status_{moderation_id}",
                )
                moderation_note = st.text_area(
                    "Moderator note",
                    key=f"moderation_note_{moderation_id}",
                )
                verification_url = st.text_input(
                    "Current government source URL (required for verified)",
                    key=f"moderation_url_{moderation_id}",
                )
                verification_time = st.text_input(
                    "Source timestamp (ISO-8601, required for verified)",
                    key=f"moderation_time_{moderation_id}",
                )
                save_moderation = st.form_submit_button("Save moderation decision")
            if save_moderation:
                try:
                    verified_at = (
                        datetime.fromisoformat(verification_time.strip().replace("Z", "+00:00"))
                        if verification_time.strip()
                        else None
                    )
                    update = ModerationUpdate(
                        verification_status=new_status,
                        moderation_note=moderation_note,
                        verification_source_url=verification_url or None,
                        verification_source_timestamp=verified_at,
                    )
                    moderate_report_api(
                        moderation_id,
                        update,
                        authorization=f"Bearer {report_token}",
                    )
                    st.success("Moderation decision saved with an audit history entry.")
                except ValueError as exc:
                    st.error(f"Invalid moderation data: {exc}")
                except HTTPException as exc:
                    st.error(str(exc.detail))
                except (SupabaseUnavailableError, SupabaseRequestError) as exc:
                    st.error(str(exc))

# ─── PAGE: News & Media Analysis ──────────────────────────────────────────────
elif "News" in page:
    st.markdown("## 📰 Disaster News & Media Analysis")
    st.caption(
        "Classifies disaster topics and surfaces context checks. These signals do not establish whether a news report is true."
    )

    st.subheader("Cross-check a current weather claim")
    st.caption(
        "Enter the value and city stated by a report. Compare the same unit and current time window with the configured-city sensor; a mismatch is a reason to investigate, not proof that the report is fake."
    )
    metric_name = st.selectbox("Reported weather measurement", list(WEATHER_METRICS))
    metric_unit = WEATHER_METRICS[metric_name][1]
    reported_value = st.number_input(
        f"Value in the report ({metric_unit})",
        min_value=0.0,
        value=50.0,
        step=max(WEATHER_METRICS[metric_name][2] / 10, 0.1),
    )
    reported_location = st.text_input(
        "City named in the report",
        value=settings.TARGET_CITY_NAME,
    )
    st.caption(
        f'Weather source: {weather_data.get("source", "Unknown")} · '
        f'Observation time: {weather_data.get("timestamp", "Unknown")}'
    )
    if st.button("Compare with current weather", key="compare_weather_claim"):
        st.session_state["weather_claim_check"] = compare_weather_claim(
            metric=metric_name,
            reported_value=reported_value,
            reported_location=reported_location,
            target_location=settings.TARGET_CITY_NAME,
            telemetry=weather_data,
        )

    weather_check = st.session_state.get("weather_claim_check")
    if weather_check:
        check_status = weather_check["status"]
        if check_status == "matches_current_observation":
            st.success("The report is consistent with this current sensor reading.")
        elif check_status == "differs_from_current_observation":
            st.warning("The report does not match this current sensor reading. Check the report time, location, and another source before drawing conclusions.")
        elif check_status == "location_mismatch":
            st.warning("The report names a different city. This dashboard only has weather telemetry for the configured target city.")
        elif check_status == "simulated_data":
            st.warning("Only simulated weather is available. This cannot verify a real-world weather claim.")
        elif check_status == "stale_data":
            st.warning("Only cached or stale weather is available. This cannot verify a current weather claim.")
        else:
            st.info("A comparable current sensor reading is unavailable.")

        if weather_check["observed_value"] is not None:
            st.write(
                f'**Reported:** {weather_check["reported_value"]:.1f} {weather_check["unit"]} · '
                f'**Observed:** {weather_check["observed_value"]:.1f} {weather_check["unit"]} · '
                f'**Allowed difference:** ±{weather_check["tolerance"]:.1f} {weather_check["unit"]}'
            )
        st.caption(
            f'Comparison source: {weather_check["source"]} · '
            f'Observation time: {weather_check["timestamp"] or "Unknown"}'
        )
    st.info(
        "A reliable check also needs the original publisher, publication time, exact location, and an independent official source. "
        "This comparison is only a quick sensor cross-check, not an automatic true/false verdict."
    )

    with st.spinner("Loading ReliefWeb disaster reports..."):
        news_feed = fetch_news_reports()
    st.caption(
        f"Source: {news_feed.get('source', 'ReliefWeb')} · "
        f"Feed status: {news_feed.get('status', 'unknown')}"
    )
    reports = news_feed.get("reports", [])
    if reports:
        st.subheader("Latest disaster reports")
        for report in reports:
            title = report.get("title") or "Untitled report"
            with st.expander(title):
                st.caption(
                    f"Published: {report.get('published_at') or 'Not supplied'} · "
                    f"Retrieved: {report.get('retrieved_at') or 'Not supplied'} · "
                    f"Status: {report.get('status', 'unknown')} · Verification: {report.get('verification_status', 'unverified')}"
                )
                report_url = safe_https_url(report.get("source_url"))
                if report_url:
                    st.link_button("Open source report", report_url)
                classification = get_text_classifier().classify(title)
                st.write(
                    f"**Topic:** {classification['event_type'].replace('_', ' ').title()} · "
                    f"{classification['confidence']:.0%} model score"
                )
    else:
        st.info("No disaster reports were returned by the configured source.")

    st.subheader("Analyze an emergency headline or claim")
    claim_text = st.text_area(
        "Paste a headline or emergency message",
        placeholder="Example: Hyderabad city-wide evacuation order...",
        key="news_claim_text",
    )
    if st.button("Analyze text", type="primary"):
        if not claim_text.strip():
            st.warning("Enter text to analyze.")
        else:
            classification = get_text_classifier().classify(claim_text)
            context_result = ContextConsistencyChecker.evaluate(claim_text=claim_text)
            st.session_state["last_news_analysis"] = {
                "classification": classification,
                "context": context_result,
            }

    analysis = st.session_state.get("last_news_analysis")
    if analysis:
        classification = analysis["classification"]
        context_result = analysis["context"]
        col_topic, col_context = st.columns(2)
        col_topic.metric(
            "Disaster topic",
            classification["event_type"].replace("_", " ").title(),
            f'{classification["confidence"]:.0%} classifier score',
        )
        col_context.metric(
            "Context check",
            "Unverified",
        )
        st.info(
            "Topic classification is experimental and does not verify claims. No current authoritative source is configured for automatic fact-checking."
        )

    st.subheader("Experimental image manipulation analysis")
    uploaded_image = st.file_uploader(
        "Upload a still image or video frame",
        type=["jpg", "jpeg", "png", "webp"],
        max_upload_size=10,
        key="media_upload",
    )
    if uploaded_image:
        st.image(uploaded_image, caption=uploaded_image.name, use_container_width=True)
        if st.button("Analyze image", key="analyze_uploaded_image"):
            try:
                from PIL import Image
                with Image.open(io.BytesIO(uploaded_image.getvalue())) as image:
                    image_result = get_video_detector().evaluate_image(image)
                st.session_state["last_image_analysis"] = image_result
            except (OSError, ValueError) as exc:
                st.error(f"Could not read the uploaded image: {exc}")

    image_result = st.session_state.get("last_image_analysis")
    if image_result:
        st.metric(
            "Manipulation artifact signal",
            f'{image_result["manipulation_probability"]:.0%}',
            f'Backend: {image_result["detector_backend"]}',
        )
        st.caption(image_result["explanation"])
        if not image_result["model_trained"]:
            st.warning(
                "No trained CNN checkpoint is available at runtime; this result uses a basic artifact heuristic."
            )
            if image_result.get("model_load_error"):
                st.caption(f"Model unavailable: {image_result['model_load_error']}")
        else:
            evaluation = get_video_model_evaluation()
            accuracy = evaluation.get("accuracy")
            accuracy_note = f" Saved evaluation accuracy: {accuracy:.0%}." if accuracy is not None else ""
            st.warning(
                "The included checkpoint was trained on synthetic samples."
                f"{accuracy_note} Treat this output as a demo signal only, not a real-world deepfake verdict."
            )

# ─── PAGE: Notifications ─────────────────────────────────────────────────────
elif "Notifications" in page:
    st.markdown("## 🔔 In-App Notifications")
    unread_count = sum(not item["read"] for item in notification_history.values())
    st.metric("Unread alerts", unread_count)
    if notification_history:
        for notification_id, notification in reversed(list(notification_history.items())):
            with st.container(border=True):
                st.text(f"{notification['title']} · {notification['kind']}")
                st.text(notification["details"])
                st.caption(notification.get("created_at", ""))
                if not notification["read"]:
                    if st.button("Mark as read", key=f"read_{notification_id}"):
                        notification["read"] = True
                        st.rerun()
    else:
        st.success("No high-priority incident or quarantine notifications yet.")

# ─── PAGE: Configuration ────────────────────────────────────────────────────
elif "Config" in page:
    st.markdown("## ⚙️ System Configuration")

    st.subheader("Active Fusion Weights")
    st.json({
        "weather": w_weather,
        "citizen": w_citizen,
        "social": w_social,
        "reputation": w_rep,
        "geography": w_geo,
        "sum": round(sum(full_feed["weights_used"].values()), 2),
        "normalized_weights_used": full_feed["weights_used"],
    })

    st.subheader("Trust Engine Thresholds")
    st.json({
        "trusted_threshold": f">= {settings.TRUST_THRESHOLD_TRUSTED}",
        "suspicious_threshold": f">= {settings.TRUST_THRESHOLD_SUSPICIOUS}",
        "firewall_release_threshold": f">= {settings.FIREWALL_THRESHOLD}",
        "notice": "SIMULATED AUTHORITY CREDENTIALS — NOT FOR PRODUCTION USE"
    })

    st.subheader("Data Sources")
    sources = {
        "Open-Meteo": "Free (no API key required)",
        "NASA EONET": "Free (no API key required)",
        "ReliefWeb": "Free (no API key required)",
        "OpenWeatherMap": f"{'Configured' if settings.OPENWEATHER_API_KEY else 'Not configured (optional)'}",
        "Citizen Feed": "Replay stream (synthetic benchmark data)",
    }
    for name, status in sources.items():
        col1, col2 = st.columns([1, 2])
        col1.write(f"**{name}**")
        col2.write(status)

