# Layer 4 — Offline LLM Copilot

## Model Selection

| Model | Size (Q4) | Quality | RAM Required | Choice |
|-------|-----------|---------|--------------|--------|
| Mistral 7B Instruct Q4_K_M | ~4.1 GB | Excellent instruction following | 8 GB | ✅ Selected |
| Phi-3 Mini | ~2.3 GB | Good but shorter context | 6 GB | Backup |
| LLaMA 3 8B Instruct Q4 | ~4.7 GB | Very good, larger RAM | 10 GB | Alternative |

Mistral 7B Q4_K_M chosen for: best JSON output reliability, strong instruction following, 
fits in 8 GB RAM, well-tested on structured output tasks.

---

## File: llm/setup_ollama.sh

```bash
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
systemctl stop ollama
sleep 2
systemctl start ollama
sleep 3
curl -s http://localhost:11434/api/tags | python3 -c "import sys,json; m=json.load(sys.stdin)['models']; print(f'Models loaded: {[x[\"name\"] for x in m]}')"

echo "Ollama offline setup complete."
```

---

## File: llm/chroma_setup.py

```python
"""
ChromaDB Knowledge Base Initialiser.
Ingests all .txt files from knowledge_base/ into local ChromaDB.
Uses sentence-transformers (all-MiniLM-L6-v2) for offline embedding.
No internet dependency at runtime.
"""
import chromadb, os, re
from sentence_transformers import SentenceTransformer

KNOWLEDGE_BASE_PATH = "llm/knowledge_base/"
CHROMA_PATH         = "llm/chroma_db/"
EMBED_MODEL         = "all-MiniLM-L6-v2"
CHUNK_SIZE          = 500
CHUNK_OVERLAP       = 50

COLLECTIONS = {
    "runbooks":  ["bgp_flap_runbook.txt", "mpls_degradation_runbook.txt",
                  "congestion_runbook.txt", "tunnel_failure_runbook.txt",
                  "qos_drift_runbook.txt"],
    "topology":  ["topology_map.txt", "ip_to_router_map.txt"],
    "incidents": ["past_incidents.txt"],
}

class KnowledgeBaseBuilder:
    def __init__(self):
        self.client  = chromadb.PersistentClient(path=CHROMA_PATH)
        self.embedder = SentenceTransformer(EMBED_MODEL)

    def _chunk_text(self, text: str) -> list:
        """Split text into overlapping chunks."""
        chunks = []
        start = 0
        while start < len(text):
            end = min(start + CHUNK_SIZE, len(text))
            # Try to break at sentence boundary
            if end < len(text):
                last_period = text.rfind('.', start, end)
                if last_period > start + CHUNK_SIZE // 2:
                    end = last_period + 1
            chunks.append(text[start:end].strip())
            start = end - CHUNK_OVERLAP
        return [c for c in chunks if len(c) > 50]

    def ingest_document(self, collection_name: str, file_path: str):
        """Chunk, embed, and upsert a document into ChromaDB."""
        collection = self.client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"}
        )
        with open(file_path, 'r', encoding='utf-8') as f:
            text = f.read()

        chunks = self._chunk_text(text)
        fname  = os.path.basename(file_path)
        ids    = [f"{fname}::chunk_{i}" for i in range(len(chunks))]
        embeds = self.embedder.encode(chunks, convert_to_list=True)

        collection.upsert(
            documents=chunks,
            embeddings=embeds,
            ids=ids,
            metadatas=[{"source": fname, "chunk_idx": i} for i in range(len(chunks))]
        )
        print(f"[ChromaDB] Ingested {len(chunks)} chunks from {fname} → {collection_name}")

    def ingest_all(self):
        """Ingest all knowledge base documents."""
        for collection_name, files in COLLECTIONS.items():
            for fname in files:
                path = os.path.join(KNOWLEDGE_BASE_PATH, fname)
                if os.path.exists(path):
                    self.ingest_document(collection_name, path)
                else:
                    print(f"[ChromaDB] WARNING: {path} not found")

    def query(self, collection_name: str, query_text: str, n_results: int = 3) -> list:
        """Retrieve top-N relevant chunks for a query."""
        collection = self.client.get_or_create_collection(collection_name)
        query_embed = self.embedder.encode([query_text], convert_to_list=True)
        results = collection.query(
            query_embeddings=query_embed,
            n_results=n_results,
            include=["documents", "metadatas", "distances"]
        )
        return [
            {"text": doc, "source": meta["source"], "distance": dist}
            for doc, meta, dist in zip(
                results["documents"][0],
                results["metadatas"][0],
                results["distances"][0]
            )
        ]
```

