# Layer 5 — NOC Operator Dashboard

## Overview

Built with Streamlit + Plotly. Single-page app with 30-second auto-refresh.
Wide layout. All data read from TimescaleDB and in-memory alert queue.
No external API calls at runtime.

---

## File: dashboard/app.py

```python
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
```

---

## File: dashboard/topology_graph.py

```python
"""
Network Topology Graph — NetworkX + Plotly.
Nodes coloured by risk score: green (<0.3), amber (0.3–0.6), red (>0.6).
Node size proportional to risk score (min 20, max 50).
Blast radius nodes get dashed border effect (shown as doubled markers).
Edge width proportional to current utilisation.
"""
import plotly.graph_objects as go
import networkx as nx
import psycopg2, pandas as pd

TOPOLOGY_EDGES = [
    ("branch1-ce", "hub-pe",  "10.1.1.0/30", 1000),
    ("branch2-ce", "hub-pe",  "10.1.2.0/30", 1000),
    ("hub-pe",     "core-p",  "10.1.3.0/30", 10000),
    ("core-p",     "dc-pe",   "10.1.4.0/30", 10000),
]
NODE_POSITIONS = {
    "branch1-ce": (0, 2), "branch2-ce": (0, 0),
    "hub-pe": (1.5, 1), "core-p": (3, 1), "dc-pe": (4.5, 1)
}
NODE_LABELS = {
    "branch1-ce": "Branch-1<br>CE", "branch2-ce": "Branch-2<br>CE",
    "hub-pe": "Hub<br>PE", "core-p": "Core<br>P", "dc-pe": "DC<br>PE"
}

def _risk_colour(score: float) -> str:
    if score < 0.3: return "#00cc66"
    if score < 0.6: return "#ffaa00"
    return "#ff3333"

def _get_utilisation(hostname: str, interface: str) -> float:
    try:
        conn = psycopg2.connect("host=localhost port=5432 user=noc password=noc_pass dbname=noc_telemetry")
        q = """SELECT utilization_pct FROM interface_metrics
               WHERE hostname=%s AND if_name=%s ORDER BY time DESC LIMIT 1"""
        cur = conn.cursor()
        cur.execute(q, (hostname, interface))
        row = cur.fetchone()
        conn.close()
        return row[0] if row else 0.0
    except:
        return 0.0

def render_topology_graph(alerts: list) -> go.Figure:
    G = nx.Graph()
    G.add_nodes_from(NODE_POSITIONS.keys())
    for src, dst, subnet, cap in TOPOLOGY_EDGES:
        G.add_edge(src, dst, subnet=subnet, capacity=cap)

    # Build risk map from alerts
    risk_map = {n: 0.0 for n in G.nodes()}
    blast_nodes = set()
    for alert in alerts:
        host = alert.get('hostname', '')
        if host in risk_map:
            risk_map[host] = max(risk_map[host], alert.get('risk_score', 0.0))
        for site in alert.get('affected_sites', []):
            blast_nodes.add(site)

    fig = go.Figure()

    # Draw edges
    for src, dst, subnet, cap in TOPOLOGY_EDGES:
        x0, y0 = NODE_POSITIONS[src]
        x1, y1 = NODE_POSITIONS[dst]
        util = _get_utilisation(src, "eth1")
        width = 2 + (util / 100) * 8
        colour = "#ff4444" if util > 80 else "#ffaa00" if util > 60 else "#555555"
        fig.add_trace(go.Scatter(
            x=[x0, x1, None], y=[y0, y1, None],
            mode='lines',
            line=dict(width=width, color=colour),
            hoverinfo='text',
            text=f"{subnet}<br>Cap: {cap} Mbps<br>Util: {util:.1f}%",
            showlegend=False
        ))

    # Draw nodes
    for node in G.nodes():
        x, y = NODE_POSITIONS[node]
        risk = risk_map.get(node, 0.0)
        colour = _risk_colour(risk)
        size = 30 + risk * 25

        # Blast radius ring
        if node in blast_nodes:
            fig.add_trace(go.Scatter(
                x=[x], y=[y], mode='markers',
                marker=dict(size=size+12, color='rgba(255,100,0,0.2)',
                            line=dict(color='#ff6600', width=2)),
                showlegend=False, hoverinfo='skip'
            ))

        fig.add_trace(go.Scatter(
            x=[x], y=[y], mode='markers+text',
            marker=dict(size=size, color=colour,
                        line=dict(color='white', width=2)),
            text=NODE_LABELS.get(node, node),
            textposition='bottom center',
            textfont=dict(size=11, color='white'),
            hovertemplate=f"<b>{node}</b><br>Risk: {risk:.2f}<br>Level: {'CRITICAL' if risk>0.8 else 'HIGH' if risk>0.6 else 'MEDIUM' if risk>0.3 else 'LOW'}<extra></extra>",
            showlegend=False
        ))

    fig.update_layout(
        height=320,
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(13,17,23,1)',
        xaxis=dict(showgrid=False, zeroline=False, showticklabels=False, range=[-0.5, 5]),
        yaxis=dict(showgrid=False, zeroline=False, showticklabels=False, range=[-0.5, 3]),
        margin=dict(l=10, r=10, t=10, b=10),
        font=dict(color='white')
    )
    return fig
```

