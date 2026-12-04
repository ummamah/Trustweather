"""TrustWeather AI - Streamlit Operations Dashboard.
Run with: streamlit run trustweather/dashboard/app.py
"""
import json
import hashlib
import io
import sys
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
    feed = replay.fetch(limit=100)
    reports = feed.get("reports", [])

    intel_engine = DisasterIntelligenceEngine()
    intel_results = intel_engine.process_raw_reports(reports, weather_telemetry=weather)

    fake_path = settings.SAMPLES_DIR / "viral_evacuation_video.json"
    broadcasts = []
    if fake_path.exists():
        with open(fake_path, "r", encoding="utf-8") as f:
            broadcasts.append(json.load(f))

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
        emergency_broadcasts=broadcasts,
    )

    return weather, intel_results, full_feed, reports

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

weather_data, intel_results, full_feed, raw_reports = fetch_all_data(
    force_cyclone, raw_fusion_weights
)

mode_class = "simulation" if weather_data.get("is_simulated") else "live"
mode_label = "SIMULATED / CACHED DATA" if weather_data.get("is_simulated") else "LIVE WEATHER FEED"
st.markdown(
    f'<div class="top-ribbon"><div><div class="brand-kicker">TRUSTWEATHER / OPERATIONS CENTER</div>'
    f'<div class="brand-title">Disaster intelligence · {settings.TARGET_CITY_NAME}</div></div>'
    f'<div class="mode-pill {mode_class}">{mode_label}</div></div>',
    unsafe_allow_html=True,
)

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
    return ReliefWebConnector().fetch(query="disaster India", limit=10)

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
    st.markdown("## 🛡️ National Emergency Intelligence Status")
    if force_cyclone:
        st.error("🌀 **CYCLONE SCENARIO ACTIVE** — Severe Storm over Hyderabad Region")

    # KPI Bar
    col1, col2, col3, col4 = st.columns(4)
    phys_inc = full_feed["physical_incidents"]
    info_threats = full_feed["information_threats"]
    rumor_cards = full_feed["rumor_reality_cards"]
    total_reports = intel_results.get("total_raw_reports", 0)

    with col1:
        st.metric("Physical Incidents", len(phys_inc), delta="ACTIVE")
    with col2:
        st.metric("Info Threats", len(info_threats), delta="QUARANTINED")
    with col3:
        st.metric("Citizen Reports", total_reports)
    with col4:
        firewall_q = full_feed["firewall_statistics"]["quarantined_count"]
        st.metric("Firewall Blocks", firewall_q, delta="HELD")

    st.divider()

    # Physical Incidents
    st.subheader("🔴 Active Physical Incidents")
    for inc in phys_inc:
        threat = inc["threat_level"]
        css_class = {
            "Critical": "threat-critical",
            "High": "threat-high",
            "Medium": "threat-medium",
            "Low": "threat-low"
        }.get(threat, "threat-low")

        st.markdown(f"""
        <div class="{css_class}">
        <strong>{threat.upper()} ALERT</strong> | {inc.get("event_type", "unknown").upper()} EVENT<br>
        📍 <b>Location:</b> {inc.get("locality","Unknown")} ({inc.get("coordinates",{}).get("latitude",0):.4f}°N, {inc.get("coordinates",{}).get("longitude",0):.4f}°E)<br>
        📊 <b>Confidence:</b> {inc.get("confidence_pct",0):.1f}% &nbsp;&nbsp; 
        👥 <b>Reports:</b> {inc.get("citizen_reports_count",0)} &nbsp;&nbsp;
        🎥 <b>Video Evidence:</b> {inc.get("media_evidence_count",0)} frames<br>
        🌧️ {inc.get("weather_corroboration","No weather data")}
        </div>
        """, unsafe_allow_html=True)

    st.divider()

    # Information Threats
    st.subheader("🚫 Information Threats — Firewall Quarantine Log")
    for threat in info_threats:
        st.markdown(f"""
        <div class="quarantine-banner">
        🔒 QUARANTINED | Auth Score: {threat.get("authenticity_score",0):.1f}/100 | 
        Manip Prob: {threat.get("manipulation_probability",0):.1%}<br>
        Claimed Authority: {threat.get("claimed_authority","Unknown")}<br>
        Status: {threat.get("firewall_status","QUARANTINED")}
        </div>
        """, unsafe_allow_html=True)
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
            coords = inc.get("coordinates", {})
            lat = coords.get("latitude", settings.TARGET_LATITUDE)
            lon = coords.get("longitude", settings.TARGET_LONGITUDE)
            threat = inc.get("threat_level", "Low")
            color = {"Critical": "red", "High": "orange", "Medium": "yellow", "Low": "green"}.get(threat, "blue")

            folium.CircleMarker(
                location=[lat, lon],
                radius=25,
                color=color,
                fill=True,
                fill_opacity=0.6,
                popup=folium.Popup(
                    f"<b>{inc.get('event_type','').upper()}</b><br>"
                    f"Threat: {threat}<br>"
                    f"Confidence: {inc.get('confidence_pct',0):.1f}%<br>"
                    f"Reports: {inc.get('citizen_reports_count',0)}",
                    max_width=250,
                ),
                tooltip=f"{threat} — {inc.get('locality','Unknown')}",
            ).add_to(m)

        # Add citizen report dots
        for r in raw_reports[:50]:
            coords = r.get("coordinates", {})
            lat = coords.get("latitude")
            lon = coords.get("longitude")
            if lat and lon:
                folium.CircleMarker(
                    location=[lat, lon],
                    radius=4,
                    color="#60a5fa",
                    fill=True,
                    fill_opacity=0.5,
                    tooltip=r.get("locality", ""),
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
        f'Observation time: {weather_data.get("timestamp", "Unknown")}'
    )

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("🌧️ Precipitation", f"{curr.get('precipitation_mm',0):.1f} mm/hr",
                delta="⚠️ Extreme" if curr.get("precipitation_mm", 0) > 50 else "Normal")
    col2.metric("💨 Wind Speed", f"{curr.get('wind_speed_kmh',0):.1f} km/h")
    col3.metric("🌡️ Temperature", f"{curr.get('temperature_c',0):.1f} °C")
    col4.metric("📊 Pressure", f"{curr.get('surface_pressure_hpa',0):.0f} hPa")

    warning = weather_data.get("weather_warning", "")
    if "CRITICAL" in warning:
        st.error(f"⚠️ {warning}")
    elif "MODERATE" in warning:
        st.warning(f"🟡 {warning}")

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
    st.caption("Automated verification of viral emergency claims using the Emergency Message Firewall.")

    if full_feed["rumor_reality_cards"]:
        for card in full_feed["rumor_reality_cards"]:
            st.markdown("---")
            status = card.get("verification_status", "")
            deepfake_prob = card.get("deepfake_probability", 0.0)

            col1, col2 = st.columns([2, 1])
            with col1:
                st.markdown(f"""
                <div class="rumor-card">
                <h4>🔴 VIRAL CLAIM DETECTED</h4>
                <p><b>Claim:</b> {card.get("viral_claim","")}</p>
                <p><b>Verification:</b> {status}</p>
                <p><b>Official Confirmation:</b> {card.get("official_confirmation","")}</p>
                </div>
                """, unsafe_allow_html=True)
                st.markdown(f"""
                <div class="verified-card">
                <h4>✅ REALITY</h4>
                <p>{card.get("reality_statement","")}</p>
                <p><b>Recommended Action:</b> {card.get("recommended_action","")}</p>
                </div>
                """, unsafe_allow_html=True)
            with col2:
                st.metric("🎭 Deepfake Probability", f"{deepfake_prob:.0%}")
                if deepfake_prob > 0.5:
                    st.error("HIGH MANIPULATION RISK")
                st.caption(f"Generated: {card.get('timestamp','')}")
    else:
        st.success("✅ No viral claims currently flagged by the Firewall.")

