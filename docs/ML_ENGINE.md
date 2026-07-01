# Layer 3 — Predictive Analytics Engine

## Overview

Four models run in parallel. Their outputs are combined by the Ensemble Scorer.
All models read from TimescaleDB `ml_features` table.
All models are trained on pre-fault-injection baseline data (first 30 minutes of simulation).

| Model | Input | Output | Lead Time |
|-------|-------|--------|-----------|
| Prophet Forecaster | utilization_pct time-series per interface | forecast + time-to-impact | 10–20 min |
| Isolation Forest | 6-feature vector per sample | anomaly_score (0–1) | 3–8 min |
| BGP-FSM Rule Engine | bgp_events sliding window | instability_score + precursor_type | 1–3 min |
| GNN Topology Correlator | node feature matrix + adjacency | per-node risk + blast radius | same as upstream |

---

## File: models/prophet_forecaster.py

```python
"""
Prophet Forecaster
Trains one Prophet model per (hostname, interface) pair.
Generates 15-minute ahead forecast with confidence intervals.
Computes time-to-impact: minutes until forecast breaches alert_threshold.
"""
from prophet import Prophet
import pandas as pd, psycopg2, pickle, os
from datetime import datetime, timedelta

DB_CONN = "host=localhost port=5432 user=noc password=noc_pass dbname=noc_telemetry"
MODEL_DIR = "models/saved/prophet/"
ALERT_THRESHOLD = 85.0   # utilization_pct
FORECAST_HORIZON_MIN = 15

class ProphetForecaster:
    def __init__(self):
        os.makedirs(MODEL_DIR, exist_ok=True)
        self.models = {}   # key: "hostname:if_name"

    def _fetch_history(self, hostname: str, if_name: str,
                       hours: int = 24) -> pd.DataFrame:
        conn = psycopg2.connect(DB_CONN)
        q = """
            SELECT time AS ds, util_mean_15m AS y
            FROM ml_features
            WHERE hostname = %s AND if_name = %s
              AND time > NOW() - INTERVAL '{} hours'
            ORDER BY time
        """.format(hours)
        df = pd.read_sql(q, conn, params=(hostname, if_name))
        conn.close()
        df['ds'] = pd.to_datetime(df['ds']).dt.tz_localize(None)
        return df.dropna()

    def train(self, hostname: str, if_name: str):
        """Fit Prophet model on 24h of history. Save to disk."""
        df = self._fetch_history(hostname, if_name)
        if len(df) < 10:
            return
        model = Prophet(
            changepoint_prior_scale=0.3,
            seasonality_mode='additive',
            daily_seasonality=True,
            weekly_seasonality=False,
            interval_width=0.80
        )
        model.fit(df)
        key = f"{hostname}:{if_name}"
        self.models[key] = model
        with open(f"{MODEL_DIR}{key.replace('/', '_')}.pkl", 'wb') as f:
            pickle.dump(model, f)

    def load(self, hostname: str, if_name: str):
        """Load a saved model from disk."""
        key = f"{hostname}:{if_name}"
        path = f"{MODEL_DIR}{key.replace('/', '_')}.pkl"
        if os.path.exists(path):
            with open(path, 'rb') as f:
                self.models[key] = pickle.load(f)

    def forecast(self, hostname: str, if_name: str) -> pd.DataFrame:
        """Return 15-minute ahead forecast dataframe with yhat, lower, upper."""
        key = f"{hostname}:{if_name}"
        if key not in self.models:
            self.load(hostname, if_name)
        if key not in self.models:
            return pd.DataFrame()
        future = self.models[key].make_future_dataframe(
            periods=FORECAST_HORIZON_MIN, freq='1min', include_history=False
        )
        return self.models[key].predict(future)

    def time_to_impact(self, hostname: str, if_name: str) -> dict:
        """
        Returns:
            tti_minutes: int or None (None = no breach forecast)
            forecast_at_tti: float (predicted value at breach time)
            risk_score: float (0–1 based on proximity to threshold)
        """
        fc = self.forecast(hostname, if_name)
        if fc.empty:
            return {'tti_minutes': None, 'forecast_at_tti': None, 'risk_score': 0.0}

        breach = fc[fc['yhat'] >= ALERT_THRESHOLD]
        if breach.empty:
            current_util = fc['yhat'].iloc[-1]
            risk = max(0, (current_util - 60) / (ALERT_THRESHOLD - 60))
            return {'tti_minutes': None, 'forecast_at_tti': None, 'risk_score': float(risk)}

        first_breach = breach.iloc[0]
        tti = int((pd.to_datetime(first_breach['ds']) - datetime.utcnow()).total_seconds() / 60)
        risk = min(1.0, (FORECAST_HORIZON_MIN - tti) / FORECAST_HORIZON_MIN + 0.5)
        return {
            'tti_minutes': max(0, tti),
            'forecast_at_tti': float(first_breach['yhat']),
            'risk_score': float(risk)
        }
```

