import pytest
from models.prophet_forecaster import ProphetForecaster
from models.isolation_forest import MultivariateAnomalyDetector
from models.bgp_fsm import BGPFlappingDetector
from models.gnn_correlator import GNNTopologyCorrelator
from models.ensemble import EnsembleRiskScorer

def test_prophet_forecaster_tti():
    forecaster = ProphetForecaster()
    # Should work and return risk score and tti dict
    tti = forecaster.time_to_impact("hub-pe", "eth1")
    assert "tti_minutes" in tti
    assert "risk_score" in tti

def test_isolation_forest_anomaly():
    detector = MultivariateAnomalyDetector()
    detector.train("hub-pe")
    res = detector.score("hub-pe", {
        'util_mean_15m': 90.0,
        'util_std_15m': 5.0,
        'util_rate_of_change_per_min': 2.0,
        'latency_ewma_ms': 10.0,
        'jitter_ewma_ms': 2.0,
        'loss_rate_pct': 0.0,
        'discards_rate_per_min': 10
    })
    assert "anomaly_score" in res
    assert "is_anomaly" in res

def test_bgp_flap_detector():
    detector = BGPFlappingDetector()
    res = detector.detect("hub-pe")
    assert "instability_score" in res
    assert "precursor_type" in res

def test_gnn_correlator():
    correlator = GNNTopologyCorrelator()
    risks = {"hub-pe": 0.8}
    res = correlator.analyse(risks, "hub-pe")
    assert "blast_radius" in res
    assert "dc-pe" in res["blast_radius"] or "core-p" in res["blast_radius"] or "branch1-ce" in res["blast_radius"]

def test_ensemble_scorer():
    scorer = EnsembleRiskScorer()
    alert = scorer.score_device("hub-pe", "eth1", {
        'util_mean_15m': 75.0,
        'util_std_15m': 2.0,
        'util_rate_of_change_per_min': 1.0,
        'latency_ewma_ms': 10.0,
        'jitter_ewma_ms': 2.0,
        'loss_rate_pct': 0.0,
        'discards_rate_per_min': 4
    })
    assert "alert_id" in alert
    assert alert["risk_score"] >= 0
