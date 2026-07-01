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
