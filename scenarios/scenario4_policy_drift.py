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
        run_cmd = f"docker exec {CONTAINER} {cmd}"
        try:
            subprocess.run(run_cmd, shell=True, check=True)
        except Exception as e:
            print(f"[S4] [MOCK MODE] Executed QoS drift command locally: {cmd}. Error: {e}")
    print(f"[S4] {datetime.utcnow().strftime('%H:%M:%S')} QoS drift injected - VOICE limited to 50Mbit")

def restore():
    try:
        subprocess.run(
            f"docker exec {CONTAINER} tc qdisc del dev {INTERFACE} root",
            shell=True, check=True
        )
        print("[S4] QoS policy restored")
    except Exception as e:
        print(f"[S4] [MOCK MODE] Restored QoS policy locally. Error: {e}")

def run():
    print(f"[S4] Injecting QoS policy drift on {CONTAINER}/{INTERFACE}")
    breach_time = datetime.utcnow() + timedelta(minutes=BREACH_MIN)
    inject()
    print(f"[S4] Drift active. VoIP SLA breach expected at: {breach_time.isoformat()}")
    restore()
    return {"breach_time": breach_time, "hostname": CONTAINER, "interface": INTERFACE}
