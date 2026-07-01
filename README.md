# Air-Gapped Predictive NOC Copilot

Autonomous, fully offline AI NOC Copilot for secure MPLS/SD-WAN operations.
Forecasts network failures before impact, explains reasoning in plain language,
and runs entirely within an air-gapped boundary — zero outbound dependency at runtime.

## Quick Start

```bash
git clone <repo>
cd noc-copilot
bash setup.sh                                    # one-time, needs internet
sudo clab deploy -t simulation/topology.yaml      # spin up the simulated network
python3 simulation/traffic_gen.py &               # start background traffic
streamlit run dashboard/app.py                    # launch the NOC dashboard
```

Open http://localhost:8501

## Run a Fault Scenario

```bash
python3 scenarios/run_scenario.py 1   # Progressive congestion
python3 scenarios/run_scenario.py 2   # BGP route flap
python3 scenarios/run_scenario.py 3   # MPLS underlay failure
python3 scenarios/run_scenario.py 4   # QoS policy drift
```

## Verify Air-Gap Compliance

```bash
pytest tests/test_airgap_compliance.py -v
```

## Documentation Index

| Doc | Covers |
|-----|--------|
| [docs/PROJECT_CONTEXT.md](docs/PROJECT_CONTEXT.md) | Problem, solution, stack, evaluation criteria |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Full data flow, layer contracts, air-gap design |
| [docs/SIMULATION.md](docs/SIMULATION.md) | Containerlab topology, FRR configs, fault injectors |
| [docs/TELEMETRY.md](docs/TELEMETRY.md) | Telegraf/Fluent Bit/pmacct, TimescaleDB schema |
| [docs/ML_ENGINE.md](docs/ML_ENGINE.md) | Prophet, Isolation Forest, BGP-FSM, GNN, ensemble |
| [docs/LLM_COPILOT.md](docs/LLM_COPILOT.md) | Ollama, RAG, ChromaDB, prompts, knowledge base |
| [docs/DASHBOARD.md](docs/DASHBOARD.md) | Streamlit/Plotly dashboard components |
| [docs/SCENARIOS.md](docs/SCENARIOS.md) | Fault scenarios, validation, lead-time measurement |

## Differentiators

GNN topology correlator · causal chain engine · blast radius analyser ·
temporal risk heatmap · signal citation guard (hallucination prevention) ·
offline knowledge-base update pipeline.
