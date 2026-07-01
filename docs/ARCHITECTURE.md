# Architecture — Air-Gapped Predictive NOC Copilot

## High-Level Data Flow

```
[Containerlab Simulation]
        │
        │  SNMP (UDP 161) · Syslog (UDP 514) · NetFlow (UDP 2055)
        ▼
[Telemetry Pipeline]
  Telegraf → TimescaleDB (interface_metrics, bgp_events)
  Fluent Bit → TimescaleDB (syslog_events)
  pmacct → TimescaleDB (flow_records)
        │
        │  Normalized time-series features (30s cadence)
        ▼
[Predictive Analytics Engine]
  Prophet → utilisation forecast + time-to-impact
  Isolation Forest → multivariate anomaly score
  BGP-FSM → routing instability score
  GNN Correlator → topology-propagated risk + blast radius
  Causal Chain Engine → ordered cascade narrative
  Ensemble Scorer → unified risk_score (0–1) + alert dict
        │
        │  Structured alert {risk_score, tti, affected_sites, causal_chain}
        ▼
[RAG Pipeline]
  ChromaDB query → top-3 runbook chunks + topology context + past incidents
  Context assembly → prompt with injected alert + retrieved knowledge
        │
        ▼
[Ollama / Mistral 7B Q4_K_M]
  Structured JSON response: predicted_issue, confidence_score,
  root_cause_hypothesis, causal_chain, affected_scope,
  time_to_impact_minutes, recommended_actions, signals_used
        │
        ▼
[Streamlit Dashboard]
  Topology graph (blast radius coloured)
  Confidence-scored alert queue
  Temporal risk heatmap (30-min forecast)
  Prophet forecast chart with TtI marker
  Copilot response card with signal citations
  Natural-language query input
```

---

## Layer Interfaces (Contracts Between Components)

### Layer 1 → Layer 2
- SNMP: standard MIBs (IF-MIB, BGP4-MIB, OSPF-MIB) via UDP 161
- Syslog: RFC 3164 UDP 514
- NetFlow/IPFIX: UDP 2055

### Layer 2 → Layer 3
```python
# TimescaleDB query interface consumed by ML models
# interface_metrics table
{
    "time": "timestamptz",
    "hostname": "text",          # e.g. "hub-pe"
    "if_name": "text",           # e.g. "eth1"
    "bytes_in": "bigint",
    "bytes_out": "bigint",
    "errors_in": "bigint",
    "discards_out": "bigint",
    "if_status": "integer",      # 1=up, 2=down
    "utilization_pct": "float",  # computed: bytes_out / if_speed * 100
    "latency_ms": "float",
    "jitter_ms": "float",
    "loss_pct": "float"
}

# bgp_events table
{
    "time": "timestamptz",
    "hostname": "text",
    "peer_addr": "text",
    "peer_state": "integer",     # 1=idle 2=connect 3=active 4=opensent 5=openconfirm 6=established
    "hold_time": "integer",
    "updates_received": "bigint",
    "state_changed": "boolean"
}
```

### Layer 3 → Layer 4 (Alert Dict)
```python
alert = {
    "alert_id": "uuid",
    "timestamp": "ISO8601",
    "hostname": "hub-pe",
    "interface": "eth1",
    "risk_score": 0.87,           # 0.0–1.0 ensemble score
    "risk_level": "critical",     # low / medium / high / critical
    "primary_signal": "utilization_pct trending to 91% in 11 min",
    "time_to_impact_minutes": 11,
    "affected_sites": ["branch1", "branch2"],
    "causal_chain": [
        "hub-pe eth1 utilisation at 78% and climbing (T+0)",
        "Prophet forecast: 91% in 11 min (T+11)",
        "GNN blast radius: branch1-ce, branch2-ce at secondary risk (T+11)",
        "VoIP and data VPNs on affected VRF (T+12)"
    ],
    "model_contributions": {
        "prophet": 0.82,
        "isolation_forest": 0.61,
        "bgp_fsm": 0.12,
        "gnn": 0.74
    },
    "raw_features": {
        "utilization_pct": 78.3,
        "util_rate_of_change_per_min": 1.2,
        "latency_ms": 24.1,
        "jitter_ms": 3.4,
        "loss_pct": 0.02
    }
}
```