# ─── PAGE: Citizen Reports ────────────────────────────────────────────────────
elif "Citizen" in page:
    st.markdown("## 👥 Citizen Reports Feed")
    st.caption("Live replay stream of citizen distress calls, social posts, and app-based reports.")

    total = intel_results.get("total_raw_reports", 0)
    unique = intel_results.get("unique_reports", 0)
    dups = intel_results.get("duplicates_collapsed", 0)

    col1, col2, col3 = st.columns(3)
    col1.metric("Total Reports", total)
    col2.metric("Unique After Dedup", unique)
    col3.metric("Duplicates Collapsed", dups)

    st.markdown("### Recent Reports")
    for r in raw_reports[:20]:
        with st.expander(f"📍 {r.get('locality','Unknown')} — {r.get('event_type','?').upper()} — {r.get('timestamp','')}"):
            st.write(f"**Message:** {r.get('text','')}")
            st.write(f"**Source:** {r.get('source_type','')} | **Verified:** {'✅' if r.get('verified_sender') else '❌'}")
            if r.get("has_media"):
                st.write(f"🎥 **Media:** {r.get('media_ref','')}")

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
            st.warning("Only simulated or cached benchmark weather is available. This cannot verify a real-world weather claim.")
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
                if report.get("date"):
                    st.caption(f"Published: {report['date']}")
                if report.get("url"):
                    st.link_button("Open source report", report["url"])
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
            "Contradiction signal" if not context_result["is_consistent"] else "No known contradiction",
            f'{context_result["score"]:.0%} context score',
        )
        st.info(
            "The topic model classifies disaster-related text; it is not a fake-news classifier. "
            "The context check compares text with a small set of built-in emergency bulletins, not live fact-checking."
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
                st.markdown(f"**{notification['title']}** · {notification['kind']}")
                st.write(notification["details"])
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

