# Layer 1 — Network Simulation

## Tool: Containerlab

Containerlab is used instead of GNS3 because:
- Docker-native: every node is a container, reproducible in seconds
- FRRouting image ships with full MPLS, BGP, OSPF, LDP support
- tc netem works natively on container veth interfaces for fault injection
- No GUI required — everything is config-as-code in topology.yaml

---

## File: simulation/topology.yaml

```yaml
name: noc-mpls

mgmt:
  network: mgmt
  ipv4-subnet: 172.20.0.0/24

topology:
  nodes:
    branch1-ce:
      kind: linux
      image: frrouting/frr:latest
      mgmt-ipv4: 172.20.0.2
      binds:
        - configs/branch1-ce/frr.conf:/etc/frr/frr.conf
        - configs/branch1-ce/daemons:/etc/frr/daemons
        - configs/branch1-ce/snmpd.conf:/etc/snmp/snmpd.conf
        - configs/branch1-ce/startup.sh:/startup.sh
      exec:
        - bash /startup.sh

    branch2-ce:
      kind: linux
      image: frrouting/frr:latest
      mgmt-ipv4: 172.20.0.3
      binds:
        - configs/branch2-ce/frr.conf:/etc/frr/frr.conf
        - configs/branch2-ce/daemons:/etc/frr/daemons
        - configs/branch2-ce/snmpd.conf:/etc/snmp/snmpd.conf
        - configs/branch2-ce/startup.sh:/startup.sh
      exec:
        - bash /startup.sh

    hub-pe:
      kind: linux
      image: frrouting/frr:latest
      mgmt-ipv4: 172.20.0.4
      binds:
        - configs/hub-pe/frr.conf:/etc/frr/frr.conf
        - configs/hub-pe/daemons:/etc/frr/daemons
        - configs/hub-pe/snmpd.conf:/etc/snmp/snmpd.conf
        - configs/hub-pe/startup.sh:/startup.sh
      exec:
        - bash /startup.sh

    core-p:
      kind: linux
      image: frrouting/frr:latest
      mgmt-ipv4: 172.20.0.5
      binds:
        - configs/core-p/frr.conf:/etc/frr/frr.conf
        - configs/core-p/daemons:/etc/frr/daemons
        - configs/core-p/snmpd.conf:/etc/snmp/snmpd.conf
        - configs/core-p/startup.sh:/startup.sh
      exec:
        - bash /startup.sh

    dc-pe:
      kind: linux
      image: frrouting/frr:latest
      mgmt-ipv4: 172.20.0.6
      binds:
        - configs/dc-pe/frr.conf:/etc/frr/frr.conf
        - configs/dc-pe/daemons:/etc/frr/daemons
        - configs/dc-pe/snmpd.conf:/etc/snmp/snmpd.conf
        - configs/dc-pe/startup.sh:/startup.sh
      exec:
        - bash /startup.sh

  links:
    - endpoints: ["branch1-ce:eth1", "hub-pe:eth1"]
    - endpoints: ["branch2-ce:eth1", "hub-pe:eth2"]
    - endpoints: ["hub-pe:eth3",    "core-p:eth1"]
    - endpoints: ["core-p:eth2",    "dc-pe:eth1"]
```

---

## FRRouting Config — hub-pe (configs/hub-pe/frr.conf)

```
frr version 9.0
frr defaults traditional
hostname hub-pe
log syslog informational
service integrated-vtysh-config
!
interface lo
 ip address 10.0.0.3/32
 ip ospf area 0
!
interface eth1
 description branch1-ce uplink
 ip address 10.1.1.1/30
 ip ospf area 0
 mpls enable
!
interface eth2
 description branch2-ce uplink
 ip address 10.1.2.1/30
 ip ospf area 0
 mpls enable
!
interface eth3
 description core-p uplink
 ip address 10.1.3.1/30
 ip ospf area 0
 mpls enable
!
router ospf
 ospf router-id 10.0.0.3
 network 10.0.0.0/8 area 0
 network 10.1.0.0/16 area 0
!
router bgp 65000
 bgp router-id 10.0.0.3
 neighbor 10.0.0.1 remote-as 65001
 neighbor 10.0.0.1 update-source lo
 neighbor 10.0.0.2 remote-as 65002
 neighbor 10.0.0.2 update-source lo
 neighbor 10.0.0.4 remote-as 65000
 neighbor 10.0.0.4 update-source lo
 neighbor 10.0.0.5 remote-as 65000
 neighbor 10.0.0.5 update-source lo
 !
 address-family ipv4 unicast
  network 192.168.3.0/24
  neighbor 10.0.0.1 activate
  neighbor 10.0.0.2 activate
  neighbor 10.0.0.4 activate
  neighbor 10.0.0.5 activate
 exit-address-family
 !
 address-family ipv4 vpn
  neighbor 10.0.0.4 activate
  neighbor 10.0.0.5 activate
 exit-address-family
!
mpls ldp
 router-id 10.0.0.3
 !
 address-family ipv4
  discovery transport-address 10.0.0.3
  interface eth1
  interface eth2
  interface eth3
 exit-address-family
!
ip vrf VOICE
 rd 65000:10
 route-target export 65000:10
 route-target import 65000:10
!
ip vrf DATA
 rd 65000:20
 route-target export 65000:20
 route-target import 65000:20
!
line vty
!
```

## FRRouting Daemons File (all nodes) — configs/hub-pe/daemons

```
bgpd=yes
ospfd=yes
ldpd=yes
zebra=yes
snmpd=yes
```

## SNMP Config (all nodes) — configs/hub-pe/snmpd.conf