---

## File: llm/rag_pipeline.py

```python
"""
RAG Pipeline — builds context for the LLM from ChromaDB + alert data.
Query strategy:
  - Runbook query: alert risk_level + primary_signal keywords
  - Topology query: affected hostname + interface name
  - Incident query: causal_chain summary
"""
from llm.chroma_setup import KnowledgeBaseBuilder

class RAGPipeline:
    def __init__(self):
        self.kb = KnowledgeBaseBuilder()

    def _build_runbook_query(self, alert: dict) -> str:
        parts = [alert.get('risk_level', ''), alert.get('primary_signal', '')]
        if 'bgp' in str(alert.get('primary_signal', '')).lower():
            parts.append('BGP flapping peer adjacency')
        if 'utiliz' in str(alert.get('primary_signal', '')).lower():
            parts.append('congestion saturation interface traffic shaping')
        if 'loss' in str(alert.get('primary_signal', '')).lower():
            parts.append('MPLS underlay packet loss tunnel degradation')
        return ' '.join(parts)

    def _build_topology_query(self, alert: dict) -> str:
        return f"{alert.get('hostname','')} {alert.get('interface','')} site link capacity"

    def retrieve(self, alert: dict) -> dict:
        """Retrieve relevant context for a given alert dict."""
        runbook_chunks = self.kb.query("runbooks",  self._build_runbook_query(alert),  n_results=3)
        topology_chunks = self.kb.query("topology", self._build_topology_query(alert), n_results=2)
        incident_chunks = self.kb.query("incidents", alert.get('primary_signal',''),   n_results=2)
        return {
            "runbooks":  runbook_chunks,
            "topology":  topology_chunks,
            "incidents": incident_chunks
        }

    def build_context(self, alert: dict) -> str:
        """Assemble full context string to inject into LLM prompt."""
        retrieved = self.retrieve(alert)
        ctx = []

        ctx.append("=== NETWORK TOPOLOGY CONTEXT ===")
        for chunk in retrieved["topology"]:
            ctx.append(f"[{chunk['source']}] {chunk['text']}")

        ctx.append("\n=== RELEVANT RUNBOOK SECTIONS ===")
        for chunk in retrieved["runbooks"]:
            ctx.append(f"[{chunk['source']}] {chunk['text']}")

        ctx.append("\n=== SIMILAR PAST INCIDENTS ===")
        for chunk in retrieved["incidents"]:
            ctx.append(f"[{chunk['source']}] {chunk['text']}")

        ctx.append("\n=== CURRENT ALERT DATA ===")
        ctx.append(f"Hostname: {alert.get('hostname')}")
        ctx.append(f"Interface: {alert.get('interface')}")
        ctx.append(f"Risk Score: {alert.get('risk_score')} ({alert.get('risk_level')})")
        ctx.append(f"Primary Signal: {alert.get('primary_signal')}")
        ctx.append(f"Time to Impact: {alert.get('time_to_impact_minutes')} minutes")
        ctx.append(f"Affected Sites: {', '.join(alert.get('affected_sites', []))}")
        ctx.append("Causal Chain:")
        for event in alert.get('causal_chain', []):
            ctx.append(f"  - {event}")
        ctx.append("Raw Feature Values:")
        for k, v in alert.get('raw_features', {}).items():
            ctx.append(f"  {k}: {v}")

        return "\n".join(ctx)
```

---

## File: llm/copilot.py

