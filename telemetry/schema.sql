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