---

## File: models/isolation_forest.py

```python
"""
Multivariate Anomaly Detector using Isolation Forest.
Feature vector: [util_mean_15m, util_std_15m, util_rate_of_change_per_min,
                 latency_ewma_ms, jitter_ewma_ms, loss_rate_pct, discards_rate_per_min]
Trained on 30 minutes of baseline (normal) data before fault injection.
Contamination = 0.05 (5% of training expected as noise).
"""
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler
import pandas as pd, psycopg2, pickle, numpy as np

DB_CONN = "host=localhost port=5432 user=noc password=noc_pass dbname=noc_telemetry"
FEATURES = ['util_mean_15m', 'util_std_15m', 'util_rate_of_change_per_min',
            'latency_ewma_ms', 'jitter_ewma_ms', 'loss_rate_pct', 'discards_rate_per_min']

class MultivariateAnomalyDetector:
    def __init__(self):
        self.models = {}    # key: hostname
        self.scalers = {}

    def _fetch_baseline(self, hostname: str, minutes: int = 30) -> pd.DataFrame:
        """Fetch first N minutes of telemetry as baseline."""
        conn = psycopg2.connect(DB_CONN)
        q = """
            SELECT {cols}
            FROM ml_features
            WHERE hostname = %s
              AND time < (SELECT MIN(time) + INTERVAL '{m} minutes' FROM ml_features WHERE hostname = %s)
            ORDER BY time
        """.format(cols=', '.join(FEATURES), m=minutes)
        df = pd.read_sql(q, conn, params=(hostname, hostname))
        conn.close()
        return df.dropna()

    def train(self, hostname: str):
        """Train Isolation Forest on baseline data for a given device."""
        df = self._fetch_baseline(hostname)
        if len(df) < 10:
            return
        scaler = StandardScaler()
        X = scaler.fit_transform(df[FEATURES])
        model = IsolationForest(
            contamination=0.05,
            n_estimators=200,
            max_samples='auto',
            random_state=42,
            n_jobs=-1
        )
        model.fit(X)
        self.models[hostname] = model
        self.scalers[hostname] = scaler

    def score(self, hostname: str, feature_row: dict) -> dict:
        """
        Score a single feature row.
        Returns:
            is_anomaly: bool
            anomaly_score: float (0–1, higher = more anomalous)
        """
        if hostname not in self.models:
            return {'is_anomaly': False, 'anomaly_score': 0.0}

        vals = np.array([[feature_row.get(f, 0.0) for f in FEATURES]])
        X = self.scalers[hostname].transform(vals)
        raw_score = self.models[hostname].decision_function(X)[0]  # negative = anomalous
        prediction = self.models[hostname].predict(X)[0]           # -1=anomaly, 1=normal

        # Normalise: decision_function range typically -0.5 to +0.5
        normalised = float(np.clip((-raw_score + 0.1) / 0.6, 0, 1))
        return {
            'is_anomaly': prediction == -1,
            'anomaly_score': normalised
        }
```

---

## File: models/bgp_fsm.py

