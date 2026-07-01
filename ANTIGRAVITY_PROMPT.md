# Master Build Prompt — Air-Gapped Predictive NOC Copilot

You are building a complete, working software project called **NOC Copilot**: an
autonomous, fully offline AI system that predicts MPLS/SD-WAN network failures
before they happen and explains them in plain language via a local LLM.

All specifications, schemas, configs, and reference code for this project are
provided in the following markdown files, which are already present in the
project root under `docs/`. **Read every one of these files in full before
writing any code.** They are the single source of truth for this build —
do not invent alternative architectures, alternative tech stacks, file
structures, table schemas, or API contracts. Where these docs give exact code,
treat it as the required implementation baseline: you may refine and harden it,
but must preserve its structure, function signatures, table/column names, and
data contracts exactly, since downstream layers depend on them.

## Required Reading Order (do this first, fully, before coding)

1. `docs/PROJECT_CONTEXT.md` — problem statement, goals, evaluation criteria,
   tech stack table, IP address plan, directory structure. This defines WHAT
   you are building and WHY each technology was chosen.
2. `docs/ARCHITECTURE.md` — the six-layer data flow, the exact data contracts
   between every layer (alert dict schema, copilot response schema, topology
   graph schema), and the air-gap compliance requirements. This defines HOW
   the layers talk to each other — these contracts are non-negotiable.
3. `docs/SIMULATION.md` — Containerlab topology.yaml, FRRouting configs for
   all 5 nodes (branch1-ce, branch2-ce, hub-pe, core-p, dc-pe), SNMP agent
   config, and the four fault-injection classes.
4. `docs/TELEMETRY.md` — Telegraf SNMP config, Fluent Bit syslog config,
   TimescaleDB schema.sql (all 6 tables), and the feature_engineering.py
   pipeline.
5. `docs/ML_ENGINE.md` — all five model files: prophet_forecaster.py,
   isolation_forest.py, bgp_fsm.py, gnn_correlator.py, causal_chain.py, and
   the ensemble.py that combines them with the exact weights specified
   (Prophet 0.35, Isolation Forest 0.25, BGP-FSM 0.25, GNN 0.15).
