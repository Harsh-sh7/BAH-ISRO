"""
Fault Injector — introduces network degradation into Containerlab nodes.
Uses tc netem (Linux traffic control) and FRR vtysh CLI.
Each scenario has inject() and restore() methods.
"""
import subprocess, time

def _tc(container: str, interface: str, cmd: str):
    """Run a tc command inside a container."""
    subprocess.run(f"docker exec {container} {cmd}", shell=True, check=True)

def _vtysh(container: str, frr_cmd: str):
    """Run a vtysh command inside a container."""
    subprocess.run(f'docker exec {container} vtysh -c "{frr_cmd}"', shell=True, check=True)

class Scenario1ProgressiveCongestion:
    """Gradually saturate the hub-pe → branch1-ce link over 22 minutes."""
    TARGET_CONTAINER = "hub-pe"
    TARGET_IFACE = "eth1"

    def inject(self, step_interval_seconds=120):
        rates = ["900mbit", "700mbit", "500mbit", "300mbit", "150mbit", "80mbit"]
        for rate in rates:
            _tc(self.TARGET_CONTAINER, self.TARGET_IFACE,
                f"tc qdisc replace dev {self.TARGET_IFACE} root tbf rate {rate} burst 32kbit latency 400ms")
            print(f"[S1] Rate limited to {rate}")
            time.sleep(step_interval_seconds)

    def restore(self):
        try:
            _tc(self.TARGET_CONTAINER, self.TARGET_IFACE,
                f"tc qdisc del dev {self.TARGET_IFACE} root")
        except Exception:
            pass
        print("[S1] Restored")

class Scenario2BGPFlap:
    """Flap BGP peer between hub-pe and branch1-ce every 15 seconds."""
    TARGET_CONTAINER = "hub-pe"
    PEER_IP = "10.0.0.1"

    def inject(self, flap_count=12, interval_seconds=15):
        for i in range(flap_count):
            _vtysh(self.TARGET_CONTAINER, f"clear ip bgp {self.PEER_IP} soft")
            print(f"[S2] BGP clear #{i+1} sent to {self.PEER_IP}")
            time.sleep(interval_seconds)

    def restore(self):
        print("[S2] BGP will reconverge naturally")

class Scenario3MPLSUnderlayFailure:
    """Progressively increase packet loss on core-p → dc-pe link."""
    TARGET_CONTAINER = "core-p"
    TARGET_IFACE = "eth2"

    def inject(self, step_interval_seconds=300):
        loss_steps = ["0.1%", "0.5%", "2%", "5%", "10%"]
        for loss in loss_steps:
            _tc(self.TARGET_CONTAINER, self.TARGET_IFACE,
                f"tc qdisc replace dev {self.TARGET_IFACE} root netem loss {loss} delay 5ms 2ms")
            print(f"[S3] Loss set to {loss}")
            time.sleep(step_interval_seconds)

    def restore(self):
        try:
            _tc(self.TARGET_CONTAINER, self.TARGET_IFACE,
                f"tc qdisc del dev {self.TARGET_IFACE} root")
        except Exception:
            pass
        print("[S3] Restored")

class Scenario4PolicyDrift:
    """Misconfigure QoS: redirect VOICE traffic to best-effort queue on hub-pe."""
    TARGET_CONTAINER = "hub-pe"
    TARGET_IFACE = "eth3"

    def inject(self):
        # Add HTB qdisc with wrong class assignment for DSCP EF (VOICE)
        cmds = [
            f"tc qdisc add dev {self.TARGET_IFACE} root handle 1: htb default 30",
            f"tc class add dev {self.TARGET_IFACE} parent 1: classid 1:1 htb rate 1000mbit",
            f"tc class add dev {self.TARGET_IFACE} parent 1:1 classid 1:10 htb rate 50mbit",   # VOICE: wrong low rate
            f"tc class add dev {self.TARGET_IFACE} parent 1:1 classid 1:30 htb rate 950mbit",  # Default: gets all bandwidth
            f"tc filter add dev {self.TARGET_IFACE} protocol ip parent 1:0 prio 1 u32 match ip dsfield 0xb8 0xff flowid 1:10",
        ]
        for cmd in cmds:
            _tc(self.TARGET_CONTAINER, self.TARGET_IFACE, cmd)
        print("[S4] QoS policy drift injected — VOICE traffic rate-limited to 50mbit")

    def restore(self):
        try:
            _tc(self.TARGET_CONTAINER, self.TARGET_IFACE,
                f"tc qdisc del dev {self.TARGET_IFACE} root")
        except Exception:
            pass
        print("[S4] QoS policy restored")
