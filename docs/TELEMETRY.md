# Layer 2 — Telemetry Pipeline

## Overview

| Source | Collector | Destination | Interval |
|--------|-----------|-------------|----------|
| SNMP (IF-MIB, BGP4-MIB, OSPF-MIB) | Telegraf | TimescaleDB | 30s |
| Syslog (BGP/OSPF/LDP events) | Fluent Bit | TimescaleDB | realtime |
| NetFlow/IPFIX (flow records) | pmacct | TimescaleDB | 60s aggregated |

---

## File: telemetry/telegraf.conf

```toml
[agent]
  interval = "30s"
  round_interval = true
  flush_interval = "30s"
  flush_jitter = "5s"
  debug = false

# ── SNMP Input ──────────────────────────────────────────────────────────
[[inputs.snmp]]
  agents = [
    "udp://172.20.0.2:161",
    "udp://172.20.0.3:161",
    "udp://172.20.0.4:161",
    "udp://172.20.0.5:161",
    "udp://172.20.0.6:161",
  ]
  version = 2
  community = "noc_internal"
  timeout = "5s"
  retries = 1
  name = "snmp"

  # System hostname (used as tag)
  [[inputs.snmp.field]]
    name = "hostname"
    oid = "RFC1213-MIB::sysName.0"
    is_tag = true

  # Interface table — operational status and counters
  [[inputs.snmp.table]]
    name = "interface_metrics"
    inherit_tags = ["hostname"]
    oid = "IF-MIB::ifTable"

    [[inputs.snmp.table.field]]
      name = "if_name"
      oid = "IF-MIB::ifDescr"
      is_tag = true

    [[inputs.snmp.table.field]]
      name = "if_status"
      oid = "IF-MIB::ifOperStatus"

  # 64-bit counters (ifXTable avoids 32-bit wrap on high-speed links)
  [[inputs.snmp.table]]
    name = "interface_counters"
    inherit_tags = ["hostname"]
    oid = "IF-MIB::ifXTable"

    [[inputs.snmp.table.field]]
      name = "if_name"
      oid = "IF-MIB::ifName"
      is_tag = true

    [[inputs.snmp.table.field]]
      name = "if_speed"
      oid = "IF-MIB::ifHighSpeed"

    [[inputs.snmp.table.field]]
      name = "bytes_in"
      oid = "IF-MIB::ifHCInOctets"

    [[inputs.snmp.table.field]]
      name = "bytes_out"
      oid = "IF-MIB::ifHCOutOctets"

    [[inputs.snmp.table.field]]
      name = "errors_in"
      oid = "IF-MIB::ifInErrors"

    [[inputs.snmp.table.field]]
      name = "errors_out"
      oid = "IF-MIB::ifOutErrors"

    [[inputs.snmp.table.field]]
      name = "discards_in"
      oid = "IF-MIB::ifInDiscards"

    [[inputs.snmp.table.field]]
      name = "discards_out"
      oid = "IF-MIB::ifOutDiscards"

  # BGP peer table
  [[inputs.snmp.table]]
    name = "bgp_peers"
    inherit_tags = ["hostname"]
    oid = "BGP4-MIB::bgpPeerTable"

    [[inputs.snmp.table.field]]
      name = "peer_addr"
      oid = "BGP4-MIB::bgpPeerRemoteAddr"
      is_tag = true

    [[inputs.snmp.table.field]]
      name = "peer_state"
      oid = "BGP4-MIB::bgpPeerState"

    [[inputs.snmp.table.field]]
      name = "hold_time"
      oid = "BGP4-MIB::bgpPeerHoldTime"

    [[inputs.snmp.table.field]]
      name = "updates_received"
      oid = "BGP4-MIB::bgpPeerInUpdates"

    [[inputs.snmp.table.field]]
      name = "keepalives_received"
      oid = "BGP4-MIB::bgpPeerInTotalMessages"

# ── TimescaleDB Output ───────────────────────────────────────────────────
[[outputs.postgresql]]
  connection = "host=localhost port=5432 user=noc password=noc_pass dbname=noc_telemetry sslmode=disable"
  schema = "public"
  create_templates = [
    '''CREATE TABLE IF NOT EXISTS {{.table}} ({{.columns}})''',
    '''SELECT create_hypertable('{{.table}}', 'time', if_not_exists => TRUE)'''
  ]
```

