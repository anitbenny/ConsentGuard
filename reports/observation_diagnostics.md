# Raw-observation diagnostics

Independently checked 720 completed trials and 1149402 recorded responses against their CSV counters.

Source: runs/propagation_full CSVs and their hashed raw JSON observations. The complete per-configuration denial counts are in denial_reasons.csv.

| Design | First analytics denial reason | Trials |
|---|---|---:|
| b1 | flag | 90 |
| b2 | none | 1 |
| b2 | revoked | 89 |
| h | cm_down | 8 |
| h | none | 2 |
| h | revoked | 530 |

| Caller | Non-revocation denial reason | Responses |
|---|---|---:|
| agent | cm_down | 8 |
| agent | replay | 1 |
| analytics | cm_down | 14 |
| analytics | replay | 2 |
| delivery | cm_down | 10 |
| delivery | replay | 2 |

A cm_down denial reflects failure-policy enforcement after a status-fetch failure; it does not by itself demonstrate that revocation was learned. Processor unavailability remains separate from HTTP policy denials. Generic error denials, if present, are retained as unexpected failures. Agent denials are reported separately from delivery false denials.

Last-grant time is zero when no post-withdrawal request succeeded. That sentinel does not assert instantaneous propagation. Censored trials do not establish settled enforcement.