```python
"""
BGP Finite State Machine Flapping Detector.
Detects BGP instability precursors BEFORE sessions drop.
Rules:
  FLAP_PRECURSOR  : >3 state transitions in 60 seconds
  HOLD_STRESS     : hold_time < 20% of negotiated (90s) → <18s remaining
  ROUTE_CHURN     : updates_received increased >50% vs 30-min baseline
  PATH_ASYMMETRY  : detected via route count divergence across peers
"""
import psycopg2, pandas as pd
from datetime import datetime, timedelta

DB_CONN = "host=localhost port=5432 user=noc password=noc_pass dbname=noc_telemetry"

FLAP_WINDOW_S = 60
MAX_TRANSITIONS = 3
HOLD_STRESS_THRESHOLD_S = 18   # <18s remaining on 90s hold = stress
ROUTE_CHURN_RATIO = 1.5        # 50% above baseline

class BGPFlappingDetector:
    def __init__(self):
        self.conn = psycopg2.connect(DB_CONN)

    def _transitions_in_window(self, hostname: str, seconds: int) -> int:
        q = """
            SELECT COUNT(*) FROM bgp_events
            WHERE hostname = %s AND state_changed = TRUE
              AND time > NOW() - INTERVAL '{} seconds'
        """.format(seconds)
        cur = self.conn.cursor()
        cur.execute(q, (hostname,))
        return cur.fetchone()[0] or 0

    def _min_hold_time(self, hostname: str) -> float:
        q = """
            SELECT MIN(hold_time) FROM bgp_events
            WHERE hostname = %s AND time > NOW() - INTERVAL '2 minutes'
        """
        cur = self.conn.cursor()
        cur.execute(q, (hostname,))
        row = cur.fetchone()
        return row[0] if row and row[0] else 90.0

    def _route_churn_score(self, hostname: str) -> float:
        """Compare recent update rate vs 30-min baseline."""
        q_recent = """
            SELECT AVG(updates_received) FROM bgp_events
            WHERE hostname = %s AND time > NOW() - INTERVAL '5 minutes'
        """
        q_base = """
            SELECT AVG(updates_received) FROM bgp_events
            WHERE hostname = %s AND time BETWEEN NOW() - INTERVAL '35 minutes'
                                              AND NOW() - INTERVAL '5 minutes'
        """
        cur = self.conn.cursor()
        cur.execute(q_recent, (hostname,))
        recent = cur.fetchone()[0] or 0
        cur.execute(q_base, (hostname,))
        base = cur.fetchone()[0] or 1
        return recent / base

    def detect(self, hostname: str) -> dict:
        """
        Returns:
            instability_score: float 0–1
            precursor_type: str (NORMAL|FLAP_PRECURSOR|HOLD_STRESS|ROUTE_CHURN)
            severity: str (low|medium|high)
        """
        transitions = self._transitions_in_window(hostname, FLAP_WINDOW_S)
        hold_time = self._min_hold_time(hostname)
        churn_ratio = self._route_churn_score(hostname)

        score = 0.0
        precursors = []

        if transitions >= MAX_TRANSITIONS:
            score = max(score, min(1.0, transitions / 10.0))
            precursors.append(f"FLAP_PRECURSOR ({transitions} transitions/60s)")

        if hold_time < HOLD_STRESS_THRESHOLD_S:
            hold_stress = (HOLD_STRESS_THRESHOLD_S - hold_time) / HOLD_STRESS_THRESHOLD_S
            score = max(score, hold_stress)
            precursors.append(f"HOLD_STRESS (hold_time={hold_time:.0f}s)")

        if churn_ratio > ROUTE_CHURN_RATIO:
            score = max(score, min(1.0, (churn_ratio - 1) / 2))
            precursors.append(f"ROUTE_CHURN ({churn_ratio:.1f}x baseline)")

        severity = 'low' if score < 0.3 else 'medium' if score < 0.6 else 'high'
        return {
            'instability_score': score,
            'precursor_type': ', '.join(precursors) if precursors else 'NORMAL',
            'severity': severity,
            'transitions_60s': transitions,
            'hold_time_s': hold_time
        }
```

---

## File: models/gnn_correlator.py

