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
        # Fallback dummy utilization if database is unreachable or empty
        return 45.0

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