```
# Allow Telegraf on management network to poll
rocommunity noc_internal 172.20.0.0/24

# AgentX: FRRouting connects here to expose BGP/OSPF OIDs
master agentx
agentXSocket /var/agentx/master

# Enable all standard MIBs
view systemview included .1.3.6.1.2.1.1
view systemview included .1.3.6.1.2.1.2
view systemview included .1.3.6.1.2.1.31
view systemview included .1.3.6.1.2.1.15
view systemview included .1.3.6.1.2.1.14

agentAddress udp:161
```

## Startup Script (all nodes) — configs/hub-pe/startup.sh

```bash
#!/bin/bash
# Install net-snmp and start services
apt-get update -qq && apt-get install -y -qq snmpd net-snmp-utils iproute2 iperf3
mkdir -p /var/agentx
chown snmp:snmp /var/agentx
service snmpd start
/usr/lib/frr/frrinit.sh start
tail -f /dev/null
```

---

## Branch configs follow same pattern with different IPs/ASNs

**branch1-ce** (AS 65001):
- lo: 10.0.0.1/32
- eth1: 10.1.1.2/30 (toward hub-pe)
- BGP: neighbor 10.0.0.3 remote-as 65000

**branch2-ce** (AS 65002):
- lo: 10.0.0.2/32
- eth1: 10.1.2.2/30 (toward hub-pe)
- BGP: neighbor 10.0.0.3 remote-as 65000

**core-p** (AS 65000):
- lo: 10.0.0.4/32
- eth1: 10.1.3.2/30 (toward hub-pe)
- eth2: 10.1.4.1/30 (toward dc-pe)

**dc-pe** (AS 65000):
- lo: 10.0.0.5/32
- eth1: 10.1.4.2/30 (toward core-p)
- BGP iBGP with hub-pe and core-p

---

## File: simulation/traffic_gen.py

```python
"""
Traffic Generator — simulates realistic application traffic flows across the MPLS topology.
Uses subprocess calls to iperf3 running inside Containerlab nodes.
"""
import subprocess, time, random, threading

SITES = {
    "branch1": {"container": "branch1-ce", "server_ip": "192.168.5.1"},
    "branch2": {"container": "branch2-ce", "server_ip": "192.168.6.1"},
    "dc":      {"container": "dc-pe",      "server_ip": "192.168.10.1"},
}

TRAFFIC_PROFILES = [
    {"name": "voip",  "bandwidth": "512K", "duration": 3600, "protocol": "udp", "dscp": "ef",   "src": "branch1", "dst": "dc"},
    {"name": "video", "bandwidth": "5M",   "duration": 3600, "protocol": "udp", "dscp": "af41", "src": "branch2", "dst": "dc"},
    {"name": "data",  "bandwidth": "50M",  "duration": 3600, "protocol": "tcp", "dscp": "af11", "src": "branch1", "dst": "dc"},
    {"name": "data2", "bandwidth": "30M",  "duration": 3600, "protocol": "tcp", "dscp": "af11", "src": "branch2", "dst": "dc"},
]

class TrafficGenerator:
    def __init__(self):
        self.processes = []
        self.running = False

    def _iperf_server(self, container: str, port: int):
        cmd = f"docker exec {container} iperf3 -s -p {port} -D"
        subprocess.run(cmd, shell=True)

    def _iperf_client(self, src_container: str, dst_ip: str, bandwidth: str,
                      duration: int, protocol: str, port: int):
        udp_flag = "-u" if protocol == "udp" else ""
        cmd = f"docker exec {src_container} iperf3 -c {dst_ip} -b {bandwidth} -t {duration} {udp_flag} -p {port}"
        return subprocess.Popen(cmd, shell=True)

    def add_time_of_day_variation(self, base_bw_mbps: float, hour: int) -> float:
        """Simulate business-hours traffic ramp: peak 09:00-17:00, low overnight."""
        if 9 <= hour <= 17:
            return base_bw_mbps * random.uniform(0.8, 1.2)
        elif 6 <= hour < 9 or 17 < hour <= 20:
            return base_bw_mbps * random.uniform(0.4, 0.7)
        else:
            return base_bw_mbps * random.uniform(0.05, 0.15)

    def start_all(self):
        """Start all traffic flows. Run servers first, then clients."""
        self.running = True
        for i, profile in enumerate(TRAFFIC_PROFILES):
            port = 5200 + i
            dst_container = SITES[profile["dst"]]["container"]
            src_container = SITES[profile["src"]]["container"]
            dst_ip = SITES[profile["dst"]]["server_ip"]
            t = threading.Thread(target=self._iperf_server, args=(dst_container, port))
            t.daemon = True
            t.start()
        time.sleep(2)
        for i, profile in enumerate(TRAFFIC_PROFILES):
            port = 5200 + i
            p = self._iperf_client(
                SITES[profile["src"]]["container"],
                SITES[profile["dst"]]["server_ip"],
                profile["bandwidth"], profile["duration"],
                profile["protocol"], port
            )
            self.processes.append(p)

    def stop_all(self):
        for p in self.processes:
            p.terminate()
        self.running = False
```

---

## File: simulation/fault_injector.py

```python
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
        _tc(self.TARGET_CONTAINER, self.TARGET_IFACE,
            f"tc qdisc del dev {self.TARGET_IFACE} root")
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
        _tc(self.TARGET_CONTAINER, self.TARGET_IFACE,
            f"tc qdisc del dev {self.TARGET_IFACE} root")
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
        _tc(self.TARGET_CONTAINER, self.TARGET_IFACE,
            f"tc qdisc del dev {self.TARGET_IFACE} root")
        print("[S4] QoS policy restored")
```