```python
"""
NOC Copilot — main LLM interface.
Calls Ollama local API with RAG-enriched context.
Enforces structured JSON output.
Signal Citation Guard: verifies all signals_used appear in injected context.
"""
import json, requests, re
from llm.rag_pipeline import RAGPipeline

OLLAMA_URL   = "http://localhost:11434/api/generate"
OLLAMA_MODEL = "mistral:7b-instruct-q4_K_M"

SYSTEM_PROMPT = """You are a NOC Copilot for a secure MPLS/SD-WAN network operating in an air-gapped environment.
You have NO internet access and must ONLY use information explicitly provided in the CONTEXT section.
Never invent device names, IP addresses, runbook steps, or metric values not present in the context.
If unsure, say "Insufficient data to confirm" — do NOT guess.

You MUST respond with valid JSON only — no preamble, no markdown code fences, no explanation outside the JSON.

Required output format:
{
  "predicted_issue": "one-line description of the predicted failure",
  "confidence_score": 0.0-1.0,
  "root_cause_hypothesis": "detailed explanation grounded in provided signals",
  "causal_chain": ["event1 (T+0min)", "event2 (T+Nmin)"],
  "affected_scope": {
    "devices": ["hostname1"],
    "sites": ["site1"],
    "services": ["MPLS VPN — VOICE", "MPLS VPN — DATA"]
  },
  "time_to_impact_minutes": null_or_integer,
  "recommended_actions": [
    {"priority": 1, "action": "specific CLI command or procedure", "expected_outcome": "outcome"},
    {"priority": 2, "action": "...", "expected_outcome": "..."},
    {"priority": 3, "action": "...", "expected_outcome": "..."}
  ],
  "signals_used": ["signal_name = value (must exist in context)", "..."],
  "runbook_reference": "filename and section referenced"
}"""

class NOCCopilot:
    def __init__(self):
        self.rag = RAGPipeline()

    def _call_ollama(self, prompt: str) -> str:
        payload = {
            "model": OLLAMA_MODEL,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": 0.1,    # Low temp for deterministic structured output
                "top_p": 0.9,
                "num_predict": 1024,
                "stop": ["</s>", "[INST]"]
            }
        }
        resp = requests.post(OLLAMA_URL, json=payload, timeout=60)
        resp.raise_for_status()
        return resp.json().get("response", "")

    def _validate_citations(self, response: dict, context: str) -> dict:
        """
        Signal Citation Guard:
        Verify each item in signals_used exists in the injected context.
        Flag any signal not found as [UNCITED — verify manually].
        """
        validated_signals = []
        for signal in response.get("signals_used", []):
            signal_name = signal.split("=")[0].strip().split("(")[0].strip()
            if signal_name.lower() in context.lower():
                validated_signals.append(signal)
            else:
                validated_signals.append(f"{signal} [UNCITED — verify manually]")
        response["signals_used"] = validated_signals
        return response

    def _parse_json(self, raw: str) -> dict:
        """Extract and parse JSON from model output."""
        raw = raw.strip()
        # Strip markdown fences if present
        raw = re.sub(r'^```json\s*', '', raw)
        raw = re.sub(r'\s*```$', '', raw)
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            # Try to extract first JSON object
            match = re.search(r'\{.*\}', raw, re.DOTALL)
            if match:
                return json.loads(match.group())
            return {"predicted_issue": "Parse error", "confidence_score": 0.0,
                    "root_cause_hypothesis": raw[:500], "signals_used": [],
                    "recommended_actions": [], "causal_chain": [],
                    "affected_scope": {}, "time_to_impact_minutes": None,
                    "runbook_reference": "N/A"}

    def generate_response(self, alert: dict) -> dict:
        """Main entry: build context, call LLM, validate citations, return structured response."""
        context = self.rag.build_context(alert)
        prompt = f"[INST] {SYSTEM_PROMPT}\n\nCONTEXT:\n{context}\n\nGenerate the NOC Copilot response. [/INST]"
        raw = self._call_ollama(prompt)
        parsed = self._parse_json(raw)
        validated = self._validate_citations(parsed, context)
        return validated

    def answer_nl_query(self, user_question: str, recent_alerts: list = None) -> dict:
        """Handle free-text operator queries, e.g. 'What is wrong with 10.1.1.1?'"""
        # Build synthetic alert from question for RAG retrieval
        synthetic_alert = {
            "primary_signal": user_question,
            "hostname": "",
            "interface": "",
            "risk_level": "medium",
            "raw_features": {},
            "causal_chain": [],
            "affected_sites": [],
            "risk_score": 0.5
        }
        context = self.rag.build_context(synthetic_alert)
        if recent_alerts:
            context += "\n\n=== RECENT ACTIVE ALERTS ===\n"
            for a in recent_alerts[:3]:
                context += f"- {a.get('hostname')} {a.get('interface')}: {a.get('primary_signal')} (risk={a.get('risk_score')})\n"

        prompt = f"[INST] {SYSTEM_PROMPT}\n\nCONTEXT:\n{context}\n\nOPERATOR QUESTION: {user_question}\n\nAnswer in the required JSON format. [/INST]"
        raw = self._call_ollama(prompt)
        parsed = self._parse_json(raw)
        return self._validate_citations(parsed, context)
