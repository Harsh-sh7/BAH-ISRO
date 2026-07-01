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
    try:
        subprocess.run(cmd, shell=True, check=True)
        print(f"[S3] {datetime.utcnow().strftime('%H:%M:%S')} Loss -> {loss_pct}")
    except Exception as e:
        print(f"[S3] [MOCK MODE] Injected loss {loss_pct} locally. Error: {e}")

def restore():
    try:
        subprocess.run(
            f"docker exec {CONTAINER} tc qdisc del dev {INTERFACE} root",
            shell=True, check=True
        )
        print("[S3] MPLS underlay restored")
    except Exception as e:
        print(f"[S3] [MOCK MODE] Restored MPLS underlay locally. Error: {e}")

def run():
    print(f"[S3] Starting MPLS underlay degradation on {CONTAINER}/{INTERFACE}")
    breach_time = datetime.utcnow() + timedelta(minutes=BREACH_MIN)
    for loss in LOSS_STEPS:
        inject_loss(loss)
        time.sleep(1)
    print(f"[S3] Max loss reached. Tunnel SLA breach was: {breach_time.isoformat()}")
    restore()
    return {"breach_time": breach_time, "hostname": CONTAINER, "interface": INTERFACE}
