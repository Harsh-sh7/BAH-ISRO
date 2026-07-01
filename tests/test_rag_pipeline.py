import pytest
import os
from llm.chroma_setup import KnowledgeBaseBuilder
from llm.rag_pipeline import RAGPipeline
from llm.copilot import NOCCopilot

def test_rag_pipeline_context():
    # Make sure knowledge base map files exist or are mock ingested
    builder = KnowledgeBaseBuilder()
    builder.ingest_all()

    pipeline = RAGPipeline()
    alert = {
        "hostname": "hub-pe",
        "interface": "eth1",
        "risk_level": "critical",
        "primary_signal": "utilization_pct trending to 91% in 11 min",
        "time_to_impact_minutes": 11,
        "affected_sites": ["branch1", "branch2"],
        "causal_chain": ["Test event"],
        "raw_features": {}
    }
    context = pipeline.build_context(alert)
    assert len(context) > 0
    assert "hub-pe" in context
    assert "eth1" in context

def test_signal_citation_guard():
    copilot = NOCCopilot()
    context = "hub-pe eth1 utilization_pct = 78.3"
    response = {
        "signals_used": ["hub-pe eth1 utilization_pct = 78.3", "core-p packet_loss = 5%"]
    }
    validated = copilot._validate_citations(response, context)
    assert "verify manually" not in validated["signals_used"][0]
    assert "[UNCITED — verify manually]" in validated["signals_used"][1]
