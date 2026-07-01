# Fault Injection Scenarios & Validation

## Ground Truth Labels

Each scenario injects a fault at T+0. The ML engine must predict it BEFORE the SLA breach.
All scenario ground truth is written to TimescaleDB `alerts` table with `source='ground_truth'`.

| Scenario | Fault Type | Injection Method | SLA Breach Time | Required Lead Time |
|----------|-----------|-----------------|-----------------|-------------------|
| 1 | Progressive congestion | tc tbf rate reduction | T+22 min | ≥10 min |
| 2 | BGP route flap | vtysh clear bgp soft | T+1.5 min | ≥90 seconds |
| 3 | MPLS underlay loss | tc netem loss increment | T+15 min | ≥7 min |
| 4 | QoS policy drift | tc HTB misclassification | T+5 min | ≥2 min |

---

## File: scenarios/run_scenario.py

```python
"""
Scenario Orchestrator — runs a chosen scenario, records ground truth,
measures ML prediction lead time, and prints validation report.
"""
import time, json, uuid, psycopg2
from datetime import datetime
from scenarios.scenario1_congestion   import run as s1
from scenarios.scenario2_bgp_flap     import run as s2
from scenarios.scenario3_mpls_failure import run as s3
from scenarios.scenario4_policy_drift import run as s4
from models.ensemble import EnsembleRiskScorer

DB_CONN = "host=localhost port=5432 user=noc password=noc_pass dbname=noc_telemetry"

SCENARIOS = {"1": s1, "2": s2, "3": s3, "4": s4}

def record_ground_truth(scenario_id: str, fault_type: str, hostname: str,
                        interface: str, expected_breach_min: int):
    conn = psycopg2.connect(DB_CONN)
    cur  = conn.cursor()
    cur.execute("""
        INSERT INTO alerts (time, alert_id, hostname, interface, risk_score,
                            risk_level, primary_signal, time_to_impact_minutes,
                            affected_sites, causal_chain)
        VALUES (NOW(), %s, %s, %s, 1.0, 'ground_truth', %s, %s, %s, %s)
    """, (
        str(uuid.uuid4()), hostname, interface,
        f"GROUND_TRUTH: Scenario {scenario_id} — {fault_type}",
        expected_breach_min,
        [hostname],
        [f"Fault injected at T+0, SLA breach expected at T+{expected_breach_min} min"]
    ))
    conn.commit()
    conn.close()

def measure_lead_time(hostname: str, interface: str, breach_time: datetime,
                      poll_interval_s: int = 30) -> dict:
    """Poll ensemble scorer until risk > 0.5, record lead time vs breach_time."""
    scorer    = EnsembleRiskScorer()
    start     = datetime.utcnow()
    detected  = None

    while (datetime.utcnow() - start).seconds < 1800:  # 30 min max
        result = scorer.score_device(hostname, interface, {})
        if result['risk_score'] > 0.5 and detected is None:
            detected = datetime.utcnow()
            break
        time.sleep(poll_interval_s)

    if detected is None:
        return {"detected": False, "lead_time_minutes": None}

    lead_time = (breach_time - detected).total_seconds() / 60
    return {
        "detected": True,
        "detected_at": detected.isoformat(),
        "lead_time_minutes": round(lead_time, 1),
        "risk_score_at_detection": result['risk_score'],
        "model_contributions": result['model_contributions']
    }

def print_validation_report(scenario_id: str, result: dict):
    print(f"\n{'='*60}")
    print(f"VALIDATION REPORT — Scenario {scenario_id}")
    print(f"{'='*60}")
    print(f"Detected:              {result.get('detected')}")
    print(f"Lead time:             {result.get('lead_time_minutes')} minutes")
    print(f"Risk score at detect:  {result.get('risk_score_at_detection')}")
    print(f"Model contributions:   {json.dumps(result.get('model_contributions',{}), indent=2)}")
    print(f"{'='*60}\n")

if __name__ == "__main__":
    import sys
    sid = sys.argv[1] if len(sys.argv) > 1 else "1"
    if sid not in SCENARIOS:
        print(f"Usage: python run_scenario.py [1|2|3|4]")
        sys.exit(1)
    SCENARIOS[sid]()
```

---

## File: scenarios/scenario1_congestion.py

