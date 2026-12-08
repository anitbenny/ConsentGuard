# Risk register

Generated from completed campaigns and attack evidence.

Likelihood and impact are qualitative engineering judgments, not estimated incident probabilities. Before/after cells use likelihood / impact. Controls reduce opportunity; they do not reduce the consequences of a successful disclosure. No residual risk is treated as eliminated.

| Risk | Control | Accountable roles | Before | After | Evidence and residual risk |
|---|---|---|---|---|---|
| Post-withdrawal use | H status checks, notification, persisted version/hash; review propagation lag | Service owner; DPO | high / high | medium / high | H observed maximum last-grant time 28.9459 s; late grants 0; censored trials 4. Residual lag and finite windows remain. Source: reports/propagation_summary.csv. |
| Token theft or misuse | Holder proof, signed requests, nonce replay protection, purpose/audience/field checks | Security lead | high / high | low / high | H A2=BLOCKED, A9=BLOCKED, A11=BLOCKED; host/key compromise and PEP bypass remain outside these controls. Source: reports/attack_matrix.csv. |
| Consent-service outage | Measured failure policy, freshness bounds, restore service and refresh status | Service owner; incident lead | medium / high | medium / high | Chosen fail=closed, TTL=5 s: median false denials 27, median post-withdrawal grants 0; decision branch 1. Source: reports/decision.json and reports/outage_summary.csv. |

The DPO reviews purpose and legal-basis exceptions; the service owner owns availability and propagation targets; the security lead owns scope and key controls; the incident lead owns containment and recovery. A measured delay is not a legal safe harbour. Censored last-grant times are observations, not proven settling bounds.
