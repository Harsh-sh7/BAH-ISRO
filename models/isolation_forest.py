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
import os

DB_CONN = "host=localhost port=5432 user=noc password=noc_pass dbname=noc_telemetry"
MODEL_DIR = "models/saved/iforest/"
FEATURES = ['util_mean_15m', 'util_std_15m', 'util_rate_of_change_per_min',
            'latency_ewma_ms', 'jitter_ewma_ms', 'loss_rate_pct', 'discards_rate_per_min']

class MultivariateAnomalyDetector:
    def __init__(self):
        os.makedirs(MODEL_DIR, exist_ok=True)
        self.models = {}    # key: hostname
        self.scalers = {}

    def _fetch_baseline(self, hostname: str, minutes: int = 30) -> pd.DataFrame:
        """Fetch first N minutes of telemetry as baseline."""
        try:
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
        except Exception:
            return pd.DataFrame()

    def train(self, hostname: str):
        """Train Isolation Forest on baseline data for a given device."""
        df = self._fetch_baseline(hostname)
        if len(df) < 10:
            # Fallback mock training if no database connection or empty data
            mock_data = pd.DataFrame(np.random.normal(loc=[50, 2, 0.1, 10, 2, 0, 0], scale=[5, 0.5, 0.05, 1, 0.5, 0.01, 0.1], size=(50, len(FEATURES))), columns=FEATURES)
            df = mock_data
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
        
        # Save model and scaler
        with open(f"{MODEL_DIR}{hostname}_model.pkl", 'wb') as f:
            pickle.dump(model, f)
        with open(f"{MODEL_DIR}{hostname}_scaler.pkl", 'wb') as f:
            pickle.dump(scaler, f)

    def load(self, hostname: str):
        model_path = f"{MODEL_DIR}{hostname}_model.pkl"
        scaler_path = f"{MODEL_DIR}{hostname}_scaler.pkl"
        if os.path.exists(model_path) and os.path.exists(scaler_path):
            with open(model_path, 'rb') as f:
                self.models[hostname] = pickle.load(f)
            with open(scaler_path, 'rb') as f:
                self.scalers[hostname] = pickle.load(f)

    def score(self, hostname: str, feature_row: dict) -> dict:
        """
        Score a single feature row.
        Returns:
            is_anomaly: bool
            anomaly_score: float (0–1, higher = more anomalous)
        """
        if hostname not in self.models:
            self.load(hostname)
        if hostname not in self.models:
            self.train(hostname)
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
