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
