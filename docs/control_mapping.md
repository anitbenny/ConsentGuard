# Educational control mapping

This is a forward-looking engineering prototype, not a current-compliance claim. Educational mapping, not legal advice. The controls address technical fragments of duties; they do not establish valid real-world consent.

| Obligation or scenario | Implemented control | Owner | Test ID | Executed result |
|---|---|---|---|---|
| DPDP s.6(1) | Affirmative action, current notice, purpose and category restrictions | DPO; security lead | `tests/test_stage3.py::test_consent_validation` | PASS (passed=8, failed=0, skipped=0) |
| DPDP s.6(4); GDPR Art.7(3) | CLI withdrawal flow and measured steps/time | Service owner | `tests/test_cli.py::test_cli_consent_and_withdrawal_steps` | PASS (passed=1, failed=0, skipped=0) |
| DPDP s.6(5) | Purpose-specific withdrawal preserves separate valid delivery consent and prior evidence | DPO; service owner | `tests/test_stage3.py::test_receipt_traceability_and_independent_withdrawal` | PASS (passed=1, failed=0, skipped=0) |
| DPDP s.6(6) | Revocation propagation with separate outage/unavailability accounting | Service owner; incident lead | `tests/test_stage8.py::test_observation_semantics` | PASS (passed=4, failed=0, skipped=0) |
| DPDP s.6(6), exception boundary | Explicit reason, provision and owner; annotation never restores access | DPO | `tests/test_stage3.py::test_authenticated_ack_and_legal_annotation` | PASS (passed=1, failed=0, skipped=0) |
| DPDP s.6(10) | Signed receipt, stored notice hash and token-to-event audit | DPO; security lead | `tests/test_stage3.py::test_orphan_and_registration_security` | PASS (passed=1, failed=0, skipped=0) |
| CERT-In agent authorization scenario | Audience, purpose and fields enforced on agent calls (A11) | Security lead | `tests/test_attacks.py::test_complete_attack_matrix` | PASS (passed=1, failed=0, skipped=0) |
| Payload-blind design boundary | Sealed data at processors and selected-canary inspection | Security lead | `tests/test_stage6.py::test_hardened_end_to_end_and_canary` | PASS (passed=1, failed=0, skipped=0) |

The completed propagation campaign records 720 repetitions; the outage campaign records 180. See the generated propagation and outage summaries for exposure, censoring, confidence intervals and availability costs.

Measured give steps: 3; withdrawal steps: 2; withdrawal step comparison: PASS. Source: reports/ease_of_withdrawal.json. This is not a participant usability study.

A11 evidence for CIAD-2026-0049: H BLOCKED; reasons=aud, fields; B1 SUCCEEDED. Source: reports/attack_matrix.csv.

The archived commencement instruments yield 2027-05-13 for main consent duties and 2026-11-13 for s.6(9)/Rule 4, using the printed Gazette date. Verification, the corrigendum, authoritative links and scope limits are recorded in [legal_sources.md](legal_sources.md). Verify the operative instruments again before submission.

Selected canaries were not found in the inspected files when the referenced test passed. This does not prove absence of all payloads or personal data. The service retains pseudonymous consent metadata. The status format is adapted from W3C Bitstring Status List v1.0; no full credential-format or consent-record standard conformance is claimed.

Executed test source: `runs/keepalive_repro/tests.xml`.