```

---

## File: llm/update_watcher.py

```python
"""
Offline Update Pipeline — watches knowledge_base/ for new or modified .txt files
and re-embeds them into ChromaDB without restarting the system.
"""
import time, os
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
from llm.chroma_setup import KnowledgeBaseBuilder

WATCH_PATH = "llm/knowledge_base/"

COLLECTION_MAP = {
    "runbook": "runbooks",
    "incident": "incidents",
    "topology": "topology",
    "ip_to": "topology",
    "map": "topology",
}

def infer_collection(filename: str) -> str:
    fname = filename.lower()
    for keyword, collection in COLLECTION_MAP.items():
        if keyword in fname:
            return collection
    return "runbooks"

class RunbookUpdateHandler(FileSystemEventHandler):
    def __init__(self):
        self.kb = KnowledgeBaseBuilder()

    def on_created(self, event):
        if not event.is_directory and event.src_path.endswith('.txt'):
            collection = infer_collection(os.path.basename(event.src_path))
            print(f"[UpdateWatcher] New file detected: {event.src_path} → {collection}")
            self.kb.ingest_document(collection, event.src_path)

    def on_modified(self, event):
        if not event.is_directory and event.src_path.endswith('.txt'):
            collection = infer_collection(os.path.basename(event.src_path))
            print(f"[UpdateWatcher] File modified: {event.src_path} → re-embedding")
            self.kb.ingest_document(collection, event.src_path)

def start_watcher():
    handler = RunbookUpdateHandler()
    observer = Observer()
    observer.schedule(handler, path=WATCH_PATH, recursive=False)
    observer.start()
    print(f"[UpdateWatcher] Watching {WATCH_PATH} for new runbooks...")
    try:
        while True:
            time.sleep(5)
    except KeyboardInterrupt:
        observer.stop()
    observer.join()
```

---

## Knowledge Base File Contents

### llm/knowledge_base/topology_map.txt

```
NETWORK TOPOLOGY — NOC MPLS/SD-WAN SIMULATION

Sites and Roles:
- Branch-1 (branch1-ce): Customer Edge router, AS 65001, serves Branch-1 office (~150 users)
  Management IP: 172.20.0.2 | Loopback: 10.0.0.1 | Uplink: eth1 → hub-pe eth1 (10.1.1.0/30) | Capacity: 1 Gbps
  VRFs: VOICE (RD 65000:10), DATA (RD 65000:20)

- Branch-2 (branch2-ce): Customer Edge router, AS 65002, serves Branch-2 office (~200 users)
  Management IP: 172.20.0.3 | Loopback: 10.0.0.2 | Uplink: eth1 → hub-pe eth2 (10.1.2.0/30) | Capacity: 1 Gbps
  VRFs: VOICE (RD 65000:10), DATA (RD 65000:20)

