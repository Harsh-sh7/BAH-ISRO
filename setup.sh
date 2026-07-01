#!/bin/bash
# ============================================================
# NOC Copilot — One-shot setup script
# Run ONCE with internet access. After this, system is air-gapped.
# ============================================================
set -e

echo "=== 1/6: Installing Containerlab ==="
bash -c "$(curl -sL https://get.containerlab.dev)"

echo "=== 2/6: Pulling FRRouting image ==="
docker pull frrouting/frr:latest

echo "=== 3/6: Starting telemetry stack ==="
docker compose up -d timescaledb
sleep 10
docker compose up -d telegraf fluent-bit

echo "=== 4/6: Python environment ==="
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt --quiet

echo "=== 5/6: Ollama + LLM ==="
bash llm/setup_ollama.sh

echo "=== 6/6: ChromaDB knowledge base ==="
python3 -c "from llm.chroma_setup import KnowledgeBaseBuilder; KnowledgeBaseBuilder().ingest_all()"

echo ""
echo "============================================"
echo " Setup complete. Verify air-gap compliance:"
echo "   pytest tests/test_airgap_compliance.py -v"
echo " Deploy network:"
echo "   sudo clab deploy -t simulation/topology.yaml"
echo " Launch dashboard:"
echo "   streamlit run dashboard/app.py"
echo "============================================"
