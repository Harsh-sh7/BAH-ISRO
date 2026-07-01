"""
Main Streamlit Application — NOC Copilot Dashboard
Layout:
  Sidebar: controls, scenario launcher, manual query
  Left column (40%): topology graph + alert queue
  Right column (60%): risk heatmap + forecast chart + copilot card
"""
import streamlit as st
import time
from dashboard.topology_graph  import render_topology_graph
from dashboard.alert_queue     import render_alert_queue, get_active_alerts
from dashboard.risk_heatmap    import render_risk_heatmap
from dashboard.forecast_chart  import render_forecast_chart
from dashboard.copilot_card    import render_copilot_card
from llm.copilot               import NOCCopilot
from models.ensemble           import EnsembleRiskScorer

st.set_page_config(
    page_title="NOC Copilot — Air-Gapped Predictive Analytics",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ── Header ──────────────────────────────────────────────────────────────
st.markdown("""
    <div style='background:#0d1117;padding:12px 20px;border-radius:8px;margin-bottom:16px;
                border-left:4px solid #00ff88'>
        <span style='color:#00ff88;font-size:18px;font-weight:600'>
            🛡️ NOC Copilot
        </span>
        <span style='color:#888;font-size:13px;margin-left:12px'>
            Air-Gapped Predictive MPLS/SD-WAN Operations
        </span>
        <span style='float:right;color:#444;font-size:11px'>
            OFFLINE ● All inference local ● Zero outbound
        </span>
    </div>
""", unsafe_allow_html=True)

# ── Sidebar ──────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("### ⚙️ Controls")
    auto_refresh = st.toggle("Auto-refresh (30s)", value=True)
    st.markdown("---")
    st.markdown("### 🎯 Fault Scenarios")
    scenario = st.selectbox("Inject scenario", [
        "— None —",
        "1: Progressive Congestion",
        "2: BGP Route Flap",
        "3: MPLS Underlay Failure",
        "4: QoS Policy Drift"
    ])
    if st.button("▶ Inject", type="primary") and scenario != "— None —":
        st.session_state['active_scenario'] = scenario
        st.success(f"Scenario {scenario[0]} injected!")

    st.markdown("---")
    st.markdown("### 💬 Ask the Copilot")
    nl_query = st.text_area("Natural language query", height=80,
        placeholder="e.g. What is happening on 10.0.0.3? Is the VoIP SLA at risk?")
    if st.button("Ask", type="secondary") and nl_query:
        copilot = NOCCopilot()
        active_alerts = get_active_alerts()
        with st.spinner("Copilot thinking..."):
            response = copilot.answer_nl_query(nl_query, active_alerts)
        st.session_state['nl_response'] = response

# ── Main Layout ──────────────────────────────────────────────────────────
left_col, right_col = st.columns([4, 6])

with left_col:
    st.markdown("#### 🗺️ Network Topology — Live Risk State")
    alerts = get_active_alerts()
    fig_topo = render_topology_graph(alerts)
    st.plotly_chart(fig_topo, use_container_width=True, key="topology")

    st.markdown("#### 🔔 Active Alerts")
    selected_alert = render_alert_queue(alerts)

with right_col:
    st.markdown("#### 🌡️ Predicted Risk — Next 30 Minutes")
    fig_heat = render_risk_heatmap()
    st.plotly_chart(fig_heat, use_container_width=True, key="heatmap")

    if selected_alert or (alerts and len(alerts) > 0):
        alert = selected_alert or alerts[0]
        col_a, col_b = st.columns(2)
        with col_a:
            st.markdown("#### 📈 Forecast — Time to Impact")
            fig_fc = render_forecast_chart(alert['hostname'], alert['interface'])
            st.plotly_chart(fig_fc, use_container_width=True, key="forecast")
        with col_b:
            st.markdown("#### 🤖 Copilot Response")
            copilot = NOCCopilot()
            if 'copilot_cache' not in st.session_state or \
               st.session_state.get('last_alert_id') != alert.get('alert_id'):
                with st.spinner("Generating copilot response..."):
                    response = copilot.generate_response(alert)
                st.session_state['copilot_cache'] = response
                st.session_state['last_alert_id'] = alert.get('alert_id')
            render_copilot_card(st.session_state['copilot_cache'])

    if 'nl_response' in st.session_state:
        st.markdown("#### 💬 Copilot Answer")
        render_copilot_card(st.session_state['nl_response'])

# ── Auto-refresh ─────────────────────────────────────────────────────────
if auto_refresh:
    time.sleep(30)
    st.rerun()
