## Diagnostic hardening and separate H reruns

Sources: `runs/hardening/manifest.json`, `runs/hardening/results.json`, `runs/rerun_hardening_push.csv` and `runs/rerun_hardening_poll.csv`. Original campaign rows and results are preserved.

Separate configurations=2; repetitions per configuration=30; completed trials=60; observation window=60 seconds. Only the originally affected normal-condition H push/poll configurations were rerun. This diagnostic source version changes audit detail, not the default enforcement/retry policy. Independent concurrent workers and host load differ from the historical campaign; this is not a paired comparison. Targeted regression checks overlapped the diagnostic campaign; the final full suite ran after it.

| Mode | TTL s | Trials | Delivery requests | False denials | Unavailable delivery | Late analytics grants | Censored | First denial median s | Last grant median s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| push | 5 | 30 | 13636 | 1 | 0 | 0 | 0 | 0.492549 | 0.333363 |
| poll | 5 | 30 | 13613 | 1 | 0 | 0 | 0 | 2.520345 | 2.366791 |

Original normal-condition H false denials remain 2 over 70340 delivery requests. The original zero-false-denial criterion remains **NOT MET**. The new reruns do not replace, subtract from or pool with that result.

Observed cm_down audit events across rerun processors (including warmup/refresh)=6; exception types={"ReadError": 3, "RemoteProtocolError": 3}; cause categories={"connection_interrupted": 3, "connection_reset": 1, "transport_or_os_error": 2}.

Interpreted exception-chain causes={"connection_aborted": 2, "connection_interrupted": 3, "connection_reset": 1}. ConnectionAbortedError is reported as connection aborted while retaining the audit's original generic transport/OS category and numeric code. This does not identify which software aborted it.

| Mode | Processor | Principal / operation | Exception type | Cause types | OS codes / HTTP status | Safe message | Category | Audit row |
|---|---|---|---|---|---|---|---|---|
| push | delivery | P018 / delivery | RemoteProtocolError | RemoteProtocolError | [] / None | Server disconnected without sending a response. | connection_interrupted / connection_interrupted | runs/stack_130/823984531b71/delivery/pep.db:16139 |
| push | delivery | P025 / order_status | ReadError | ReadError, ConnectionAbortedError | [10053] / None | Status fetch failed with a transport or operating system error. | transport_or_os_error / connection_aborted | runs/stack_130/823984531b71/delivery/pep.db:23125 |
| push | analytics | P003 / analytics | RemoteProtocolError | RemoteProtocolError | [] / None | Server disconnected without sending a response. | connection_interrupted / connection_interrupted | runs/stack_130/823984531b71/analytics/pep.db:1256 |
| push | analytics | P023 / analytics | ReadError | ReadError, ConnectionAbortedError | [10053] / None | Status fetch failed with a transport or operating system error. | transport_or_os_error / connection_aborted | runs/stack_130/823984531b71/analytics/pep.db:10520 |
| poll | delivery | P010 / delivery | ReadError | ReadError, ConnectionResetError | [10054] / None | Status fetch connection was reset. | connection_reset / connection_reset | runs/stack_131/f6c3ad95b3fb/delivery/pep.db:9235 |
| poll | analytics | P009 / analytics | RemoteProtocolError | RemoteProtocolError | [] / None | Server disconnected without sending a response. | connection_interrupted / connection_interrupted | runs/stack_131/f6c3ad95b3fb/analytics/pep.db:3991 |

Root-cause attribution applies to the new rows shown above: the recorded exception identifies the failed status-fetch operation and its transport/HTTP category. A remote peer disconnect without a response establishes transport failure, not a proven timeout, TCP reset or busy issuer. The reason the peer closed the connection is not established by these audits. The original historical exceptions remain unknown and cannot be retroactively identified by similar new failures.

### Delivery false-denial attribution in the separate rerun

| Mode | CSV rep | Principal | Reason | Exception type | Category | Audit row |
|---|---:|---|---|---|---|---|
| push | 17 | P018 | cm_down | RemoteProtocolError | connection_interrupted | runs/stack_130/823984531b71/delivery/pep.db:16139 |
| poll | 9 | P010 | cm_down | ReadError | connection_reset | runs/stack_131/f6c3ad95b3fb/delivery/pep.db:9235 |

Every listed delivery denial matches a unique audit row inside the client send/receive interval, and its delivery consent is present and unwithdrawn. Exact observations and neighboring responses are retained in runs/hardening/results.json. These are genuine fail-closed availability costs, not revocation successes or harness counting errors.

No fetch timeout was observed in the diagnostic rerun; the conditional one-retry variant was not triggered. A forced stopped-service regression test can produce a connection timeout; that is controlled outage evidence, not a normal-condition campaign finding. No retry result is substituted for original H.

The private processor audit now records exception type, a safe message, category, underlying cause types, numeric OS codes and HTTP status when available. Arbitrary exception text is omitted; only allowlisted messages are retained to exclude URLs, credentials, tokens, response bodies and local paths. A remote disconnect is not proof of a TCP reset, and HTTP service unavailable is not proof that the consent service was busy. Data denials and swallowed notify/admin refresh cm_down failures all retain details. Public responses retain the stable cm_down reason without exposing diagnostics.

Matrix confirmation: the original campaign has 24 configurations, with 30 repetitions each. B1 A12=NOT_APPLICABLE; B1 A9=SUCCEEDED. Source: original manifest and reports/attack_matrix.csv.

Saved runtime context: versions={"fastapi": "0.163.0", "httpcore": "1.0.9", "httpx": "0.28.1", "uvicorn": "0.54.0"}; HTTP client keepalive expiry seconds=5.0; server keepalive timeout seconds=5. These defaults provide reproducibility context and do not prove why a specific connection was closed. Source: runs/hardening/runtime_context.json.

### Full-suite validation isolation

The initial full suite recorded {"errors": 0, "failures": 1, "skipped": 0, "tests": 86}. Its failure was the immutable-source guard rejecting the existing fixed outage-smoke directory after hardening changed source bytes. The failure record is retained in runs/hardening/initial_validation_failure. Existing test source, assertions and the manifest guard were not changed. The full suite was then run from a byte-verified fresh source snapshot at runs/hardening_validation/1795328475664763100, with separate run storage. Its outage smoke completed 12 real trials at 75 seconds each. These are integration-test observations, not replacements for the original outage campaign or diagnostic H reruns. Source: runs/hardening/validation_snapshot.json and the snapshot's outage smoke manifest/checkpoints.
