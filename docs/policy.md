# Consent and purpose-enforcement policy

## Enterprise security policy (ESSP)

The fiduciary processes personal data only for consented purposes in this lab's consent pathway and assigns a DPO and service owners. Any proposed processing on another legal basis requires a documented provision, reason and accountable owner, reviewed by the DPO; a database annotation is evidence of that review requirement, not automatic authorization.

## Issue-specific policy (ISSP)

Processors must enforce consent on every access. Withdrawal must reach participating processors; post-withdrawal use enters the incident-review workflow. The incident lead assesses the actual access, timing, data and authorization, while the DPO assesses legal consequences. The service owner measures propagation and availability; the security lead maintains scope and key controls.

Observed H late grants after the first denial: 0. Normal-condition H delivery false denials: 2. B2 exposed fields after withdrawal: 3898. Source: reports/propagation_summary.csv. These observations govern the residual-risk discussion; they do not establish permanent cessation or a legally reasonable deadline.

## System-specific policy (SysSP)

Analytics credentials may request order_history only with a valid analytics-scoped token. The order agent may request order_status only. Check subject, audience, purpose, fields and the applicable request/revocation controls before decryption.

| Rule example | Evidence | Observed result |
|---|---|---|
| Reject wrong processor audience; H satisfies this tested scope rule | A6, reports/attack_matrix.csv | BLOCKED; reasons=aud |
| Reject a stored field outside token scope; H satisfies this tested scope rule | A9, reports/attack_matrix.csv | BLOCKED; reasons=fields |
| Reject agent scope expansion; H satisfies this tested scope rule | A11, reports/attack_matrix.csv | BLOCKED; reasons=aud, fields |
| B1 violates stored-field scope rule | A9, reports/attack_matrix.csv | SUCCEEDED |

The full attack matrix records each denial reason and flags blocks caused by a different control. A successful scope check does not prove request binding. The incident response procedure and executed timeline are in ir_drill_record.md. Roles are lab responsibilities, not claims that named staff or a registered Consent Manager exist.
