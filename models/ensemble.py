"""
Ensemble Risk Scorer — combines all model outputs into a unified alert dict.
Weights:
  Prophet:          0.35  (best for continuous congestion trends)
  Isolation Forest: 0.25  (multivariate anomaly sensitivity)
  BGP-FSM:          0.25  (routing-specific instability)
  GNN:              0.15  (topology propagation amplifier)
"""
import uuid
import psycopg2
from datetime import datetime
from models.prophet_forecaster import ProphetForecaster
from models.isolation_forest import MultivariateAnomalyDetector
from models.bgp_fsm import BGPFlappingDetector
from models.gnn_correlator import GNNTopologyCorrelator
from models.causal_chain import CausalChainEngine

WEIGHTS = {'prophet': 0.35, 'isolation_forest': 0.25, 'bgp_fsm': 0.25, 'gnn': 0.15}
RISK_LEVELS = [(0.0, 'low'), (0.3, 'medium'), (0.6, 'high'), (0.8, 'critical')]
DB_CONN = "host=localhost port=5432 user=noc password=noc_pass dbname=noc_telemetry"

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
        
        primary_sig = current_features.get('primary_signal') or prophet_out.get('primary_signal') or bgp_out.get('precursor_type') or f"{hostname} metric anomaly"
        narrative    = self.causal.to_narrative(causal_chain, primary_sig)

        alert_dict = {
            'alert_id': str(uuid.uuid4()),
            'timestamp': datetime.utcnow().isoformat(),
            'hostname': hostname,
            'interface': if_name,
            'risk_score': round(ensemble_score, 3),
            'risk_level': self._risk_level(ensemble_score),
            'primary_signal': primary_sig,
            'time_to_impact_minutes': prophet_out['tti_minutes'],
            'affected_sites': list(set(gnn_out['blast_radius'] + [hostname])),
            'causal_chain': narrative,
            'model_contributions': {
                'prophet':          round(prophet_out['risk_score'], 3),
                'isolation_forest': round(iforest_out['anomaly_score'], 3),
                'bgp_fsm':          round(bgp_out['instability_score'], 3),
                'gnn':              round(gnn_out['gnn_risk_score'], 3),
            },
            'raw_features': current_features
        }

        # Write to alerts table in DB (optional, try except)
        try:
            conn = psycopg2.connect(DB_CONN)
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO alerts (time, alert_id, hostname, interface, risk_score, risk_level,
                                    primary_signal, time_to_impact_minutes, affected_sites, causal_chain)
                VALUES (NOW(), %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                alert_dict['alert_id'],
                alert_dict['hostname'],
                alert_dict['interface'],
                alert_dict['risk_score'],
                alert_dict['risk_level'],
                alert_dict['primary_signal'],
                alert_dict['time_to_impact_minutes'],
                alert_dict['affected_sites'],
                alert_dict['causal_chain']
            ))
            conn.commit()
            conn.close()
        except Exception:
            pass

        return alert_dict
