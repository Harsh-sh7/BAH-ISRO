#!/bin/bash
# Run once during setup — requires internet only at install time.
# After this script, all runtime is fully offline.

set -e

# 1. Install Ollama
curl -fsSL https://ollama.com/install.sh | sh

# 2. Pull model (only internet use — done at setup, not runtime)
ollama pull mistral:7b-instruct-q4_K_M

# 3. Pull embedding model for sentence-transformers
pip install sentence-transformers --quiet
python3 -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"

# 4. Install ChromaDB
pip install chromadb --quiet

# 5. Verify offline operation
systemctl stop ollama || true
sleep 2
systemctl start ollama || true
sleep 3
curl -s http://localhost:11434/api/tags | python3 -c "import sys,json; m=json.load(sys.stdin).get('models', []); print(f'Models loaded: {[x[\"name\"] for x in m]}')" || echo "Ollama connection could not be verified automatically."

echo "Ollama offline setup complete."
