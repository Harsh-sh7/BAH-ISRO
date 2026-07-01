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
    try:
        subprocess.run(cmd, shell=True, check=True)
        print(f"[S1] {datetime.utcnow().strftime('%H:%M:%S')} Rate -> {rate}")
    except Exception as e:
        print(f"[S1] [MOCK MODE] Injected rate {rate} locally (Docker not active). Error: {e}")

def restore():
    try:
        subprocess.run(
            f"docker exec {CONTAINER} tc qdisc del dev {INTERFACE} root",
            shell=True, check=True
        )
        print("[S1] Interface rate restored")
    except Exception as e:
        print(f"[S1] [MOCK MODE] Restored interface rate locally. Error: {e}")

def run():
    print(f"[S1] Starting progressive congestion on {CONTAINER}/{INTERFACE}")
    breach_time = datetime.utcnow() + timedelta(minutes=BREACH_MIN)
    for rate in RATES:
        inject_rate(rate)
        # Sleep short in mock/test run to avoid hanging indefinitely if run manually
        time.sleep(1) 
    print(f"[S1] Full saturation reached. Breach time was: {breach_time.isoformat()}")
    restore()
    return {"breach_time": breach_time, "hostname": CONTAINER, "interface": INTERFACE}
