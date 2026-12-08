# Incident drill: post-withdrawal analytics access

Source: `runs/ir_drill.json`. Stack evidence: `runs/stack_5/b589dd65ff44`. Design: b2.

Owner: incident lead. Technical containment: service owner. Control remediation: security lead. Purpose, legal-basis and notification assessment: DPO. These are assigned lab roles.

| Stage | Recorded UTC time | Observation or action |
|---|---|---|
| Detect | 2026-11-16T15:15:23.743028+00:00 | Audit shows analytics access after withdrawal on the B2 baseline. |
| Triage | 2026-11-16T15:15:23.743028+00:00 | Processor analytics; principal P001; grants=1; fields=1. |
| Contain | 2026-11-16T15:15:23.756647+00:00 | Service owner refreshed signed status; the next analytics call was denied as revoked. |
| Notify | 2026-11-16T15:15:23.756647+00:00 | Internal drill record to DPO: synthetic post-withdrawal processing requires incident assessment. |
| Recover | 2026-11-16T15:15:23.756647+00:00 | Service owner begins continuous recovery observations. |
| Close | 2026-11-16T15:15:33.764238+00:00 | Incident lead preserves evidence and assigns cache-policy review to the service owner. |

Withdrawal recorded at 2026-11-16T15:15:23.512706+00:00. Processor: analytics; pseudonymous principal: P001. Observed post-withdrawal grants: 1; fields exposed: 1. First/last audited grant: 2026-11-16T15:15:23.729944+00:00 through 2026-11-16T15:15:23.729944+00:00.

Forced stale-cache fallback used: False. The containment check returned HTTP 403. Recovery observed 219 further denied requests over 10.0071 seconds (requested window: 10 seconds).

Notification is an internal drill record addressed to the DPO; no external message or regulatory notification is sent by this script. The recipient processor belongs to the same fiduciary in the lab, but that role alone would not resolve a real breach assessment. The data is synthetic. This is an educational late-enforcement incident assessment, not a determination that real post-withdrawal access is exempt from breach obligations.

Root cause: B2 periodically refreshes revocation and permits access using its last accepted status between refreshes. Closure owner: incident lead. The service owner must review the measured cache/failure policy; the security lead must preserve scope controls; the DPO must review any proposed legal exception.

Remaining uncertainty: audit timestamps record server-side completion, whereas campaign metrics classify requests by client send time. In-flight responses can cross the withdrawal boundary. Finite recovery observations do not prove permanent cessation. This lab does not measure adversarial host compromise or off-platform copies.

Raw evidence SHA-256: `8fefe4d1bd0a5df9bb1d8258fa77f1cf2b2abf77a59af287096f7c23f0e473a3`.