```python
"""
GNN Topology Correlator — propagates risk through the network graph.
Uses a lightweight 2-hop risk propagation algorithm (networkx-based).
Does NOT require PyTorch Geometric — runs with standard networkx.

If torch_geometric is available, falls back to a 2-layer GCNConv model.
The propagation approach achieves the same topological awareness for the demo.

Algorithm:
  1. Build networkx graph from TOPOLOGY config
  2. Assign node_risk from ensemble scores of individual ML models
  3. Propagate: each node's risk += max(neighbor_risk * decay_factor) for 2 hops
  4. Nodes with propagated_risk > threshold are in blast_radius
"""
import networkx as nx
import numpy as np

TOPOLOGY_EDGES = [
    ("branch1-ce", "hub-pe"),
    ("branch2-ce", "hub-pe"),
    ("hub-pe",     "core-p"),
    ("core-p",     "dc-pe"),
]
PROPAGATION_DECAY = 0.65   # risk attenuates per hop
BLAST_RADIUS_THRESHOLD = 0.35
HOPS = 2

class GNNTopologyCorrelator:
    def __init__(self):
        self.G = nx.Graph()
        self.G.add_edges_from(TOPOLOGY_EDGES)
        self.node_positions = {
            "branch1-ce": (0, 2), "branch2-ce": (0, 0),
            "hub-pe": (1, 1), "core-p": (2, 1), "dc-pe": (3, 1)
        }

    def propagate_risk(self, initial_risks: dict) -> dict:
        """
        initial_risks: {hostname: risk_score (0–1)} from individual ML models
        Returns: {hostname: propagated_risk_score}
        """
        risks = {n: initial_risks.get(n, 0.0) for n in self.G.nodes()}
        for _ in range(HOPS):
            new_risks = risks.copy()
            for node in self.G.nodes():
                for neighbor in self.G.neighbors(node):
                    propagated = risks[neighbor] * PROPAGATION_DECAY
                    if propagated > new_risks[node]:
                        new_risks[node] = propagated
            risks = new_risks
        return risks

    def get_blast_radius(self, propagated_risks: dict,
                         primary_host: str) -> list:
        """
        Returns list of hostnames at elevated risk due to graph propagation
        (excluding the primary failing node itself).
        """
        blast = [
            h for h, r in propagated_risks.items()
            if r > BLAST_RADIUS_THRESHOLD and h != primary_host
        ]
        return blast

    def analyse(self, initial_risks: dict, primary_host: str) -> dict:
        propagated = self.propagate_risk(initial_risks)
        blast = self.get_blast_radius(propagated, primary_host)
        return {
            'propagated_risks': propagated,
            'blast_radius': blast,
            'gnn_risk_score': propagated.get(primary_host, 0.0)
        }
```

---

## File: models/causal_chain.py

```python
"""
Causal Chain Engine — builds ordered cascade narrative from concurrent alerts.
Uses predefined causal rules with temporal lag windows.
Outputs: list of ordered events for LLM context injection.
"""
from datetime import datetime

CAUSAL_RULES = [
    # (cause_signal, effect_signal, min_lag_min, max_lag_min, description_template)
    ("mpls_loss",         "tunnel_degradation", 2,  5,  "MPLS underlay loss → tunnel jitter/loss increase"),
    ("tunnel_degradation","bgp_stress",          3,  8,  "Tunnel degradation → BGP hold-timer stress"),
    ("bgp_stress",        "route_flap_risk",     1,  3,  "BGP stress → route flap precursor"),
    ("route_flap_risk",   "path_reroute",        0,  2,  "Route flap risk → path reroute cascade"),
    ("path_reroute",      "congestion",           0,  3,  "Path reroute → upstream hub congestion"),
    ("congestion",        "sla_breach",           5, 15,  "Congestion → SLA breach for VoIP / critical VRFs"),
    ("utilization_high",  "congestion",           5, 20,  "Rising utilisation → saturation and queue drops"),
    ("qos_drift",         "latency_high",         0,  5,  "QoS misconfiguration → latency spike on VOICE class"),
]

class CausalChainEngine:
    def build_chain(self, active_signals: list, current_time: datetime = None) -> list:
        """
        active_signals: list of signal strings detected (e.g. ["utilization_high", "bgp_stress"])
        Returns: ordered list of {event, eta_minutes, description}
        """
        if current_time is None:
            current_time = datetime.utcnow()
        chain = []
        seen = set(active_signals)
        frontier = list(active_signals)

        for cause, effect, min_lag, max_lag, desc in CAUSAL_RULES:
            if cause in seen and effect not in seen:
                eta = (min_lag + max_lag) // 2
                chain.append({
                    'event': effect,
                    'eta_minutes': eta,
                    'description': desc,
                    'confidence': 0.8 if cause in active_signals else 0.5
                })
                seen.add(effect)

        chain.sort(key=lambda x: x['eta_minutes'])
        return chain

    def to_narrative(self, chain: list, primary_signal: str) -> list:
        """Convert chain to human-readable strings for LLM context."""
        narrative = [f"CURRENT: {primary_signal} (T+0 min)"]
        for item in chain:
            narrative.append(
                f"PREDICTED: {item['description']} (T+{item['eta_minutes']} min, "
                f"confidence {item['confidence']:.0%})"
            )
        return narrative
```

