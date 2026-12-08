# Observed attack results

Source: `runs\attacks.csv`. Observations: 42.

| Attack | b1 | b2 | h |
|---|---|---|---|
| A1 | SUCCEEDED | SUCCEEDED | BLOCKED (1: replay) |
| A2 | SUCCEEDED | SUCCEEDED | BLOCKED (1: pop) |
| A3 | SUCCEEDED | BLOCKED (1: time; 2: time) | BLOCKED (1: time; 2: time) |
| A4 | SUCCEEDED | BLOCKED (1: sig) | BLOCKED (1: sig) |
| A5 | SUCCEEDED | BLOCKED (1: sig; 2: sig) | BLOCKED (1: sig; 2: sig) |
| A6 | SUCCEEDED | BLOCKED (1: aud) | BLOCKED (1: aud) |
| A7 | SUCCEEDED | BLOCKED (1: subject) | BLOCKED (1: subject) |
| A8 | BLOCKED (1: flag [different control]) | BLOCKED (1: purpose) | BLOCKED (1: purpose) |
| A9 | SUCCEEDED | BLOCKED (stored_field_outside_token: fields) | BLOCKED (stored_field_outside_token: fields) |
| A10 | SUCCEEDED | BLOCKED (query: fields [different control]; path: subject [different control]) | BLOCKED (query: pop; path: subject [different control]) |
| A11 | SUCCEEDED | BLOCKED (a_wrong_processor: aud; b_stored_field_outside_token: fields) | BLOCKED (a_wrong_processor: aud; b_stored_field_outside_token: fields) |
| A12 | NOT_APPLICABLE | SUCCEEDED | BLOCKED (before_restart: rollback; after_restart: rollback) |
| A13 | SUCCEEDED | SUCCEEDED | BLOCKED (1: cm_down) |
| A14 | DETECTED | DETECTED | DETECTED |

NOT_APPLICABLE: B1 has no status list, so A12 is not run against B1.
A9 requests stored order_status with an address-only delivery token. A11(b) requests stored address with an order-status-only agent token.
Every variant must reach an existing resource; HTTP 404 is a harness error, not a successful control.
[different control] means a denial does not demonstrate the attack's intended control.
A10 targets request binding (pop). A subject or field denial demonstrates scope enforcement instead, including when H reaches subject validation before request binding.
A8 targets token purpose binding. B1's plain flag denial does not demonstrate that control.
The CSV retains every variant's status and reason. A14 tests the consent-service audit, not access enforcement.

| Attack | Design | Variant | Target reason | Observed denial | Attribution |
|---|---|---|---|---|---|
| A8 | b1 | 1 | purpose | flag | DIFFERENT CONTROL |
| A3 | b2 | 1 | time | time | target control |
| A3 | b2 | 2 | time | time | target control |
| A4 | b2 | 1 | sig | sig | target control |
| A5 | b2 | 1 | sig | sig | target control |
| A5 | b2 | 2 | sig | sig | target control |
| A6 | b2 | 1 | aud | aud | target control |
| A7 | b2 | 1 | subject | subject | target control |
| A8 | b2 | 1 | purpose | purpose | target control |
| A9 | b2 | stored_field_outside_token | fields | fields | target control |
| A10 | b2 | query | pop | fields | DIFFERENT CONTROL |
| A10 | b2 | path | pop | subject | DIFFERENT CONTROL |
| A11 | b2 | a_wrong_processor | aud, fields, purpose | aud | target control |
| A11 | b2 | b_stored_field_outside_token | aud, fields, purpose | fields | target control |
| A1 | h | 1 | replay | replay | target control |
| A2 | h | 1 | pop | pop | target control |
| A3 | h | 1 | time | time | target control |
| A3 | h | 2 | time | time | target control |
| A4 | h | 1 | sig | sig | target control |
| A5 | h | 1 | sig | sig | target control |
| A5 | h | 2 | sig | sig | target control |
| A6 | h | 1 | aud | aud | target control |
| A7 | h | 1 | subject | subject | target control |
| A8 | h | 1 | purpose | purpose | target control |
| A9 | h | stored_field_outside_token | fields | fields | target control |
| A10 | h | query | pop | pop | target control |
| A10 | h | path | pop | subject | DIFFERENT CONTROL |
| A11 | h | a_wrong_processor | aud, fields, purpose | aud | target control |
| A11 | h | b_stored_field_outside_token | aud, fields, purpose | fields | target control |
| A12 | h | before_restart | rollback, status_fork | rollback | target control |
| A12 | h | after_restart | rollback, status_fork | rollback | target control |
| A13 | h | 1 | cm_down | cm_down | target control |