```python
"""
Scenario 1 — Progressive Hub-Spoke Congestion Buildup
Target: hub-pe eth1 (Branch-1 uplink, 1 Gbps)
Method: tc TBF rate limiter stepped down every 2 minutes
Fault injects at T+0. SLA breach expected at T+22 min (>85% utilisation).
Expected: Prophet detects trend at T+10 (12-min lead time minimum).
"""
import subprocess, time
from datetime import datetime, timedelta

CONTAINER   = "hub-pe"
INTERFACE   = "eth1"
RATES       = ["950mbit", "800mbit", "600mbit", "400mbit", "200mbit", "100mbit"]
STEP_SEC    = 120   # 2 minutes per step
BREACH_MIN  = 22

def inject_rate(rate: str):
    cmd = (f"docker exec {CONTAINER} tc qdisc replace dev {INTERFACE} "
           f"root tbf rate {rate} burst 64kb latency 400ms")
    subprocess.run(cmd, shell=True, check=True)
    print(f"[S1] {datetime.utcnow().strftime('%H:%M:%S')} Rate → {rate}")

def restore():
    subprocess.run(
        f"docker exec {CONTAINER} tc qdisc del dev {INTERFACE} root",
        shell=True
    )
    print("[S1] Interface rate restored")

def run():
    print(f"[S1] Starting progressive congestion on {CONTAINER}/{INTERFACE}")
    breach_time = datetime.utcnow() + timedelta(minutes=BREACH_MIN)
    for rate in RATES:
        inject_rate(rate)
        time.sleep(STEP_SEC)
    print(f"[S1] Full saturation reached. Breach time was: {breach_time.isoformat()}")
    time.sleep(300)
    restore()
    return {"breach_time": breach_time, "hostname": CONTAINER, "interface": INTERFACE}
```

---

## File: scenarios/scenario2_bgp_flap.py

```python
"""
Scenario 2 — BGP Route Flap Cascade
Target: hub-pe BGP session to branch1-ce (peer 10.0.0.1)
Method: vtysh clear bgp soft every 15 seconds for 3 minutes
BGP precursor (HOLD_STRESS) expected at T+0:30.
Full session drop at T+1:30.
Expected: BGP-FSM detects at T+0:30 (≥60-second lead time).
"""
import subprocess, time
from datetime import datetime, timedelta

CONTAINER   = "hub-pe"
PEER_IP     = "10.0.0.1"
FLAP_COUNT  = 12
INTERVAL_S  = 15
BREACH_MIN  = 1.5

def clear_bgp():
    cmd = f'docker exec {CONTAINER} vtysh -c "clear ip bgp {PEER_IP} soft"'
    subprocess.run(cmd, shell=True)

def restore():
    # BGP will reconverge naturally; optionally reset timers
    cmd = f'docker exec {CONTAINER} vtysh -c "clear ip bgp {PEER_IP}"'
    subprocess.run(cmd, shell=True)
    print("[S2] BGP hard reset sent — will reconverge")

def run():
    print(f"[S2] Starting BGP flap on {CONTAINER} peer {PEER_IP}")
    breach_time = datetime.utcnow() + timedelta(minutes=BREACH_MIN)
    for i in range(FLAP_COUNT):
        clear_bgp()
        print(f"[S2] {datetime.utcnow().strftime('%H:%M:%S')} BGP clear #{i+1}")
        time.sleep(INTERVAL_S)
    print(f"[S2] Flapping complete. Expected breach was: {breach_time.isoformat()}")
    time.sleep(120)
    restore()
    return {"breach_time": breach_time, "hostname": CONTAINER, "interface": "bgp"}
```

---

## File: scenarios/scenario3_mpls_failure.py

```python
"""
Scenario 3 — MPLS Underlay Packet Loss + Tunnel Degradation
Target: core-p eth2 (core-p → dc-pe link)
Method: tc netem incremental loss 0.1% → 0.5% → 2% → 5% → 10%
Tunnel jitter SLA breach expected at T+15 min.
Expected: Isolation Forest detects multivariate anomaly at T+8 (7-min lead).
GNN propagates risk to all upstream nodes within 1 poll cycle.
"""
import subprocess, time
from datetime import datetime, timedelta

CONTAINER   = "core-p"
INTERFACE   = "eth2"
LOSS_STEPS  = ["0.1%", "0.5%", "2%", "5%", "10%"]
STEP_SEC    = 180   # 3 minutes per step
BREACH_MIN  = 15

def inject_loss(loss_pct: str, delay_ms: int = 5, jitter_ms: int = 2):
    cmd = (f"docker exec {CONTAINER} tc qdisc replace dev {INTERFACE} "
           f"root netem loss {loss_pct} delay {delay_ms}ms {jitter_ms}ms")
    subprocess.run(cmd, shell=True, check=True)
    print(f"[S3] {datetime.utcnow().strftime('%H:%M:%S')} Loss → {loss_pct}")

def restore():
    subprocess.run(
        f"docker exec {CONTAINER} tc qdisc del dev {INTERFACE} root",
        shell=True
    )
    print("[S3] MPLS underlay restored")

def run():
    print(f"[S3] Starting MPLS underlay degradation on {CONTAINER}/{INTERFACE}")
    breach_time = datetime.utcnow() + timedelta(minutes=BREACH_MIN)
    for loss in LOSS_STEPS:
        inject_loss(loss)
        time.sleep(STEP_SEC)
    print(f"[S3] Max loss reached. Tunnel SLA breach was: {breach_time.isoformat()}")
    time.sleep(300)
    restore()
    return {"breach_time": breach_time, "hostname": CONTAINER, "interface": INTERFACE}
```