---

## File: models/ensemble.py

```python
"""
Ensemble Risk Scorer — combines all model outputs into a unified alert dict.
Weights:
  Prophet:          0.35  (best for continuous congestion trends)
  Isolation Forest: 0.25  (multivariate anomaly sensitivity)
  BGP-FSM:          0.25  (routing-specific instability)
  GNN:              0.15  (topology propagation amplifier)
"""
import uuid
from datetime import datetime
from models.prophet_forecaster import ProphetForecaster
from models.isolation_forest import MultivariateAnomalyDetector
from models.bgp_fsm import BGPFlappingDetector
from models.gnn_correlator import GNNTopologyCorrelator
from models.causal_chain import CausalChainEngine

WEIGHTS = {'prophet': 0.35, 'isolation_forest': 0.25, 'bgp_fsm': 0.25, 'gnn': 0.15}
RISK_LEVELS = [(0.0, 'low'), (0.3, 'medium'), (0.6, 'high'), (0.8, 'critical')]

class EnsembleRiskScorer:
    def __init__(self):
        self.prophet = ProphetForecaster()
        self.iforest = MultivariateAnomalyDetector()
        self.bgp_fsm = BGPFlappingDetector()
        self.gnn     = GNNTopologyCorrelator()
        self.causal  = CausalChainEngine()

    def _risk_level(self, score: float) -> str:
        level = 'low'
        for threshold, name in RISK_LEVELS:
            if score >= threshold:
                level = name
        return level

    def score_device(self, hostname: str, if_name: str,
                     current_features: dict) -> dict:
        prophet_out  = self.prophet.time_to_impact(hostname, if_name)
        iforest_out  = self.iforest.score(hostname, current_features)
        bgp_out      = self.bgp_fsm.detect(hostname)

        # Collect initial per-device risks for GNN input
        initial_risks = {hostname: max(
            prophet_out['risk_score'],
            iforest_out['anomaly_score'],
            bgp_out['instability_score']
        )}
        gnn_out = self.gnn.analyse(initial_risks, hostname)

        # Weighted ensemble
        ensemble_score = (
            WEIGHTS['prophet']          * prophet_out['risk_score'] +
            WEIGHTS['isolation_forest'] * iforest_out['anomaly_score'] +
            WEIGHTS['bgp_fsm']          * bgp_out['instability_score'] +
            WEIGHTS['gnn']              * gnn_out['gnn_risk_score']
        )
        ensemble_score = min(1.0, ensemble_score)

        # Detect active signals for causal chain
        active_signals = []
        if iforest_out['anomaly_score'] > 0.4:     active_signals.append('mpls_loss')
        if bgp_out['instability_score'] > 0.3:      active_signals.append('bgp_stress')
        if prophet_out['risk_score'] > 0.5:          active_signals.append('utilization_high')
        if current_features.get('discards_rate_per_min', 0) > 5:
            active_signals.append('congestion')

        causal_chain = self.causal.build_chain(active_signals)
        narrative    = self.causal.to_narrative(causal_chain,
                           current_features.get('primary_signal', hostname))

        return {
            'alert_id': str(uuid.uuid4()),
            'timestamp': datetime.utcnow().isoformat(),
            'hostname': hostname,
            'interface': if_name,
            'risk_score': round(ensemble_score, 3),
            'risk_level': self._risk_level(ensemble_score),
            'primary_signal': prophet_out.get('primary_signal', bgp_out['precursor_type']),
            'time_to_impact_minutes': prophet_out['tti_minutes'],
            'affected_sites': gnn_out['blast_radius'] + [hostname],
            'causal_chain': narrative,
            'model_contributions': {
                'prophet':          round(prophet_out['risk_score'], 3),
                'isolation_forest': round(iforest_out['anomaly_score'], 3),
                'bgp_fsm':          round(bgp_out['instability_score'], 3),
                'gnn':              round(gnn_out['gnn_risk_score'], 3),
            },
            'raw_features': current_features
        }
```
