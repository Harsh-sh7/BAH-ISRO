"""
Alert Queue Component — displays active alerts in a list.
Queries from TimescaleDB alerts table.
"""
import streamlit as st
import psycopg2
import pandas as pd
from datetime import datetime, timedelta

DB_CONN = "host=localhost port=5432 user=noc password=noc_pass dbname=noc_telemetry"

def get_active_alerts() -> list:
    """Fetch active alerts from DB, or fallback to mock list if offline."""
    try:
        conn = psycopg2.connect(DB_CONN)
        q = """
            SELECT time, alert_id, hostname, interface, risk_score, risk_level,
                   primary_signal, time_to_impact_minutes, affected_sites, causal_chain, raw_features
            FROM alerts
            WHERE time > NOW() - INTERVAL '1 hour'
            ORDER BY risk_score DESC, time DESC
        """
        # Read using pandas to simplify conversion of list types
        df = pd.read_sql(q, conn)
        conn.close()
        
        alerts = []
        for _, row in df.iterrows():
            alerts.append({
                'alert_id': row['alert_id'],
                'time': row['time'].isoformat(),
                'hostname': row['hostname'],
                'interface': row['interface'],
                'risk_score': float(row['risk_score']),
                'risk_level': row['risk_level'],
                'primary_signal': row['primary_signal'],
                'time_to_impact_minutes': int(row['time_to_impact_minutes']) if pd.notnull(row['time_to_impact_minutes']) else None,
                'affected_sites': row['affected_sites'] if isinstance(row['affected_sites'], list) else [],
                'causal_chain': row['causal_chain'] if isinstance(row['causal_chain'], list) else [],
                'raw_features': row['raw_features'] if isinstance(row['raw_features'], dict) else {}
            })
        return alerts
    except Exception:
        # Offline mock data for UI testing
        return [
            {
                'alert_id': 'mock-alert-1',
                'time': datetime.utcnow().isoformat(),
                'hostname': 'hub-pe',
                'interface': 'eth1',
                'risk_score': 0.87,
                'risk_level': 'critical',
                'primary_signal': 'utilization_pct trending to 91% in 11 min',
                'time_to_impact_minutes': 11,
                'affected_sites': ['branch1-ce', 'branch2-ce', 'hub-pe'],
                'causal_chain': [
                    "hub-pe eth1 utilisation at 78% and climbing (T+0)",
                    "Prophet forecast: 91% in 11 min (T+11)",
                    "GNN blast radius: branch1-ce, branch2-ce at secondary risk (T+11)",
                    "VoIP and data VPNs on affected VRF (T+12)"
                ],
                'model_contributions': {'prophet': 0.82, 'isolation_forest': 0.61, 'bgp_fsm': 0.12, 'gnn': 0.74},
                'raw_features': {'utilization_pct': 78.3, 'util_rate_of_change_per_min': 1.2, 'latency_ms': 24.1, 'jitter_ms': 3.4, 'loss_pct': 0.02, 'discards_rate_per_min': 12}
            },
            {
                'alert_id': 'mock-alert-2',
                'time': (datetime.utcnow() - timedelta(minutes=5)).isoformat(),
                'hostname': 'branch1-ce',
                'interface': 'bgp',
                'risk_score': 0.64,
                'risk_level': 'high',
                'primary_signal': 'ROUTE_CHURN (1.7x baseline)',
                'time_to_impact_minutes': 4,
                'affected_sites': ['branch1-ce'],
                'causal_chain': [
                    "BGP updates rate spiked to 1.7x normal baseline (T-5)",
                    "BGP peer hold_time dropped below 18 seconds (T-2)",
                    "BGP route flap imminent on branch1-ce (T+4)"
                ],
                'model_contributions': {'prophet': 0.1, 'isolation_forest': 0.35, 'bgp_fsm': 0.72, 'gnn': 0.15},
                'raw_features': {'bgp_hold_stress_pct': 80.0, 'bgp_state_changes_1h': 2}
            }
        ]

def render_alert_queue(alerts: list) -> dict:
    """Render the active alerts queue in Streamlit and return the selected alert."""
    if not alerts:
        st.info("No active alerts detected in the last hour.")
        return None

    # Let operator select an alert to view details
    alert_options = [f"[{a['risk_level'].upper()}] {a['hostname']} - {a['primary_signal']} (Score: {a['risk_score']})" for a in alerts]
    selected_idx = st.selectbox("Select alert to analyze", range(len(alert_options)), format_func=lambda i: alert_options[i])
    
    selected_alert = alerts[selected_idx]
    
    # Render alert summary cards
    for idx, alert in enumerate(alerts):
        bg_color = "#3a1f1f" if alert['risk_level'] == 'critical' else "#3a2f1f" if alert['risk_level'] == 'high' else "#1f2f1f"
        border_color = "#ff3333" if alert['risk_level'] == 'critical' else "#ffaa00" if alert['risk_level'] == 'high' else "#00cc66"
        
        # Highlight the selected card
        highlight_style = "border-width:2px; box-shadow: 0 0 10px " + border_color if idx == selected_idx else "border-width:1px;"
        
        st.markdown(f"""
            <div style='background:{bg_color}; padding:10px 15px; border:1px solid {border_color}; 
                        border-radius:6px; margin-bottom:8px; {highlight_style}'>
                <div style='float:right; font-weight:600; color:{border_color}'>{alert['risk_level'].upper()} ({alert['risk_score']})</div>
                <div style='font-weight:600; color:white;'>{alert['hostname']} / {alert['interface']}</div>
                <div style='font-size:12px; color:#ccc; margin-top:4px;'>{alert['primary_signal']}</div>
            </div>
        """, unsafe_allow_html=True)
        
    return selected_alert