---

## File: telemetry/fluent-bit.conf

```ini
[SERVICE]
    Flush           5
    Log_Level       info
    Daemon          Off
    Parsers_File    parsers.conf

[INPUT]
    Name            syslog
    Listen          0.0.0.0
    Port            514
    Mode            udp
    Tag             syslog.network
    Parser          syslog-rfc3164

[FILTER]
    Name            grep
    Match           syslog.network
    Regex           log (BGP|OSPF|LDP|MPLS|%ADJ|%PEER|Neighbor)

[FILTER]
    Name            record_modifier
    Match           syslog.network
    Record          source network_device

[OUTPUT]
    Name            pgsql
    Match           syslog.network
    Host            localhost
    Port            5432
    User            noc
    Password        noc_pass
    Database        noc_telemetry
    Table           syslog_events
    Columns         time,hostname,facility,severity,message
    Timestamp_Key   time
    Async           Off
```

---

## File: telemetry/schema.sql

```sql
-- Enable TimescaleDB
CREATE EXTENSION IF NOT EXISTS timescaledb;

-- ── Interface metrics (from Telegraf SNMP) ──────────────────────────────
CREATE TABLE IF NOT EXISTS interface_metrics (
    time            TIMESTAMPTZ     NOT NULL,
    hostname        TEXT            NOT NULL,
    if_name         TEXT            NOT NULL,
    bytes_in        BIGINT,
    bytes_out       BIGINT,
    errors_in       BIGINT,
    errors_out      BIGINT,
    discards_in     BIGINT,
    discards_out    BIGINT,
    if_status       INTEGER,        -- 1=up 2=down
    if_speed_mbps   BIGINT,
    utilization_pct FLOAT           -- computed: (bytes_out*8/30) / (if_speed*1e6) * 100
);
SELECT create_hypertable('interface_metrics', 'time', if_not_exists => TRUE);
CREATE INDEX ON interface_metrics (hostname, if_name, time DESC);

-- ── BGP peer events (from Telegraf SNMP + Fluent Bit syslog) ───────────
CREATE TABLE IF NOT EXISTS bgp_events (
    time                TIMESTAMPTZ     NOT NULL,
    hostname            TEXT            NOT NULL,
    peer_addr           TEXT            NOT NULL,
    peer_state          INTEGER,        -- 1=idle 2=connect 3=active 4=opensent 5=openconfirm 6=established
    hold_time           INTEGER,        -- seconds remaining
    updates_received    BIGINT,
    keepalives_received BIGINT,
    state_changed       BOOLEAN         DEFAULT FALSE
);
SELECT create_hypertable('bgp_events', 'time', if_not_exists => TRUE);
CREATE INDEX ON bgp_events (hostname, peer_addr, time DESC);

-- ── Syslog events (from Fluent Bit) ─────────────────────────────────────
CREATE TABLE IF NOT EXISTS syslog_events (
    time        TIMESTAMPTZ     NOT NULL,
    hostname    TEXT,
    facility    INTEGER,
    severity    INTEGER,
    message     TEXT
);
SELECT create_hypertable('syslog_events', 'time', if_not_exists => TRUE);

-- ── Tunnel metrics (from SNMP + synthetic measurement) ──────────────────
CREATE TABLE IF NOT EXISTS tunnel_metrics (
    time            TIMESTAMPTZ     NOT NULL,
    tunnel_id       TEXT            NOT NULL,
    src_site        TEXT,
    dst_site        TEXT,
    latency_ms      FLOAT,
    jitter_ms       FLOAT,
    loss_pct        FLOAT,
    rekey_count     INTEGER,
    tunnel_status   INTEGER         -- 1=up 0=down
);
SELECT create_hypertable('tunnel_metrics', 'time', if_not_exists => TRUE);

-- ── ML feature table (written by feature_engineering.py) ────────────────
CREATE TABLE IF NOT EXISTS ml_features (
    time                        TIMESTAMPTZ     NOT NULL,
    hostname                    TEXT            NOT NULL,
    if_name                     TEXT            NOT NULL,
    util_mean_15m               FLOAT,
    util_std_15m                FLOAT,
    util_rate_of_change_per_min FLOAT,
    util_ewma                   FLOAT,
    latency_ewma_ms             FLOAT,
    jitter_ewma_ms              FLOAT,
    loss_rate_pct               FLOAT,
    discards_rate_per_min       FLOAT,
    bgp_state_changes_1h        INTEGER,
    bgp_hold_stress_pct         FLOAT,          -- (90 - hold_time) / 90 * 100
    anomaly_flag                BOOLEAN         DEFAULT FALSE
);
SELECT create_hypertable('ml_features', 'time', if_not_exists => TRUE);

-- ── Alert log (written by ensemble.py) ──────────────────────────────────
CREATE TABLE IF NOT EXISTS alerts (
    time                    TIMESTAMPTZ     NOT NULL,
    alert_id                UUID            DEFAULT gen_random_uuid(),
    hostname                TEXT,
    interface               TEXT,
    risk_score              FLOAT,
    risk_level              TEXT,           -- low/medium/high/critical
    primary_signal          TEXT,
    time_to_impact_minutes  INTEGER,
    affected_sites          TEXT[],
    causal_chain            TEXT[],
    copilot_response        JSONB,
    acknowledged            BOOLEAN         DEFAULT FALSE
);
SELECT create_hypertable('alerts', 'time', if_not_exists => TRUE);
```