- Hub (hub-pe): Provider Edge — aggregates Branch-1 and Branch-2 traffic
  Management IP: 172.20.0.4 | Loopback: 10.0.0.3 | AS 65000
  Interfaces: eth1 (Branch-1), eth2 (Branch-2), eth3 (core-p uplink 10.1.3.0/30) | Core capacity: 10 Gbps
  VRFs: VOICE, DATA — termination and VPN stitching point

- Core-P (core-p): Provider Core — pure MPLS forwarding, no VRF
  Management IP: 172.20.0.5 | Loopback: 10.0.0.4 | AS 65000
  Interfaces: eth1 ← hub-pe, eth2 → dc-pe (10.1.4.0/30) | Capacity: 10 Gbps

- Datacenter (dc-pe): Provider Edge — DC services, application servers
  Management IP: 172.20.0.6 | Loopback: 10.0.0.5 | AS 65000
  VRFs: VOICE, DATA — DC-side VPN termination | App servers: 192.168.10.0/24

Traffic dependencies:
- Branch-1 and Branch-2 BOTH depend on hub-pe hub-spoke links for ALL traffic to DC
- If hub-pe eth1 (Branch-1 link) saturates, Branch-1 users lose DC connectivity
- If hub-pe eth3 (core uplink) saturates, BOTH branches lose DC connectivity
- If core-p → dc-pe (eth2) degrades, ALL sites lose datacenter access
```

### llm/knowledge_base/ip_to_router_map.txt

```
IP ADDRESS TO DEVICE MAPPING

Loopback Addresses (Router IDs):
10.0.0.1 → branch1-ce (Branch-1 Customer Edge, AS 65001)
10.0.0.2 → branch2-ce (Branch-2 Customer Edge, AS 65002)
10.0.0.3 → hub-pe (Hub Provider Edge, AS 65000)
10.0.0.4 → core-p (Core Provider Router, AS 65000)
10.0.0.5 → dc-pe (Datacenter Provider Edge, AS 65000)

Management Addresses (SSH / SNMP access):
172.20.0.2 → branch1-ce
172.20.0.3 → branch2-ce
172.20.0.4 → hub-pe
172.20.0.5 → core-p
172.20.0.6 → dc-pe

Link Subnets:
10.1.1.0/30 → branch1-ce eth1 (10.1.1.2) ↔ hub-pe eth1 (10.1.1.1)
10.1.2.0/30 → branch2-ce eth1 (10.1.2.2) ↔ hub-pe eth2 (10.1.2.1)
10.1.3.0/30 → hub-pe eth3 (10.1.3.1) ↔ core-p eth1 (10.1.3.2)
10.1.4.0/30 → core-p eth2 (10.1.4.1) ↔ dc-pe eth1 (10.1.4.2)

VRF to Service Mapping:
VOICE (RD 65000:10) → VoIP and video conferencing traffic, DSCP EF (0xB8), SLA: latency <50ms, loss <0.1%
DATA (RD 65000:20) → Business data applications, DSCP AF11 (0x28), SLA: latency <200ms
```

### llm/knowledge_base/congestion_runbook.txt

```
RUNBOOK: Interface Congestion and Saturation

Symptom: Interface utilisation >80% sustained for >5 minutes. Discards_out counter increasing.
         QoS queue drops visible in syslog. Branch users reporting slow application response.

Section: Hub-Spoke Saturation
When hub-pe aggregation interfaces (eth1, eth2) or core uplink (eth3) approach saturation:
1. Identify top talkers: run "show ip cache flow" or check NetFlow records in NOC dashboard
2. Apply traffic shaping immediately:
   config terminal
   interface eth3
   traffic-shape rate 800000000  (shape to 800 Mbps to create headroom)
   end
3. Protect VOICE VRF: ensure QoS policy gives VOICE class minimum 20% guaranteed bandwidth
   policy-map MPLS-QOS
    class VOICE
     bandwidth percent 25
     queue-limit 64 packets
4. If congestion persists >15 min: open capacity upgrade ticket for ISP
5. Pre-stage failover: verify alternate path via BGP is available in routing table
   show ip bgp | grep ">"

Expected outcome: VOICE SLA preserved within 2 minutes, DATA class rate-limited.

