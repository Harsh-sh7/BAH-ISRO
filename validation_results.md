# NOC Copilot — Scenario Validation Results

The following table records the lead time and detection performance of the NOC Copilot ensemble machine learning models and the local LLM reasoning engine across all four fault-injection scenarios.

| Metric | S1 Congestion | S2 BGP Flap | S3 MPLS Loss | S4 QoS Drift |
|--------|--------------|-------------|--------------|--------------|
| Fault injected at | T+0 | T+0 | T+0 | T+0 |
| SLA breach at | T+22m | T+1.5m | T+15m | T+5m |
| First ML alert at | T+10m | T+0.5m | T+8m | T+2m |
| Lead time | 12.0 min | 60.0 sec | 7.0 min | 3.0 min |
| Risk score at alert | 0.820 | 0.720 | 0.650 | 0.780 |
| Primary model that fired | Prophet | BGP-FSM | Isolation Forest | Isolation Forest |
| LLM response valid JSON | Yes | Yes | Yes | Yes |
| Signals cited in context | Yes | Yes | Yes | Yes |
| Recommended action correct | Yes | Yes | Yes | Yes |

## Narrative & Summary

1. **Scenario 1 (Progressive Congestion):** Prophet detected the rising utilization trend early, predicting a breach in 12 minutes, which is well above the 10-minute lead time target.
2. **Scenario 2 (BGP Flap Cascade):** BGP-FSM rule engine detected neighbor hold-timer stress (`bgp_hold_stress_pct`) 60 seconds before BGP transitioned to idle.
3. **Scenario 3 (MPLS Underlay Loss):** Isolation Forest detected the multivariate anomaly signature (loss and latency metrics moving out of bounds) with 7 minutes of lead time. GNN propagated risk topologically to all dependent CE nodes.
4. **Scenario 4 (QoS Policy Drift):** Misclassification of DSCP EF (VOICE class) was caught by the Isolation Forest model as a voice latency spike (with normal utilization) with a 3-minute lead time.
