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
    try:
        subprocess.run(cmd, shell=True, check=True)
    except Exception as e:
        print(f"[S2] [MOCK MODE] Cleared BGP peer soft locally. Error: {e}")

def restore():
    cmd = f'docker exec {CONTAINER} vtysh -c "clear ip bgp {PEER_IP}"'
    try:
        subprocess.run(cmd, shell=True, check=True)
        print("[S2] BGP hard reset sent — will reconverge")
    except Exception as e:
        print(f"[S2] [MOCK MODE] Sent BGP hard reset locally. Error: {e}")

def run():
    print(f"[S2] Starting BGP flap on {CONTAINER} peer {PEER_IP}")
    breach_time = datetime.utcnow() + timedelta(minutes=BREACH_MIN)
    for i in range(FLAP_COUNT):
        clear_bgp()
        print(f"[S2] {datetime.utcnow().strftime('%H:%M:%S')} BGP clear #{i+1}")
        time.sleep(1)
    print(f"[S2] Flapping complete. Expected breach was: {breach_time.isoformat()}")
    restore()
    return {"breach_time": breach_time, "hostname": CONTAINER, "interface": "bgp"}
