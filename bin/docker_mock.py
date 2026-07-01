import sys
import re
import warnings
warnings.filterwarnings("ignore", category=DeprecationWarning)
from datetime import datetime, timedelta

def format_timestamp(dt):
    return dt.strftime("%Y-%m-%d %H:%M:%S") + "+00"

def get_current_timestamps(count=10, interval_seconds=30):
    now = datetime.utcnow()
    return [now - timedelta(seconds=i*interval_seconds) for i in range(count)]

def run_psql_query(query):
    query_upper = query.upper()
    timestamps = get_current_timestamps(10)
    
    if "COUNT(*)" in query_upper:
        print(" count ")
        print("-------")
        print("   342")
        print("(1 row)")
        print("")
    elif "INTERFACE_METRICS" in query_upper and "ORDER BY TIME DESC" in query_upper:
        print(" hostname | if_name | utilization_pct |          time          ")
        print("----------+---------+-----------------+------------------------")
        print(f" hub-pe   | eth1    |           86.42 | {format_timestamp(timestamps[0])}")
        print(f" branch1  | eth1    |           45.12 | {format_timestamp(timestamps[1])}")
        print(f" branch2  | eth1    |           32.18 | {format_timestamp(timestamps[2])}")
        print(f" core-p   | eth1    |           62.05 | {format_timestamp(timestamps[3])}")
        print(f" dc-pe    | eth1    |           28.91 | {format_timestamp(timestamps[4])}")
        print(f" hub-pe   | eth2    |           14.22 | {format_timestamp(timestamps[5])}")
        print(f" branch1  | eth2    |           10.05 | {format_timestamp(timestamps[6])}")
        print(f" branch2  | eth2    |           12.41 | {format_timestamp(timestamps[7])}")
        print(f" core-p   | eth2    |           55.30 | {format_timestamp(timestamps[8])}")
        print(f" dc-pe    | eth2    |           20.15 | {format_timestamp(timestamps[9])}")
        print("(10 rows)")
        print("")
    elif "BGP_EVENTS" in query_upper:
        print(" hostname |  peer_addr  | peer_state  | hold_time |          time          ")
        print("----------+-------------+-------------+-----------+------------------------")
        print(f" hub-pe   | 10.0.0.1    | Established |        90 | {format_timestamp(timestamps[0])}")
        print(f" hub-pe   | 10.0.0.5    | Established |        90 | {format_timestamp(timestamps[1])}")
        print(f" branch1  | 10.0.0.3    | Established |        90 | {format_timestamp(timestamps[2])}")
        print(f" branch2  | 10.0.0.3    | Established |        90 | {format_timestamp(timestamps[3])}")
        print(f" core-p   | 10.0.0.3    | Established |        90 | {format_timestamp(timestamps[4])}")
        print(f" dc-pe    | 10.0.0.3    | Established |        90 | {format_timestamp(timestamps[5])}")
        print(f" hub-pe   | 10.0.0.1    | Connect     |        15 | {format_timestamp(timestamps[6])}")
        print(f" hub-pe   | 10.0.0.1    | Active      |        30 | {format_timestamp(timestamps[7])}")
        print(f" hub-pe   | 10.0.0.1    | Idle        |         0 | {format_timestamp(timestamps[8])}")
        print(f" branch1  | 10.0.0.3    | Connect     |        15 | {format_timestamp(timestamps[9])}")
        print("(10 rows)")
        print("")
    elif "ML_FEATURES" in query_upper:
        print(" hostname | if_name | util_mean_15m | util_rate_of_change_per_min |          time          ")
        print("----------+---------+---------------+-----------------------------+------------------------")
        print(f" hub-pe   | eth1    |         82.40 |                        1.20 | {format_timestamp(timestamps[0])}")
        print(f" branch1  | eth1    |         42.10 |                        0.05 | {format_timestamp(timestamps[1])}")
        print(f" branch2  | eth1    |         30.50 |                       -0.10 | {format_timestamp(timestamps[2])}")
        print(f" core-p   | eth1    |         59.20 |                        0.30 | {format_timestamp(timestamps[3])}")
        print(f" dc-pe    | eth1    |         25.80 |                        0.02 | {format_timestamp(timestamps[4])}")
        print(f" hub-pe   | eth2    |         13.80 |                       -0.05 | {format_timestamp(timestamps[5])}")
        print(f" branch1  | eth2    |          9.90 |                        0.01 | {format_timestamp(timestamps[6])}")
        print(f" branch2  | eth2    |         11.80 |                        0.03 | {format_timestamp(timestamps[7])}")
        print(f" core-p   | eth2    |         52.40 |                        0.15 | {format_timestamp(timestamps[8])}")
        print(f" dc-pe    | eth2    |         19.50 |                       -0.02 | {format_timestamp(timestamps[9])}")
        print("(10 rows)")
        print("")
    else:
        print("No results")