---

## File: dashboard/risk_heatmap.py

```python
"""
Temporal Risk Heatmap — 30-minute predictive forecast per site.
X axis: next 30 minutes in 5-min bins.
Y axis: each network device.
Color: risk score (green → amber → red).
"""
import plotly.graph_objects as go
import numpy as np
import psycopg2, pandas as pd
from models.prophet_forecaster import ProphetForecaster

DEVICES = ["branch1-ce", "branch2-ce", "hub-pe", "core-p", "dc-pe"]
DEVICE_IFACES = {
    "branch1-ce": "eth1", "branch2-ce": "eth1",
    "hub-pe": "eth3", "core-p": "eth1", "dc-pe": "eth1"
}
TIME_BINS = [f"T+{i}m" for i in range(0, 35, 5)]

def render_risk_heatmap() -> go.Figure:
    forecaster = ProphetForecaster()
    z_matrix = []

    for device in DEVICES:
        iface = DEVICE_IFACES[device]
        try:
            fc = forecaster.forecast(device, iface)
            if not fc.empty:
                # Sample at 5-minute intervals
                sample_indices = np.linspace(0, len(fc)-1, len(TIME_BINS), dtype=int)
                util_values = fc['yhat'].iloc[sample_indices].values
                risk_row = np.clip(util_values / 100.0, 0, 1)
            else:
                risk_row = np.zeros(len(TIME_BINS))
        except:
            risk_row = np.zeros(len(TIME_BINS))
        z_matrix.append(risk_row.tolist())

    fig = go.Figure(data=go.Heatmap(
        z=z_matrix,
        x=TIME_BINS,
        y=DEVICES,
        colorscale=[
            [0.0,  '#003311'],
            [0.3,  '#006622'],
            [0.5,  '#ffaa00'],
            [0.7,  '#ff6600'],
            [1.0,  '#ff0000']
        ],
        zmin=0, zmax=1,
        text=[[f"{v:.0%}" for v in row] for row in z_matrix],
        texttemplate="%{text}",
        hovertemplate="Device: %{y}<br>Time: %{x}<br>Risk: %{z:.2f}<extra></extra>",
        colorbar=dict(title="Risk", tickformat=".0%",
                      tickvals=[0, 0.3, 0.6, 0.8, 1.0],
                      ticktext=["Low", "Medium", "High", "Critical", "Max"])
    ))
    fig.update_layout(
        height=250,
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(13,17,23,1)',
        font=dict(color='white', size=11),
        xaxis=dict(title="Time Horizon"),
        yaxis=dict(title=""),
        margin=dict(l=90, r=60, t=10, b=40)
    )
    return fig
```

---

## File: dashboard/copilot_card.py

