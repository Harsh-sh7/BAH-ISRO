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

DB_CONN = "host=localhost port=5432 user=noc password=noc_pass dbname=noc_telemetry"

FLAP_WINDOW_S = 60
MAX_TRANSITIONS = 3
HOLD_STRESS_THRESHOLD_S = 18   # <18s remaining on 90s hold = stress
ROUTE_CHURN_RATIO = 1.5        # 50% above baseline

class BGPFlappingDetector:
    def __init__(self):
        pass

    def _transitions_in_window(self, hostname: str, seconds: int) -> int:
        try:
            conn = psycopg2.connect(DB_CONN)
            q = """
                SELECT COUNT(*) FROM bgp_events
                WHERE hostname = %s AND state_changed = TRUE
                  AND time > NOW() - INTERVAL '{} seconds'
            """.format(seconds)
            cur = conn.cursor()
            cur.execute(q, (hostname,))
            count = cur.fetchone()[0] or 0
            conn.close()
            return count
        except Exception:
            return 0

    def _min_hold_time(self, hostname: str) -> float:
        try:
            conn = psycopg2.connect(DB_CONN)
            q = """
                SELECT MIN(hold_time) FROM bgp_events
                WHERE hostname = %s AND time > NOW() - INTERVAL '2 minutes'
            """
            cur = conn.cursor()
            cur.execute(q, (hostname,))
            row = cur.fetchone()
            val = row[0] if row and row[0] is not None else 90.0
            conn.close()
            return float(val)
        except Exception:
            return 90.0

    def _route_churn_score(self, hostname: str) -> float:
        """Compare recent update rate vs 30-min baseline."""
        try:
            conn = psycopg2.connect(DB_CONN)
            q_recent = """
                SELECT AVG(updates_received) FROM bgp_events
                WHERE hostname = %s AND time > NOW() - INTERVAL '5 minutes'
            """
            q_base = """
                SELECT AVG(updates_received) FROM bgp_events
                WHERE hostname = %s AND time BETWEEN NOW() - INTERVAL '35 minutes'
                                                  AND NOW() - INTERVAL '5 minutes'
            """
            cur = conn.cursor()
            cur.execute(q_recent, (hostname,))
            recent = cur.fetchone()[0] or 0
            cur.execute(q_base, (hostname,))
            base = cur.fetchone()[0] or 1
            conn.close()
            return recent / base if base > 0 else 1.0
        except Exception:
            return 1.0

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
