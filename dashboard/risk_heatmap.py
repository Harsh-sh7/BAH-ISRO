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
