# NOC Copilot — Project Context

## Problem Statement

Modern enterprise and government MPLS/SD-WAN networks face two compounding operational gaps:

1. **Reactive Detection** — NOC tools raise alerts only after a performance threshold is breached.
   By then, users are already impacted and there is no time for pre-emptive action.
2. **Air-Gap Constraints** — Regulated and government environments cannot use cloud-connected AI,
   leaving the most security-sensitive deployments without intelligent guidance.

## Goal

Build an autonomous, fully offline AI NOC Copilot that:
- Predicts network failures **before** operational impact (precursor detection, not threshold alerting)
- Explains reasoning in plain natural language grounded only in local knowledge
- Operates entirely within an air-gapped network with **zero outbound dependency** at runtime
- Allows offline updates to its knowledge base without restarting or touching the internet

---

## Solution Overview — 5 Layers

| # | Layer | Purpose |
|---|-------|---------|
| 1 | Network Simulation | Reproducible 5-site MPLS/SD-WAN topology with realistic fault injection |
| 2 | Telemetry Pipeline | Multi-source collection: SNMP, Syslog, NetFlow → TimescaleDB |
| 3 | Predictive Analytics Engine | Prophet + Isolation Forest + BGP-FSM + GNN ensemble with causal chaining |
| 4 | Offline LLM Copilot | Mistral 7B Q4_K_M via Ollama + ChromaDB RAG over local runbooks |
| 5 | NOC Dashboard | Streamlit + Plotly: topology graph, alert queue, forecast charts, copilot card |

---

## Evaluation Criteria

| Dimension | Weight | Concrete Target |
|-----------|--------|-----------------|
| Technical Merit (prediction accuracy + lead time) | 35% | ≥10 min lead on congestion; ≥90 s on BGP flap |
| Copilot Effectiveness (accuracy + no hallucination) | 35% | Every signal_used must exist in injected context |
| Security & Air-Gap Compliance | 20% | Zero outbound calls verified by test_airgap_compliance.py |
| Documentation Quality | 10% | Complete arch + runbook docs present |

---

## Key Differentiators

| # | Differentiator | Why it wins |
|---|---------------|-------------|
| 1 | **GNN Topology Correlator** | Propagates risk through the graph — shows blast radius before local signals degrade |
| 2 | **Causal Chain Engine** | Builds ordered cascade: MPLS loss → jitter → BGP stress → route flap → congestion |
| 3 | **Blast Radius Analyser** | Identifies all downstream-at-risk sites before their own metrics show anomaly |
| 4 | **Temporal Risk Heatmap** | 30-minute predictive "weather forecast" for the entire network per site |
| 5 | **Signal Citation Guard** | LLM must cite signals present in injected context — structurally prevents hallucination |
| 6 | **Offline Update Pipeline** | File-watcher re-embeds new runbooks into ChromaDB without system restart |

---

## Technology Stack

| Component | Technology | Reason |
|-----------|-----------|--------|
| Network simulation | Containerlab + FRRouting | Docker-based, reproducible, native MPLS/BGP/OSPF support |
| SNMP collection | Telegraf | Rich plugin ecosystem, PostgreSQL output built-in |
| Syslog collection | Fluent Bit | Lightweight, regex filter, PostgreSQL output |
| NetFlow | pmacct | Full IPFIX support, containerised |
| Time-series DB | TimescaleDB (PostgreSQL ext) | Hypertables, window functions, familiar SQL |
| Forecasting | Facebook Prophet | Handles daily seasonality, explainable confidence intervals |
| Anomaly detection | scikit-learn Isolation Forest | Multivariate, unsupervised, fast inference |
| BGP rule engine | Custom Python FSM | Deterministic, no training required, fully auditable |
| Topology correlation | NetworkX + lightweight GCN | Graph-aware risk propagation, no heavy ML framework |
| Vector DB | ChromaDB local | Fully offline, Python-native, persistent storage |
| Embeddings | sentence-transformers (all-MiniLM-L6-v2) | 90 MB, runs fully offline, strong semantic search |
| LLM | Mistral 7B Instruct Q4_K_M | Best quality/size ratio for air-gapped deployment, ~4 GB |
| LLM runtime | Ollama | Local model serving, REST API, zero cloud dependency |
| Dashboard | Streamlit + Plotly | Rapid UI, reactive, 30-second auto-refresh |
| Graph visualisation | NetworkX + Plotly | Interactive topology with risk colour coding |

