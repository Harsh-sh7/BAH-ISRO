"""
Feature Engineering Pipeline
Runs every 30 seconds, reads raw telemetry from TimescaleDB,
computes derived features, writes to ml_features table.
"""
import psycopg2, pandas as pd, numpy as np
from datetime import datetime, timedelta

DB_CONN = "host=localhost port=5432 user=noc password=noc_pass dbname=noc_telemetry"

class FeatureEngineer:
    def __init__(self):
        self.conn = psycopg2.connect(DB_CONN)
        self.ewma_cache = {}   # hostname:if_name → {util, latency, jitter}
        self.EWMA_ALPHA = 0.2

    def fetch_raw(self, lookback_minutes=15) -> pd.DataFrame:
        """Fetch raw interface_metrics from last N minutes."""
        query = """
            SELECT time, hostname, if_name, bytes_out, if_speed_mbps,
                   discards_out, errors_out
            FROM interface_metrics
            WHERE time > NOW() - INTERVAL '{} minutes'
            ORDER BY hostname, if_name, time
        """.format(lookback_minutes)
        return pd.read_sql(query, self.conn)

    def compute_utilization(self, df: pd.DataFrame) -> pd.DataFrame:
        """Compute utilization_pct from byte deltas and interface speed."""
        df = df.sort_values(['hostname', 'if_name', 'time'])
        df['bytes_delta'] = df.groupby(['hostname', 'if_name'])['bytes_out'].diff()
        df['time_delta_s'] = df.groupby(['hostname', 'if_name'])['time'].diff().dt.total_seconds()
        # Avoid divide by zero
        df['utilization_pct'] = np.where(
            (df['time_delta_s'] > 0) & (df['if_speed_mbps'] > 0),
            (df['bytes_delta'] * 8) / df['time_delta_s'] / (df['if_speed_mbps'] * 1e6) * 100,
            0.0
        )
        df['utilization_pct'] = df['utilization_pct'].clip(0, 100)
        return df

    def rolling_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Per interface: mean, std, rate-of-change over 15-minute window."""
        grouped = df.groupby(['hostname', 'if_name'])
        features = []
        for (host, iface), grp in grouped:
            grp = grp.sort_values('time')
            util = grp['utilization_pct'].dropna()
            if len(util) < 3:
                continue
            features.append({
                'time': grp['time'].iloc[-1],
                'hostname': host,
                'if_name': iface,
                'util_mean_15m': util.mean(),
                'util_std_15m': util.std() if len(util) > 1 else 0.0,
                'util_rate_of_change_per_min': (util.iloc[-1] - util.iloc[0]) / 15.0,
                'discards_rate_per_min': grp['discards_out'].diff().mean() / 0.5 if len(grp) > 1 else 0.0,
            })
        return pd.DataFrame(features)

    def update_ewma(self, hostname: str, if_name: str,
                    util: float, latency: float, jitter: float) -> dict:
        """Update exponentially weighted moving averages."""
        key = f"{hostname}:{if_name}"
        if key not in self.ewma_cache:
            self.ewma_cache[key] = {'util': util, 'latency': latency, 'jitter': jitter}
        else:
            a = self.EWMA_ALPHA
            self.ewma_cache[key]['util']    = a * util    + (1-a) * self.ewma_cache[key]['util']
            self.ewma_cache[key]['latency'] = a * latency + (1-a) * self.ewma_cache[key]['latency']
            self.ewma_cache[key]['jitter']  = a * jitter  + (1-a) * self.ewma_cache[key]['jitter']
        return self.ewma_cache[key]

    def bgp_instability_score(self, hostname: str) -> dict:
        """Count BGP state transitions in last 60 minutes and compute hold stress."""
        query = """
            SELECT COUNT(*) FILTER (WHERE state_changed) as transitions,
                   AVG(hold_time) as avg_hold
            FROM bgp_events
            WHERE hostname = %s AND time > NOW() - INTERVAL '60 minutes'
        """
        cur = self.conn.cursor()
        cur.execute(query, (hostname,))
        row = cur.fetchone()
        transitions = row[0] or 0
        avg_hold = row[1] or 90
        hold_stress = max(0, (90 - avg_hold) / 90.0 * 100)
        return {'bgp_state_changes_1h': transitions, 'bgp_hold_stress_pct': hold_stress}

    def run_once(self):
        """Compute all features and write to ml_features table."""
        raw = self.fetch_raw()
        if raw.empty:
            return
        raw = self.compute_utilization(raw)
        features_df = self.rolling_features(raw)
        if features_df.empty:
            return
        rows = []
        for _, row in features_df.iterrows():
            bgp = self.bgp_instability_score(row['hostname'])
            ewma = self.update_ewma(row['hostname'], row['if_name'],
                                     row['util_mean_15m'], 0, 0)
            rows.append({**row.to_dict(), **bgp,
                         'util_ewma': ewma['util'],
                         'latency_ewma_ms': ewma['latency'],
                         'jitter_ewma_ms': ewma['jitter'],
                         'loss_rate_pct': 0.0, # Default / placeholder placeholder
                         'anomaly_flag': False})
        if rows:
            insert_df = pd.DataFrame(rows)
            # Use pandas to write to database
            from sqlalchemy import create_engine
            # Convert connection string for sqlalchemy
            engine = create_engine("postgresql+psycopg2://noc:noc_pass@localhost:5432/noc_telemetry")
            insert_df.to_sql('ml_features', engine, if_exists='append', index=False)

    def run_forever(self, interval_seconds=30):
        import time
        while True:
            try:
                self.run_once()
            except Exception as e:
                print(f"[FeatureEngineer] Error: {e}")
            time.sleep(interval_seconds)