---

## File: scenarios/scenario4_policy_drift.py

```python
"""
Scenario 4 — QoS Policy Drift (DSCP Misconfiguration)
Target: hub-pe eth3 (core uplink)
Method: tc HTB assigns DSCP EF (VOICE) traffic to low-bandwidth class
VoIP latency SLA breach expected at T+5 min.
Isolation Forest detects anomaly (latency spike on VOICE, DATA unaffected) at T+2.
Unique signal: only latency_ewma increases while utilisation_pct stays normal.
"""
import subprocess, time
from datetime import datetime, timedelta

CONTAINER   = "hub-pe"
INTERFACE   = "eth3"
BREACH_MIN  = 5

INJECT_CMDS = [
    "tc qdisc add dev eth3 root handle 1: htb default 30",
    "tc class add dev eth3 parent 1: classid 1:1 htb rate 10000mbit ceil 10000mbit",
    "tc class add dev eth3 parent 1:1 classid 1:10 htb rate 50mbit ceil 100mbit",    # VOICE — severely limited
    "tc class add dev eth3 parent 1:1 classid 1:30 htb rate 9900mbit ceil 10000mbit", # default — gets everything
    "tc filter add dev eth3 protocol ip parent 1:0 prio 1 u32 match ip dsfield 0xb8 0xff flowid 1:10",
]

def inject():
    for cmd in INJECT_CMDS:
        subprocess.run(f"docker exec {CONTAINER} {cmd}", shell=True, check=True)
    print(f"[S4] {datetime.utcnow().strftime('%H:%M:%S')} QoS drift injected — VOICE limited to 50Mbit")

def restore():
    subprocess.run(
        f"docker exec {CONTAINER} tc qdisc del dev {INTERFACE} root",
        shell=True
    )
    print("[S4] QoS policy restored")

def run():
    print(f"[S4] Injecting QoS policy drift on {CONTAINER}/{INTERFACE}")
    breach_time = datetime.utcnow() + timedelta(minutes=BREACH_MIN)
    inject()
    print(f"[S4] Drift active. VoIP SLA breach expected at: {breach_time.isoformat()}")
    time.sleep(600)
    restore()
    return {"breach_time": breach_time, "hostname": CONTAINER, "interface": INTERFACE}
```

---

## Validation Metrics to Record

For each scenario, capture in `validation_results.md`:

```markdown
| Metric | S1 Congestion | S2 BGP Flap | S3 MPLS Loss | S4 QoS Drift |
|--------|--------------|-------------|--------------|--------------|
| Fault injected at | T+0 | T+0 | T+0 | T+0 |
| SLA breach at | T+22m | T+1.5m | T+15m | T+5m |
| First ML alert at | T+? | T+? | T+? | T+? |
| Lead time | ? min | ? sec | ? min | ? min |
| Risk score at alert | ? | ? | ? | ? |
| Primary model that fired | Prophet | BGP-FSM | Isolation Forest | Isolation Forest |
| LLM response valid JSON | Yes/No | Yes/No | Yes/No | Yes/No |
| Signals cited in context | Yes/No | Yes/No | Yes/No | Yes/No |
| Recommended action correct | Yes/No | Yes/No | Yes/No | Yes/No |
```

## Air-Gap Compliance Test

```python
# tests/test_airgap_compliance.py
import socket, pytest

BLOCKED_ENDPOINTS = [
    ("api.anthropic.com", 443),
    ("api.openai.com", 443),
    ("huggingface.co", 443),
    ("pypi.org", 443),
    ("8.8.8.8", 53),
    ("1.1.1.1", 53),
]

@pytest.mark.parametrize("host,port", BLOCKED_ENDPOINTS)
def test_no_outbound_connection(host, port):
    """All external endpoints must be unreachable during runtime."""
    with pytest.raises((ConnectionRefusedError, OSError, TimeoutError)):
        sock = socket.create_connection((host, port), timeout=3)
        sock.close()
        pytest.fail(f"Connected to {host}:{port} — AIR-GAP VIOLATED")
```