---

## IP Address Plan

| Node | Role | Loopback | Management IP | AS |
|------|------|----------|---------------|----|
| branch1-ce | Customer Edge | 10.0.0.1/32 | 172.20.0.2 | 65001 |
| branch2-ce | Customer Edge | 10.0.0.2/32 | 172.20.0.3 | 65002 |
| hub-pe | Provider Edge (Hub) | 10.0.0.3/32 | 172.20.0.4 | 65000 |
| core-p | Provider Core | 10.0.0.4/32 | 172.20.0.5 | 65000 |
| dc-pe | Provider Edge (DC) | 10.0.0.5/32 | 172.20.0.6 | 65000 |

### Link Subnets
| Link | Subnet | Description |
|------|--------|-------------|
| branch1-ce ↔ hub-pe | 10.1.1.0/30 | Branch-1 uplink |
| branch2-ce ↔ hub-pe | 10.1.2.0/30 | Branch-2 uplink |
| hub-pe ↔ core-p | 10.1.3.0/30 | MPLS core uplink |
| core-p ↔ dc-pe | 10.1.4.0/30 | DC uplink |

---

## Performance Requirements

| Metric | Target |
|--------|--------|
| SNMP poll interval | 30 seconds |
| Forecast horizon | 15 minutes ahead |
| BGP flap detection lead time | ≥ 90 seconds before SLA breach |
| Congestion detection lead time | ≥ 10 minutes before 90% threshold |
| MPLS degradation lead time | ≥ 7 minutes before tunnel SLA breach |
| LLM response time | < 30 seconds per query |
| Dashboard refresh | 30 seconds |
| All copilot responses | Valid structured JSON, always |

---

## Directory Structure

```
noc-copilot/
├── docs/
│   ├── PROJECT_CONTEXT.md
│   ├── ARCHITECTURE.md
│   ├── SIMULATION.md
│   ├── TELEMETRY.md
│   ├── ML_ENGINE.md
│   ├── LLM_COPILOT.md
│   ├── DASHBOARD.md
│   └── SCENARIOS.md
├── simulation/
│   ├── topology.yaml
│   ├── configs/
│   │   ├── branch1-ce/   (frr.conf, daemons, snmpd.conf)
│   │   ├── branch2-ce/
│   │   ├── hub-pe/
│   │   ├── core-p/
│   │   └── dc-pe/
│   ├── traffic_gen.py
│   └── fault_injector.py
├── telemetry/
│   ├── telegraf.conf
│   ├── fluent-bit.conf
│   ├── schema.sql
│   └── feature_engineering.py
├── models/
│   ├── prophet_forecaster.py
│   ├── isolation_forest.py
│   ├── bgp_fsm.py
│   ├── gnn_correlator.py
│   ├── causal_chain.py
│   ├── ensemble.py
│   └── blast_radius.py
├── llm/
│   ├── setup_ollama.sh
│   ├── chroma_setup.py
│   ├── rag_pipeline.py
│   ├── copilot.py
│   ├── update_watcher.py
│   └── knowledge_base/
│       ├── bgp_flap_runbook.txt
│       ├── mpls_degradation_runbook.txt
│       ├── congestion_runbook.txt
│       ├── tunnel_failure_runbook.txt
│       ├── qos_drift_runbook.txt
│       ├── topology_map.txt
│       ├── ip_to_router_map.txt
│       └── past_incidents.txt
├── dashboard/
│   ├── app.py
│   ├── topology_graph.py
│   ├── alert_queue.py
│   ├── risk_heatmap.py
│   ├── forecast_chart.py
│   └── copilot_card.py
├── scenarios/
│   ├── run_scenario.py
│   ├── scenario1_congestion.py
│   ├── scenario2_bgp_flap.py
│   ├── scenario3_mpls_failure.py
│   └── scenario4_policy_drift.py
├── tests/
│   ├── test_ml_models.py
│   ├── test_rag_pipeline.py
│   └── test_airgap_compliance.py
├── docker-compose.yml
├── requirements.txt
├── setup.sh
└── README.md
```
