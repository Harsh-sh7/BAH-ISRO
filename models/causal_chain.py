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