---

## File: telemetry/feature_engineering.py

```python
"""
Feature Engineering Pipeline
Runs every 30 seconds, reads raw telemetry from TimescaleDB,
computes derived features, writes to ml_features table.
"""
import psycopg2, pandas as pd, numpy as np
from datetime import datetime, timedelta

DB_CONN = "host=localhost port=5432 user=noc password=noc_pass dbname=noc_telemetry"

class FeatureEngineer:
    def __init__(self):
        self.conn = psycopg2.connect(DB_CONN)
        self.ewma_cache = {}   # hostname:if_name → {util, latency, jitter}
        self.EWMA_ALPHA = 0.2

    def fetch_raw(self, lookback_minutes=15) -> pd.DataFrame:
        """Fetch raw interface_metrics from last N minutes."""
        query = """
            SELECT time, hostname, if_name, bytes_out, if_speed_mbps,
                   discards_out, errors_out
            FROM interface_metrics
            WHERE time > NOW() - INTERVAL '{} minutes'
            ORDER BY hostname, if_name, time
        """.format(lookback_minutes)
        return pd.read_sql(query, self.conn)

    def compute_utilization(self, df: pd.DataFrame) -> pd.DataFrame:
        """Compute utilization_pct from byte deltas and interface speed."""
        df = df.sort_values(['hostname', 'if_name', 'time'])
        df['bytes_delta'] = df.groupby(['hostname', 'if_name'])['bytes_out'].diff()
        df['time_delta_s'] = df.groupby(['hostname', 'if_name'])['time'].diff().dt.total_seconds()
        df['utilization_pct'] = (
            (df['bytes_delta'] * 8) / df['time_delta_s'] /
            (df['if_speed_mbps'] * 1e6) * 100
        ).clip(0, 100)
        return df

    def rolling_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Per interface: mean, std, rate-of-change over 15-minute window."""
        grouped = df.groupby(['hostname', 'if_name'])
        features = []
        for (host, iface), grp in grouped:
            grp = grp.sort_values('time')
            util = grp['utilization_pct'].dropna()
            if len(util) < 3:
                continue
            features.append({
                'time': grp['time'].iloc[-1],
                'hostname': host,
                'if_name': iface,
                'util_mean_15m': util.mean(),
                'util_std_15m': util.std(),
                'util_rate_of_change_per_min': (util.iloc[-1] - util.iloc[0]) / 15.0,
                'discards_rate_per_min': grp['discards_out'].diff().mean() / 0.5,
            })
        return pd.DataFrame(features)

    def update_ewma(self, hostname: str, if_name: str,
                    util: float, latency: float, jitter: float) -> dict:
        """Update exponentially weighted moving averages."""
        key = f"{hostname}:{if_name}"
        if key not in self.ewma_cache:
            self.ewma_cache[key] = {'util': util, 'latency': latency, 'jitter': jitter}
        else:
            a = self.EWMA_ALPHA
            self.ewma_cache[key]['util']    = a * util    + (1-a) * self.ewma_cache[key]['util']
            self.ewma_cache[key]['latency'] = a * latency + (1-a) * self.ewma_cache[key]['latency']
            self.ewma_cache[key]['jitter']  = a * jitter  + (1-a) * self.ewma_cache[key]['jitter']
        return self.ewma_cache[key]

    def bgp_instability_score(self, hostname: str) -> dict:
        """Count BGP state transitions in last 60 minutes and compute hold stress."""
        query = """
            SELECT COUNT(*) FILTER (WHERE state_changed) as transitions,
                   AVG(hold_time) as avg_hold
            FROM bgp_events
            WHERE hostname = %s AND time > NOW() - INTERVAL '60 minutes'
        """
        cur = self.conn.cursor()
        cur.execute(query, (hostname,))
        row = cur.fetchone()
        transitions = row[0] or 0
        avg_hold = row[1] or 90
        hold_stress = max(0, (90 - avg_hold) / 90.0 * 100)
        return {'bgp_state_changes_1h': transitions, 'bgp_hold_stress_pct': hold_stress}

    def run_once(self):
        """Compute all features and write to ml_features table."""
        raw = self.fetch_raw()
        if raw.empty:
            return
        raw = self.compute_utilization(raw)
        features_df = self.rolling_features(raw)
        rows = []
        for _, row in features_df.iterrows():
            bgp = self.bgp_instability_score(row['hostname'])
            ewma = self.update_ewma(row['hostname'], row['if_name'],
                                    row['util_mean_15m'], 0, 0)
            rows.append({**row.to_dict(), **bgp,
                         'util_ewma': ewma['util'],
                         'latency_ewma_ms': ewma['latency'],
                         'jitter_ewma_ms': ewma['jitter']})
        if rows:
            insert_df = pd.DataFrame(rows)
            insert_df.to_sql('ml_features', self.conn, if_exists='append', index=False)
            self.conn.commit()

    def run_forever(self, interval_seconds=30):
        import time
        while True:
            try:
                self.run_once()
            except Exception as e:
                print(f"[FeatureEngineer] Error: {e}")
            time.sleep(interval_seconds)
```

---

## docker-compose.yml (telemetry stack)

```yaml
version: "3.8"
services:
  timescaledb:
    image: timescale/timescaledb:latest-pg15
    environment:
      POSTGRES_USER: noc
      POSTGRES_PASSWORD: noc_pass
      POSTGRES_DB: noc_telemetry
    ports:
      - "5432:5432"
    volumes:
      - tsdb_data:/var/lib/postgresql/data
      - ./telemetry/schema.sql:/docker-entrypoint-initdb.d/schema.sql

  telegraf:
    image: telegraf:latest
    network_mode: host
    volumes:
      - ./telemetry/telegraf.conf:/etc/telegraf/telegraf.conf:ro
    depends_on:
      - timescaledb

  fluent-bit:
    image: fluent/fluent-bit:latest
    network_mode: host
    volumes:
      - ./telemetry/fluent-bit.conf:/fluent-bit/etc/fluent-bit.conf:ro
    depends_on:
      - timescaledb

volumes:
  tsdb_data:
```
