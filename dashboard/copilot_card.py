"""
Copilot Response Card — renders structured LLM JSON response as formatted UI.
"""
import streamlit as st

RISK_COLOURS = {"low": "#00cc66", "medium": "#ffaa00", "high": "#ff6600", "critical": "#ff3333"}
CONFIDENCE_EMOJI = {range(0,40): "🟡", range(40,70): "🟠", range(70,101): "🔴"}

def _conf_badge(score: float) -> str:
    pct = int(score * 100)
    colour = "#ff3333" if pct > 70 else "#ffaa00" if pct > 40 else "#00cc66"
    return f'<span style="background:{colour};color:white;padding:2px 8px;border-radius:4px;font-size:12px;font-weight:600">{pct}% confidence</span>'

def render_copilot_card(response: dict):
    if not response:
        return
    conf  = response.get("confidence_score", 0)
    issue = response.get("predicted_issue", "Unknown")
    tti   = response.get("time_to_impact_minutes")

    # Header
    st.markdown(f"""
        <div style='background:#1a1f2e;border:1px solid #333;border-radius:8px;padding:12px;margin-bottom:8px'>
            <div style='font-size:14px;font-weight:600;color:#eee;margin-bottom:6px'>⚠️ {issue}</div>
            <div>{_conf_badge(conf)}</div>
            {('<div style="color:#ff6600;font-size:13px;margin-top:6px">⏱️ Time to impact: <b>' + str(tti) + ' minutes</b></div>') if tti else ''}
        </div>
    """, unsafe_allow_html=True)

    # Root cause
    with st.expander("🔍 Root Cause Hypothesis", expanded=True):
        st.write(response.get("root_cause_hypothesis", ""))

    # Causal chain
    chain = response.get("causal_chain", [])
    if chain:
        with st.expander("🔗 Causal Chain", expanded=True):
            for i, event in enumerate(chain):
                colour = "#ff3333" if i > 1 else "#ffaa00" if i == 1 else "#00cc66"
                st.markdown(f'<div style="color:{colour};font-size:12px;padding:2px 0">{i+1}. {event}</div>', unsafe_allow_html=True)

    # Affected scope
    scope = response.get("affected_scope", {})
    if scope:
        sites = scope.get("sites", [])
        services = scope.get("services", [])
        if sites:
            pills = " ".join([f'<span style="background:#2d2d3d;color:#aaa;padding:2px 8px;border-radius:4px;font-size:11px;margin:2px">{s}</span>' for s in sites])
            st.markdown(f"**Affected Sites:** {pills}", unsafe_allow_html=True)
        if services:
            st.markdown(f"**Services at risk:** {', '.join(services)}")

    # Recommended actions
    actions = response.get("recommended_actions", [])
    if actions:
        st.markdown("**📋 Recommended Actions:**")
        for action in actions:
            p = action.get("priority", "")
            a = action.get("action", "")
            o = action.get("expected_outcome", "")
            st.markdown(f"`P{p}` {a}")
            if o:
                st.caption(f"→ {o}")

    # Signal citations (hallucination guard)
    signals = response.get("signals_used", [])
    if signals:
        with st.expander("📊 Signals Used (Citation Verification)"):
            for sig in signals:
                is_uncited = "[UNCITED" in sig
                colour = "#ff4444" if is_uncited else "#888"
                st.markdown(f'<div style="color:{colour};font-size:11px;font-family:monospace">• {sig}</div>', unsafe_allow_html=True)

    # Runbook reference
    ref = response.get("runbook_reference", "")
    if ref:
        st.caption(f"📖 Runbook: {ref}")