Section: Branch Uplink Congestion
If branch uplink (1 Gbps) is saturated:
1. Check for backup transfers or rogue devices: review NetFlow top-N in dashboard
2. Rate-limit DATA class on branch CE:
   policy-map BRANCH-LIMIT
    class DATA
     police rate 500000000 bps
3. Coordinate with branch IT to defer large backups to off-hours
```

### llm/knowledge_base/bgp_flap_runbook.txt

```
RUNBOOK: BGP Session Flapping and Instability

Symptom: BGP peer transitioning between Established and Idle/Active states.
         Syslog showing "%BGP-5-ADJCHANGE: neighbor X.X.X.X Down" messages.
         Route count fluctuating. Hold-timer dropping below 20 seconds.

Precursors to watch BEFORE full flap:
- hold_time_s dropping below 18 (from default 90): indicates keepalive loss
- updates_received spiking >50% above baseline: route churn upstream
- State transitions >3 per minute: imminent session drop

Immediate Actions:
1. Check physical connectivity of affected interface:
   show interface eth1 | include "line protocol"
2. Check BGP neighbor detail:
   show bgp neighbor X.X.X.X | include "BGP state|Hold time|Keepalives"
3. If hold-timer stress confirmed, increase keepalive frequency temporarily:
   router bgp 65000
    neighbor X.X.X.X timers 10 30   (10s keepalive, 30s hold)
4. Enable route dampening to prevent cascade:
   router bgp 65000
    bgp dampening 15 750 2000 60
5. Check for MPLS LDP adjacency on same link — LDP flap can cause BGP stress:
   show mpls ldp neighbor | include "State"

Do NOT clear BGP sessions unless instructed — this extends convergence time.
Expected outcome: Keepalive frequency increase stabilises session within 2-3 minutes.
```

### llm/knowledge_base/past_incidents.txt

```
PAST INCIDENT LOG

INCIDENT-001 | 2024-11-14 09:32 UTC
Symptom: Branch-1 users reported VoIP call drops starting 09:15. NOC detected 45-minute congestion buildup.
Root Cause: Large firmware download from DC by branch IT team saturated hub-pe eth1 (Branch-1 link).
Detection: Prophet forecast at 08:22 predicted breach at 09:10 (48-min lead time).
Resolution: Applied traffic shaping on hub-pe eth1, deferred firmware download to 20:00.
Duration: 28 minutes until SLA restored.

INCIDENT-002 | 2024-12-03 14:17 UTC
Symptom: BGP route flapping between hub-pe and branch2-ce. branch2 lost DC connectivity for 4 min.
Root Cause: core-p interface eth1 experiencing intermittent packet loss (2%) causing LDP adjacency stress → BGP hold-timer drops.
Detection: BGP-FSM rule engine detected HOLD_STRESS 6 minutes before session dropped.
Resolution: Identified lossy cable on core-p eth1 (discards_in=847 in 5 min). Rerouted via alternate path.
Duration: 4 minutes. Prevented future occurrence: added cable replacement to maintenance window.

INCIDENT-003 | 2025-01-22 03:45 UTC
Symptom: All branches lost DC connectivity simultaneously for 12 minutes.
Root Cause: Software bug in core-p caused LDP restart at 03:44. All MPLS tunnels dropped simultaneously.
Detection: GNN blast radius showed all 4 nodes at critical risk within 30 seconds of core-p anomaly.
Resolution: core-p LDP auto-restarted. BGP reconverged within 8 minutes.
Lesson: Added core-p LDP graceful restart to prevent future impact.

INCIDENT-004 | 2025-02-10 11:30 UTC
Symptom: VoIP quality degraded on both branches, data traffic unaffected.
Root Cause: QoS policy misconfiguration — DSCP EF reclassified to best-effort after config push.
Detection: Isolation Forest detected latency anomaly only on VOICE VRF while DATA remained normal (unusual pattern).
Resolution: Rolled back policy configuration. VoIP SLA restored within 90 seconds.
Lesson: Added QoS config validation check to change management process.
```
