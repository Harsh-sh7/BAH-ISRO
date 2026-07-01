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
