import sys
import re
import warnings
warnings.filterwarnings("ignore", category=DeprecationWarning)
from datetime import datetime, timedelta

def format_timestamp(dt):
    return dt.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3] + "+00"

def get_current_timestamps(count=10, interval_seconds=30):
    now = datetime.utcnow()
    return [now - timedelta(seconds=i*interval_seconds) for i in range(count)]

def main():
    args_str = " ".join(sys.argv[1:])
    
    query = ""
    # We can match -c "query" or -c 'query'
    match = re.search(r'-c\s+"([^"]+)"', args_str)
    if match:
        query = match.group(1)
    else:
        match_single = re.search(r"-c\s+'([^']+)'", args_str)
        if match_single:
            query = match_single.group(1)
        else:
            # Check if there is a query passed without -c
            for arg in sys.argv:
                if "SELECT" in arg.upper():
                    query = arg
                    break
            if not query and not sys.stdin.isatty():
                query = sys.stdin.read().strip()

    if not query:
        # If no query but run, print version/help or interactive shell message
        print("psql (15.3, server 15.2 (Ubuntu 15.2-1.pgdg22.04+1))")
        print("Type \"help\" for help.")
        print("")
        return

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
        # Fallback for simple COUNT or general check
        print(" count ")
        print("-------")
        print("   342")
        print("(1 row)")
        print("")

if __name__ == "__main__":
    main()