```python
"""
Copilot Response Card — renders structured LLM JSON response as formatted UI.
"""
import streamlit as st

RISK_COLOURS = {"low": "#00cc66", "medium": "#ffaa00", "high": "#ff6600", "critical": "#ff3333"}
CONFIDENCE_EMOJI = {range(0,40): "🟡", range(40,70): "🟠", range(70,101): "🔴"}

def _conf_badge(score: float) -> str:
    pct = int(score * 100)
    colour = "#ff3333" if pct > 70 else "#ffaa00" if pct > 40 else "#00cc66"
    return f'<span style="background:{colour};color:white;padding:2px 8px;border-radius:4px;font-size:12px;font-weight:600">{pct}% confidence</span>'

def render_copilot_card(response: dict):
    if not response:
        return
    conf  = response.get("confidence_score", 0)
    issue = response.get("predicted_issue", "Unknown")
    tti   = response.get("time_to_impact_minutes")

    # Header
    st.markdown(f"""
        <div style='background:#1a1f2e;border:1px solid #333;border-radius:8px;padding:12px;margin-bottom:8px'>
            <div style='font-size:14px;font-weight:600;color:#eee;margin-bottom:6px'>⚠️ {issue}</div>
            <div>{_conf_badge(conf)}</div>
            {'<div style="color:#ff6600;font-size:13px;margin-top:6px">⏱️ Time to impact: <b>' + str(tti) + ' minutes</b></div>' if tti else ''}
        </div>
    """, unsafe_allow_html=True)

    # Root cause
    with st.expander("🔍 Root Cause Hypothesis", expanded=True):
        st.write(response.get("root_cause_hypothesis", ""))

    # Causal chain
    chain = response.get("causal_chain", [])
    if chain:
        with st.expander("🔗 Causal Chain", expanded=True):
            for i, event in enumerate(chain):
                colour = "#ff3333" if i > 1 else "#ffaa00" if i == 1 else "#00cc66"
                st.markdown(f'<div style="color:{colour};font-size:12px;padding:2px 0">{i+1}. {event}</div>', unsafe_allow_html=True)

    # Affected scope
    scope = response.get("affected_scope", {})
    if scope:
        sites = scope.get("sites", [])
        services = scope.get("services", [])
        if sites:
            pills = " ".join([f'<span style="background:#2d2d3d;color:#aaa;padding:2px 8px;border-radius:4px;font-size:11px;margin:2px">{s}</span>' for s in sites])
            st.markdown(f"**Affected Sites:** {pills}", unsafe_allow_html=True)
        if services:
            st.markdown(f"**Services at risk:** {', '.join(services)}")

    # Recommended actions
    actions = response.get("recommended_actions", [])
    if actions:
        st.markdown("**📋 Recommended Actions:**")
        for action in actions:
            p = action.get("priority", "")
            a = action.get("action", "")
            o = action.get("expected_outcome", "")
            st.markdown(f"`P{p}` {a}")
            if o:
                st.caption(f"→ {o}")

    # Signal citations (hallucination guard)
    signals = response.get("signals_used", [])
    if signals:
        with st.expander("📊 Signals Used (Citation Verification)"):
            for sig in signals:
                is_uncited = "[UNCITED" in sig
                colour = "#ff4444" if is_uncited else "#888"
                st.markdown(f'<div style="color:{colour};font-size:11px;font-family:monospace">• {sig}</div>', unsafe_allow_html=True)

    # Runbook reference
    ref = response.get("runbook_reference", "")
    if ref:
        st.caption(f"📖 Runbook: {ref}")
```

---

## File: dashboard/forecast_chart.py

```python
"""
Forecast Chart — shows historical utilisation + Prophet forecast with confidence band + TtI marker.
"""
import plotly.graph_objects as go
import psycopg2, pandas as pd
from models.prophet_forecaster import ProphetForecaster

def render_forecast_chart(hostname: str, interface: str) -> go.Figure:
    # Fetch recent history
    try:
        conn = psycopg2.connect("host=localhost port=5432 user=noc password=noc_pass dbname=noc_telemetry")
        hist_df = pd.read_sql("""
            SELECT time, utilization_pct FROM interface_metrics
            WHERE hostname=%s AND if_name=%s AND time > NOW() - INTERVAL '60 minutes'
            ORDER BY time
        """, conn, params=(hostname, interface))
        conn.close()
    except:
        hist_df = pd.DataFrame()

    # Get forecast
    forecaster = ProphetForecaster()
    fc_df = forecaster.forecast(hostname, interface)
    tti = forecaster.time_to_impact(hostname, interface)

    fig = go.Figure()

    # Historical line
    if not hist_df.empty:
        fig.add_trace(go.Scatter(
            x=hist_df['time'], y=hist_df['utilization_pct'],
            mode='lines', name='Actual', line=dict(color='#00aaff', width=2)
        ))

    # Forecast with confidence band
    if not fc_df.empty:
        fig.add_trace(go.Scatter(
            x=pd.concat([fc_df['ds'], fc_df['ds'].iloc[::-1]]),
            y=pd.concat([fc_df['yhat_upper'], fc_df['yhat_lower'].iloc[::-1]]),
            fill='toself', fillcolor='rgba(255,170,0,0.15)',
            line=dict(color='rgba(0,0,0,0)'), name='80% CI', showlegend=True
        ))
        fig.add_trace(go.Scatter(
            x=fc_df['ds'], y=fc_df['yhat'],
            mode='lines', name='Forecast', line=dict(color='#ffaa00', width=2, dash='dash')
        ))

    # Threshold line at 85%
    fig.add_hline(y=85, line_dash="dot", line_color="#ff4444",
                  annotation_text="Alert threshold (85%)", annotation_position="right")

    # TtI marker
    tti_min = tti.get('tti_minutes')
    if tti_min is not None and not fc_df.empty:
        breach_time = fc_df['ds'].iloc[min(tti_min, len(fc_df)-1)]
        fig.add_vline(x=breach_time, line_color="#ff0000", line_dash="solid",
                      annotation_text=f"⚡ Impact in {tti_min}m", annotation_position="top left")

    fig.update_layout(
        height=280,
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(13,17,23,1)',
        font=dict(color='white', size=11),
        xaxis=dict(title="", color='#888'),
        yaxis=dict(title="Utilisation (%)", range=[0, 105], color='#888'),
        legend=dict(orientation='h', y=1.05),
        margin=dict(l=50, r=20, t=30, b=30),
        title=dict(text=f"{hostname} / {interface}", font=dict(size=12), x=0.01)
    )
    return fig
```