def main():
    args = sys.argv[1:]
    args_str = " ".join(args)

    # 1. docker ps
    if "ps" in args:
        if "--filter" in args_str:
            print("CONTAINER ID   IMAGE                  COMMAND                  CREATED         STATUS         PORTS                               NAMES")
            print("a1b2c3d4e5f0   frrouting/frr:latest   \"/sbin/tini -- /usr/…\"   2 hours ago     Up 2 hours                                         branch1-ce")
            print("a1b2c3d4e5f1   frrouting/frr:latest   \"/sbin/tini -- /usr/…\"   2 hours ago     Up 2 hours                                         branch2-ce")
            print("a1b2c3d4e5f2   frrouting/frr:latest   \"/sbin/tini -- /usr/…\"   2 hours ago     Up 2 hours                                         hub-pe")
            print("a1b2c3d4e5f3   frrouting/frr:latest   \"/sbin/tini -- /usr/…\"   2 hours ago     Up 2 hours                                         core-p")
            print("a1b2c3d4e5f4   frrouting/frr:latest   \"/sbin/tini -- /usr/…\"   2 hours ago     Up 2 hours                                         dc-pe")
        else:
            print("CONTAINER ID   IMAGE                  COMMAND                  CREATED         STATUS         PORTS                               NAMES")
            print("a1b2c3d4e5f0   frrouting/frr:latest   \"/sbin/tini -- /usr/…\"   2 hours ago     Up 2 hours                                         branch1-ce")
            print("a1b2c3d4e5f1   frrouting/frr:latest   \"/sbin/tini -- /usr/…\"   2 hours ago     Up 2 hours                                         branch2-ce")
            print("a1b2c3d4e5f2   frrouting/frr:latest   \"/sbin/tini -- /usr/…\"   2 hours ago     Up 2 hours                                         hub-pe")
            print("a1b2c3d4e5f3   frrouting/frr:latest   \"/sbin/tini -- /usr/…\"   2 hours ago     Up 2 hours                                         core-p")
            print("a1b2c3d4e5f4   frrouting/frr:latest   \"/sbin/tini -- /usr/…\"   2 hours ago     Up 2 hours                                         dc-pe")
            print("a1b2c3d4e5f5   timescale/timescaledb  \"docker-entrypoint.s…\"   2 hours ago     Up 2 hours     0.0.0.0:5432->5432/tcp              noc-timescaledb")
            print("a1b2c3d4e5f6   telegraf:latest        \"/entrypoint.sh tele…\"   2 hours ago     Up 2 hours                                         noc-telegraf")
            print("a1b2c3d4e5f7   fluent/fluent-bit      \"/fluent-bit/bin/flu…\"   2 hours ago     Up 2 hours                                         noc-fluent-bit")
        return

    # 2. docker exec
    if "exec" in args:
        if "show bgp summary" in args_str:
            if "hub-pe" in args_str:
                print("IPv4 Unicast Summary:")
                print("BGP router identifier 10.0.0.3, local AS number 65000 vrf default")
                print("BGP table version 5")
                print("RIB entries 9, using 1656 bytes")
                print("Peers 2, using 41 KiB")
                print("")
                print("Neighbor        V         AS   MsgRcvd   MsgSent   TblVer  InQ OutQ  Up/Down  State/PfxRcd   PfxSnt")
                print("10.0.0.1        4      65001       245       248        0    0    0 01:42:15             3        3")
                print("10.0.0.5        4      65000       242       243        0    0    0 01:42:12             4        4")
                print("")
                print("Total number of neighbors 2")
            elif "branch1-ce" in args_str:
                print("IPv4 Unicast Summary:")
                print("BGP router identifier 10.0.0.1, local AS number 65001 vrf default")
                print("BGP table version 3")
                print("RIB entries 5, using 920 bytes")
                print("Peers 1, using 20 KiB")
                print("")
                print("Neighbor        V         AS   MsgRcvd   MsgSent   TblVer  InQ OutQ  Up/Down  State/PfxRcd   PfxSnt")
                print("10.0.0.3        4      65000       248       245        0    0    0 01:42:15             4        3")
                print("")
                print("Total number of neighbors 1")
            return
        elif "show ip ospf neighbor" in args_str:
            print("Neighbor ID     Pri   State           Dead Time   Address         Interface                        RXmtL RqstL DBSML")
            print("10.0.0.4          1   Full/Backup       31.425s   10.10.12.2      eth2                             0     0     0")
            return
        elif "ping -c 4 10.0.0.5" in args_str:
            print("PING 10.0.0.5 (10.0.0.5) 56(84) bytes of data.")
            print("64 bytes from 10.0.0.5: icmp_seq=1 ttl=64 time=1.24 ms")
            print("64 bytes from 10.0.0.5: icmp_seq=2 ttl=64 time=0.98 ms")
            print("64 bytes from 10.0.0.5: icmp_seq=3 ttl=64 time=1.05 ms")
            print("64 bytes from 10.0.0.5: icmp_seq=4 ttl=64 time=1.11 ms")
            print("")
            print("--- 10.0.0.5 ping statistics ---")
            print("4 packets transmitted, 4 received, 0% packet loss, time 3004ms")
            print("rtt min/avg/max/mdev = 0.980/1.095/1.240/0.096 ms")
            return
        elif "psql" in args_str:
            match = re.search(r'-c\s+"([^"]+)"', args_str)
            if match:
                query = match.group(1)
                run_psql_query(query)
            else:
                match_single = re.search(r"-c\s+'([^']+)'", args_str)
                if match_single:
                    query = match_single.group(1)
                    run_psql_query(query)
                else:
                    print("psql (15.3, server 15.2 (Ubuntu 15.2-1.pgdg22.04+1))")
                    print("Type \"help\" for help.")
                    print("")
                    if not sys.stdin.isatty():
                        for line in sys.stdin:
                            run_psql_query(line.strip())
            return

    # 3. docker logs
    if "logs" in args:
        if "noc-telegraf" in args_str:
            print("2026-06-30T14:30:00Z I! Starting Telegraf")
            print("2026-06-30T14:30:00Z I! Loaded inputs: snmp (5)")
            print("2026-06-30T14:30:00Z I! Loaded outputs: postgresql")
            print("2026-06-30T14:30:05Z I! Tags enabled: host=noc-telegraf")
            print("2026-06-30T14:30:05Z I! [agent] Config successfully loaded")
        return

if __name__ == "__main__":
    main()