### Layer 4 → Layer 5 (Copilot Response)
```python
copilot_response = {
    "predicted_issue": "Hub-PE eth1 congestion saturation — 91% utilisation in ~11 minutes",
    "confidence_score": 0.87,
    "root_cause_hypothesis": "Traffic buildup on hub-spoke link from branch aggregation. Discard counter rising (12/min) indicates queue saturation onset. No BGP instability — this is a pure capacity event.",
    "causal_chain": [
        "hub-pe eth1 utilisation 78.3% and rising at 1.2%/min (T+0)",
        "Discard rate 12 drops/min — shallow queue saturation starting (T+0)",
        "Prophet forecast: 91% breach in 11 minutes (T+11)",
        "Branch1-CE and Branch2-CE uplinks degraded as hub saturates (T+12)",
        "VoIP SLA breach expected for VRF VOICE (T+13)"
    ],
    "affected_scope": {
        "devices": ["hub-pe", "branch1-ce", "branch2-ce"],
        "links": ["10.1.1.0/30", "10.1.2.0/30"],
        "services": ["MPLS VPN — VOICE", "MPLS VPN — DATA"],
        "sites": ["branch-1", "branch-2"]
    },
    "time_to_impact_minutes": 11,
    "recommended_actions": [
        {"priority": 1, "action": "Apply traffic shaping on hub-pe eth1: rate-limit DATA class to 60% CIR", "expected_outcome": "Headroom freed for VOICE class, SLA preserved"},
        {"priority": 2, "action": "Check branch1-ce and branch2-ce for traffic storms or new large flows", "expected_outcome": "Identify root traffic source"},
        {"priority": 3, "action": "Pre-stage failover path via core-p if congestion exceeds 90% in 8 min", "expected_outcome": "Avoid user-visible outage"}
    ],
    "signals_used": [
        "hub-pe eth1 utilization_pct = 78.3",
        "hub-pe eth1 discards_out rate = 12/min",
        "hub-pe eth1 util_rate_of_change = +1.2%/min",
        "Prophet yhat at T+11 = 91.4 (upper bound 94.2)"
    ],
    "runbook_reference": "congestion_runbook.txt — Section: Hub-Spoke Saturation"
}
```

---

## Air-Gap Compliance Architecture

All components must pass `tests/test_airgap_compliance.py`:

```python
EXTERNAL_ENDPOINTS_TO_BLOCK = [
    "api.anthropic.com", "api.openai.com", "huggingface.co",
    "pypi.org", "registry.npmjs.org", "8.8.8.8", "1.1.1.1"
]
# Test: attempt socket connection to each — all must FAIL (connection refused or timeout)
```

### Components verified offline:
- Ollama: all model weights in `~/.ollama/models/` — no runtime calls
- ChromaDB: PersistentClient with local path — no cloud sync
- sentence-transformers: model cached at `~/.cache/torch/sentence_transformers/`
- Prophet, scikit-learn, NetworkX: standard PyPI packages, no remote calls
- Telegraf: configured with no external outputs (only local PostgreSQL)
- TimescaleDB: local Docker container, no replication

---

## Topology Graph (NetworkX)

```python
TOPOLOGY = {
    "nodes": [
        {"id": "branch1-ce", "role": "CE", "site": "Branch-1", "mgmt_ip": "172.20.0.2"},
        {"id": "branch2-ce", "role": "CE", "site": "Branch-2", "mgmt_ip": "172.20.0.3"},
        {"id": "hub-pe",     "role": "PE", "site": "Hub",      "mgmt_ip": "172.20.0.4"},
        {"id": "core-p",     "role": "P",  "site": "Core",     "mgmt_ip": "172.20.0.5"},
        {"id": "dc-pe",      "role": "PE", "site": "DC",       "mgmt_ip": "172.20.0.6"},
    ],
    "edges": [
        {"src": "branch1-ce", "dst": "hub-pe",  "subnet": "10.1.1.0/30", "capacity_mbps": 1000},
        {"src": "branch2-ce", "dst": "hub-pe",  "subnet": "10.1.2.0/30", "capacity_mbps": 1000},
        {"src": "hub-pe",     "dst": "core-p",  "subnet": "10.1.3.0/30", "capacity_mbps": 10000},
        {"src": "core-p",     "dst": "dc-pe",   "subnet": "10.1.4.0/30", "capacity_mbps": 10000},
    ]
}
```

---

## Offline Update Pipeline Architecture

```
NOC Operator drops new .txt file into llm/knowledge_base/
        │
        ▼
update_watcher.py (watchdog FileSystemEventHandler)
  Detects file created/modified event
        │
        ▼
KnowledgeBaseBuilder.ingest_document(new_file)
  Chunks text (500 chars, 50 char overlap)
  Embeds with all-MiniLM-L6-v2
  Upserts into ChromaDB collection
        │
        ▼
New runbook immediately available for RAG retrieval
No system restart required
No internet access required
```