6. `docs/LLM_COPILOT.md` — Ollama setup, ChromaDB ingestion, the RAG
   pipeline, the copilot.py with its exact system prompt and the Signal
   Citation Guard validation logic, the offline update_watcher.py, and the
   full content of all 8 knowledge_base/*.txt files.
7. `docs/DASHBOARD.md` — the Streamlit app.py layout and all five dashboard
   component files (topology_graph.py, risk_heatmap.py, alert_queue.py,
   forecast_chart.py, copilot_card.py).
8. `docs/SCENARIOS.md` — the four fault scenario scripts, the validation
   orchestrator, the lead-time measurement logic, and the air-gap compliance
   pytest suite.

## Build Instructions

Build the complete project exactly matching the directory structure laid out
in `docs/PROJECT_CONTEXT.md` under "Directory Structure". For every file
listed there, locate its specification in the corresponding doc above and
implement it. Where a doc gives complete code, use it as-is unless it has a
clear bug — if you must deviate, leave a comment explaining why, and never
change a function name, file path, table name, or JSON field name referenced
elsewhere in the docs, since other layers depend on those exact contracts.

Work in this order, and get each layer fully working and testable before
moving to the next, since later layers depend on earlier ones:

**Phase 1 — Simulation.** Build `simulation/topology.yaml` and all 5
per-node config directories (frr.conf, daemons, snmpd.conf, startup.sh) per
`docs/SIMULATION.md`. Deploy with Containerlab and verify with `docker ps`
that all 5 containers are running, then verify BGP/OSPF adjacencies come up
using `vtysh -c "show bgp summary"` inside each node. Build
`traffic_gen.py` and `fault_injector.py`.

**Phase 2 — Telemetry.** Stand up `docker-compose.yml` (TimescaleDB,
Telegraf, Fluent Bit) per `docs/TELEMETRY.md`. Apply `telemetry/schema.sql`.
Verify SNMP polling is landing in `interface_metrics` and `bgp_events`
tables every 30 seconds by querying TimescaleDB directly. Build and run
`feature_engineering.py` and verify `ml_features` populates correctly.

**Phase 3 — ML Engine.** Implement all five model files plus `ensemble.py`
exactly per `docs/ML_ENGINE.md`, preserving the `alert` dict schema defined
in `docs/ARCHITECTURE.md` precisely — every downstream layer (RAG context
builder, dashboard) depends on those exact field names. Train Prophet and
Isolation Forest on the first 30 minutes of baseline telemetry as specified.
Write a quick standalone test that calls `EnsembleRiskScorer.score_device()`
and confirms it returns a well-formed alert dict.

**Phase 4 — LLM Copilot.** Run `llm/setup_ollama.sh` to pull Mistral 7B
Q4_K_M and the sentence-transformers embedding model — this is the ONLY
step requiring internet access; everything after this must work fully
offline. Create all 8 knowledge_base/*.txt files with the exact content
given in `docs/LLM_COPILOT.md`. Build `chroma_setup.py`, `rag_pipeline.py`,
`copilot.py` (preserving the exact SYSTEM_PROMPT and the Signal Citation
Guard logic — this is critical for the "no hallucination" evaluation
criterion), and `update_watcher.py`. Test that `NOCCopilot.generate_response(alert)`
returns valid structured JSON matching the schema in `docs/ARCHITECTURE.md`.

**Phase 5 — Dashboard.** Build `dashboard/app.py` and all five component
files per `docs/DASHBOARD.md`. Confirm the topology graph correctly colours
nodes by risk score and shows blast-radius rings, the risk heatmap renders
a 30-minute forecast per device, and the copilot card correctly renders
structured responses including the causal chain and signal citations with
uncited signals flagged.

**Phase 6 — Scenario Validation.** Implement all four scenario scripts and
`run_scenario.py` per `docs/SCENARIOS.md`. Run all four scenarios end to
end, capture the lead-time validation table, and write the results to
`validation_results.md` using the exact table format given in that doc.

**Phase 7 — Compliance & Docs.** Implement `tests/test_airgap_compliance.py`
exactly as specified and confirm it passes (all outbound connections must
fail). Finalize `README.md`, `requirements.txt`, and `setup.sh` to match
what was actually built. Do not leave any TODOs, placeholder functions, or
mock/stub data anywhere in the final delivered code — every file must be
complete and runnable.

## Non-Negotiable Constraints

- **Air-gap**: after `setup.sh` completes, nothing in the running system may
  make an outbound network call. Verify this continuously as you build, not
  just at the end.
- **Schema fidelity**: the `alert` dict and `copilot_response` dict schemas
  in `docs/ARCHITECTURE.md` are contracts — every producer and consumer of
  these objects across all layers must match field names and types exactly.
- **No hallucination**: every `signals_used` entry the LLM emits must be
  checked against the literal injected context string; uncited signals must
  be flagged, never silently allowed through.
- **Completeness over speed**: if something in a doc is ambiguous, prefer
  the most complete, runnable interpretation over a stub. Do not skip the
  knowledge_base content, the FRR configs, or the validation report — these
  are graded deliverables, not optional polish.

## Definition of Done

The build is complete when: all 5 Containerlab nodes are up with working
BGP/OSPF; telemetry is flowing into TimescaleDB every 30 seconds; all four
ML models produce valid risk scores; the LLM copilot returns valid
structured JSON for a live alert with correctly validated signal citations;
the Streamlit dashboard renders the topology graph, heatmap, forecast chart,
and copilot card live; all four fault scenarios have been run with lead
times recorded in `validation_results.md`; and `pytest
tests/test_airgap_compliance.py -v` passes with zero outbound connections
succeeding.
