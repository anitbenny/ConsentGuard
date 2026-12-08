# Acceptance evidence

| Criterion | Observed result | Evidence |
|---|---|---|
| Token, issuer, subject and signed-query rejection | PASS | runs/keepalive_repro/tests.xml; tests/test_stage1.py; tests/test_stage4.py |
| Status bit order and restart rollback rejection | PASS | runs/keepalive_repro/tests.xml; tests/test_stage2.py; tests/test_stage6.py; reports/attack_matrix.csv |
| No H delivery false denial under normal conditions | NOT MET | reports/propagation_summary.csv; reports/h_false_denials.md; runs/false_denial_investigation.json |
| Offline late grants and B2 reconnect behavior recorded | PASS | reports/propagation_summary.csv; reports/observation_diagnostics.md |
| Selected canaries absent from inspected files | PASS | runs/keepalive_repro/tests.xml; tests/test_stage6.py::test_hardened_end_to_end_and_canary |
| Stored token/event mapping and deliberately injected orphan | PASS | runs/governance.json; reports/orphan_audit.txt |
| Withdrawal step count no greater than give | PASS | reports/ease_of_withdrawal.json |
| Complete attack observations without harness errors | PASS | runs/attacks.csv; reports/attack_matrix.csv |
| Outage decision rule, branch and intervals generated | PASS | reports/decision.json; reports/outage_summary.csv |
| Demonstration and owned-service cleanup | PASS | runs/final_demo.json; runs/final_process_check.json |

## H normal-condition false-denial investigation

Source: `runs/false_denial_investigation.json`; all rows below are generated from original campaign CSV/raw observations and read-only processor/consent databases. Rep is the zero-based CSV value; repetition is its human-readable ordinal. No original campaign CSV or raw observation was changed.

Matched processor denials: 2 over 180 normal-condition H trials and 70340 delivery requests. Audit reason counts: `cm_down`=2.

| Mode | TTL s | CSV rep | Repetition | Principal | HTTP | Audit reason | Audit rowid | Send s after t0 | Receive s after t0 |
|---|---:|---:|---:|---|---:|---|---:|---:|---:|
| push | 5 | 19 | 20 | P020 | 403 | cm_down | 14987 | 5.820107 | 5.948083 |
| poll | 5 | 16 | 17 | P017 | 403 | cm_down | 5877 | 35.605078 | 35.686634 |

Raw responses and processor audit agree on cm_down while delivery consent remains active. The harness correctly counts a genuine fail-closed availability denial. The initial investigation established no measurement-code bug. The user subsequently authorized separate diagnostic hardening reruns, reported below; these do not replace the original data.

cm_down aggregates HTTP/transport and OS errors while fetching status. The historical exception type and message were not recorded. A timeout, issuer HTTP error, connection failure or load as the underlying cause cannot be distinguished from these records. Both observed response durations are shorter than the configured timeout; calling either a proven timeout would overstate the evidence.

Fail-closed preserves the authorization/freshness boundary when fresh status cannot be obtained, at the cost of denying otherwise legitimate delivery requests. Fail-open improves availability but can permit withdrawn processing. Increasing TTL, retrying or serving stale status changes latency, load or the revocation-exposure bound and requires a separately declared experiment rather than erasing these observations.

The original zero-false-denial acceptance requirement remains **NOT MET**. Root-cause attribution to a timeout or host load remains unresolved; the fail-closed behavior and the measurement are established.

## Exact evidence locations

- push, CSV rep=19: `runs/stack_0/97f15e57c794/trial_19.json`, observation index 100; `runs/stack_0/97f15e57c794/delivery/pep.db`, rowid=14987; audit UTC=2026-11-15T17:29:16.190598+00:00. The recorded address consent is not withdrawn.
- poll, CSV rep=16: `runs/stack_0/17f3a67e1337/trial_16.json`, observation index 823; `runs/stack_0/17f3a67e1337/delivery/pep.db`, rowid=5877; audit UTC=2026-11-16T03:46:31.047901+00:00. The recorded address consent is not withdrawn.

## Controlled policy verification

Separate deterministic HTTP transport diagnostics exercise an expired status cache; they are not additional campaign repetitions and do not identify the historical exception subtype.

| Injected failure | Failure mode | Observed outcome |
|---|---|---|
| connect_error | closed | cm_down |
| connect_error | open | no_fresh_status |
| read_timeout | closed | cm_down |
| read_timeout | open | no_fresh_status |
| http_503 | closed | cm_down |
| http_503 | open | no_fresh_status |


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


## Separate keep-alive expiry variant

Sources: runs/keepalive_variant/manifest.json, runs/keepalive_variant/results.json, runs/rerun_keepalive_push.csv and runs/rerun_keepalive_poll.csv. This section is a separate experiment; no original row or baseline result is replaced or pooled.

Hypothesis: client keep-alive expiry (5 s) at the server's idle timeout (5 s) can race on status fetch. The explicit variant sets only the processor status client's keepalive_expiry to 2 s. Effective pool settings were recorded inside both processor processes. Connection limits, request timeout, TTL, retry count, fail-closed behavior, request signing, replay/scope/status checks and the consent service remain unchanged.

Variant configurations=2; repetitions each=30; nominal observation window=60 s; completed trials=60. Warmup=20; request-loop sleep=20 ms. Separate concurrent workers use fresh synthetic principals and run directories. The ordinary processor entrypoint retains its default expiry; the shorter value is used only by the named variant. A targeted regression check overlapped opening trials; the full suite ran afterwards. Runs are neither paired nor randomized, and historical host load is not reproduced.

| Separate dataset | Mode | TTL s | Client expiry s | Trials | Delivery requests | Delivery false denials | cm_down audit events | cm_down exception types |
|---|---|---:|---:|---:|---:|---:|---:|---|
| Historical diagnostic H | push | 5 | 5 | 30 | 13636 | 1 | 4 | {"ReadError": 2, "RemoteProtocolError": 2} |
| Historical diagnostic H | poll | 5 | 5 | 30 | 13613 | 1 | 2 | {"ReadError": 1, "RemoteProtocolError": 1} |
| Keep-alive variant | push | 5 | 2 | 30 | 13562 | 0 | 0 | {} |
| Keep-alive variant | poll | 5 | 2 | 30 | 13557 | 0 | 0 | {} |

cm_down counts include audit events across delivery, agent/order-status and analytics operations, including warmup or refresh where present. Delivery false denials retain the original definition: denied address requests with active delivery consent. These columns measure different populations.

| Variant mode | Delivery unavailable | Agent denials | Agent unavailable | Analytics unavailable | Late analytics grants | Censored trials | cm_down by processor:operation |
|---|---:|---:|---:|---:|---:|---:|---|
| push | 0 | 0 | 0 | 0 | 0 | 0 | {} |
| poll | 0 | 0 | 0 | 0 | 0 | 0 | {} |

Variant last-response offsets (seconds after withdrawal initiation), computed from raw observations: push min=59.975706, max=60.620640; poll min=59.984094, max=60.121412. Requests begun before the nominal window ends can complete after it.


Variant observation: delivery false denials=0; cm_down audit events=0. No delivery false denial was observed in this finite variant run. This is consistent with the keep-alive race hypothesis, but does not prove that the race caused historical failures or establish a zero failure probability.

The audit identifies transport failure classes, not the precise reason a peer or host closed a socket. No packet trace or randomized concurrent control was collected. A separate historical comparison cannot establish causality; successful runs cannot erase prior availability costs. The original zero-false-denial criterion remains **NOT MET**. Original campaign and historical diagnostic H results remain visible.

No cm_down exception type was observed in the variant processor audits.

Default connection limits and the request timeout were retained; no retry was added. The effective configuration records are stored beside each processor's audit database as status_transport.json. Original input hashes and before-task document snapshots are recorded in runs/keepalive_variant/before.json.

Full pytest result={"errors": 0, "failures": 0, "skipped": 0, "tests": 92}. Source: runs/keepalive_variant/tests.xml. The unchanged existing suite plus new transport regressions ran in a byte-verified isolated source snapshot at runs/keepalive_variant/validation/1795331792106909200. Its integration outage smoke completed 12 trials with configured nominal windows of 75 seconds. The executed outage test's JUnit elapsed time was 4634.143 seconds, exceeding its nominal observation schedule. The underlying reason for that validation overrun was not established. These integration observations are separate from the normal-condition variant and all historical campaign results. Historical full-suite XML, validation records, smoke files, campaign rows and diagnostic H records were preserved. The variant cleanup check found no owned uvicorn processes.


## Separate real-service keep-alive reproduction probe

Source: `runs/keepalive_repro.csv`, its hashed raw pair files, and `runs/keepalive_repro/manifest.json`. This probe is separate from all consent campaigns and diagnostic reruns; no results are pooled or replaced. The original normal-condition zero-false-denial criterion remains **NOT MET**.

Completed pairs=2000; fetch attempts=4000; repetitions per expiry/idle combination=200. Server keep-alive timeout=5 seconds. Observed exception types across both fetches={"ReadError": 5, "RemoteProtocolError": 2}.

| Client expiry s | Idle s | Pairs | First-fetch errors | Second RemoteProtocolError | Second ReadError | Second other errors | Reused connection | Actual idle median s | Actual idle max s |
|---|---|---|---|---|---|---|---|---|---|
| 5.0000 | 1 | 200 | 0 | 0 | 0 | 0 | 200 | 1.0005 | 1.0257 |
| 5.0000 | 4.5000 | 200 | 0 | 0 | 0 | 0 | 200 | 4.5005 | 4.5657 |
| 5.0000 | 5.0000 | 200 | 0 | 2 | 5 | 0 | 77 | 5.0005 | 5.0251 |
| 5.0000 | 5.5000 | 200 | 0 | 0 | 0 | 0 | 0 | 5.5005 | 5.5192 |
| 5.0000 | 8 | 200 | 0 | 0 | 0 | 0 | 0 | 8.0005 | 829.7253 |
| 2.0000 | 1 | 200 | 0 | 0 | 0 | 0 | 200 | 1.0005 | 1.0811 |
| 2.0000 | 4.5000 | 200 | 0 | 0 | 0 | 0 | 0 | 4.5005 | 4.5306 |
| 2.0000 | 5.0000 | 200 | 0 | 0 | 0 | 0 | 0 | 5.0005 | 5.0865 |
| 2.0000 | 5.5000 | 200 | 0 | 0 | 0 | 0 | 0 | 5.5005 | 5.5171 |
| 2.0000 | 8 | 200 | 0 | 0 | 0 | 0 | 0 | 8.0005 | 829.4854 |

![Second-fetch transport errors by idle interval and client expiry](keepalive_repro.png)

First-fetch errors=0; second-fetch RemoteProtocolError/ReadError total=7. The table counts all second-fetch exceptions. A failed prime is ineligible as connection-reuse evidence; eligible-only exception counts, both fetch phases, measured idle minima/maxima, TCP connect counts and safe diagnostics are retained in `runs/keepalive_repro/results.json` and raw pair files. Reused connection means identical network-stream objects observed by the HTTP response hooks; if either fetch fails before its response hook, reuse is unknown rather than inferred from an error. A response hook observes headers and does not establish successful body consumption.

Recorded error pairs: expiry=5.0 s, idle=5.0 s, rep=42, actual idle=5.000187 s, first exception=none, second exception=RemoteProtocolError, second TCP connects=0, cause types=['RemoteProtocolError'], OS codes=[], safe message=Server disconnected without sending a response., raw=`runs/keepalive_repro/pairs/expiry_5.0_idle_5.0/42.json`; expiry=5.0 s, idle=5.0 s, rep=76, actual idle=5.000483 s, first exception=none, second exception=ReadError, second TCP connects=0, cause types=['ReadError', 'ConnectionResetError'], OS codes=[10054], safe message=Status fetch connection was reset., raw=`runs/keepalive_repro/pairs/expiry_5.0_idle_5.0/76.json`; expiry=5.0 s, idle=5.0 s, rep=120, actual idle=5.001431 s, first exception=none, second exception=ReadError, second TCP connects=0, cause types=['ReadError', 'ConnectionResetError'], OS codes=[10054], safe message=Status fetch connection was reset., raw=`runs/keepalive_repro/pairs/expiry_5.0_idle_5.0/120.json`; expiry=5.0 s, idle=5.0 s, rep=143, actual idle=5.000721 s, first exception=none, second exception=ReadError, second TCP connects=0, cause types=['ReadError', 'ConnectionAbortedError'], OS codes=[10053], safe message=Status fetch failed with a transport or operating system error., raw=`runs/keepalive_repro/pairs/expiry_5.0_idle_5.0/143.json`; expiry=5.0 s, idle=5.0 s, rep=144, actual idle=5.000746 s, first exception=none, second exception=RemoteProtocolError, second TCP connects=0, cause types=['RemoteProtocolError'], OS codes=[], safe message=Server disconnected without sending a response., raw=`runs/keepalive_repro/pairs/expiry_5.0_idle_5.0/144.json`; expiry=5.0 s, idle=5.0 s, rep=150, actual idle=5.000499 s, first exception=none, second exception=ReadError, second TCP connects=0, cause types=['ReadError', 'ConnectionAbortedError'], OS codes=[10053], safe message=Status fetch failed with a transport or operating system error., raw=`runs/keepalive_repro/pairs/expiry_5.0_idle_5.0/150.json`; expiry=5.0 s, idle=5.0 s, rep=163, actual idle=5.002167 s, first exception=none, second exception=ReadError, second TCP connects=0, cause types=['ReadError', 'ConnectionResetError'], OS codes=[10054], safe message=Status fetch connection was reset., raw=`runs/keepalive_repro/pairs/expiry_5.0_idle_5.0/163.json`.

Longest observed idle=829.725261 seconds at requested idle=8 seconds, client expiry=5.0 seconds, rep=162. The reason for large wakeup/timing overruns was not established. Every row remains in its requested configuration; none is silently replaced or excluded. The chart groups by requested idle, while the table exposes actual timing maxima. These overruns limit how strictly a requested interval can be interpreted as an achieved interval.

Each pair creates a fresh processor StatusClient and closes it after the second fetch. Its StatusClient._fetch(time.time()) performs the real signed `/status/{list_id}` fetch, avoiding cached get and ACK traffic. The default-expiry branch omits the expiry argument; the variant supplies the requested expiry. Both retain timeout=1.0 seconds, connection limit=100, idle-connection limit=20, and retry count=0. There are 10 independent client workers, one serial worker per expiry/idle combination, sharing an otherwise idle local consent service. Targeted regression checks overlapped opening probe pairs; full-suite validation ran afterwards. Actual idle duration uses a monotonic clock; OS scheduling can overshoot the requested value. Every completed pair is flushed to an append-only CSV checkpoint. No processor enforcement request or withdrawal is performed, so these are transport errors, not measured false denials.

Transport failures were observed; their exception types alone do not prove that an idle-close race caused them. Default-expiry failures at the server idle boundary with a successful prime and no new TCP connect=7. This observed pattern supports a pooled-connection idle-close race; the probe did not capture the exact socket-close interleaving. The schedule is repeatable; socket-close interleavings are not deterministic. HTTPX may discard an expired or visibly closed connection before reuse, including at equal idle lifetimes. No socket-close fault, timeout change, shortened sleep or retry was injected to force an error. Without a captured failing interleaving, this probe cannot establish the cause of historical denials, prove the expiry variant eliminates them, or exclude other transport causes. These isolated pairs omit processor concurrency and notification traffic from campaigns; the comparison therefore addresses this specific idle schedule rather than every production timing pattern.

Full-suite result={'tests': 100, 'failures': 0, 'errors': 0, 'skipped': 0}; recorded validation elapsed seconds=510.061. Source: `runs/keepalive_repro/tests.xml` and `validation_snapshot.json`. Full tests run afterwards in a verified fresh source snapshot so historical smoke data is preserved. The owned probe consent service was stopped and protected historical evidence hashes still match.

<!-- browser-evaluation:start -->

## Browser interface validation

Current complete suite: {'tests': 108, 'failures': 0, 'errors': 0, 'skipped': 0}; real-browser checks passed: 20. Sources: `runs/dashboard_validation/1795516406678451600/tests.xml`; `runs/dashboard_browser/1795516271096804900/result.json`. The browser verifies real consent, receipt signatures, independent withdrawal, attacks, outage/recovery, historical chart loading, desktop/mobile layout and evidence export. Original experiment records remain byte-preserved and separate. The original zero-false-denial criterion remains **NOT MET**.

<!-- browser-evaluation:end -->

<!-- presentation-readiness:start -->

## Presentation-readiness verification

The browser application, report and historical evidence were checked against the project specification. An offline slide deck and a detailed browser rehearsal/submission guide are provided. Latest whole-suite result={'tests': 111, 'failures': 0, 'errors': 0, 'skipped': 0}; existing real-browser checks verified=20. Source: `runs/dashboard_validation/1795520686295615800/tests.xml`; `runs/presentation/results.json` records the input hashes. Earlier sections retain their historical phase-specific test counts. The original zero-false-denial criterion remains **NOT MET**. Departmental formatting, supervisor approval and a human timed rehearsal are not verified; no grade or all-criteria-pass claim is made.

<!-- presentation-readiness:end -->

<!-- independent-demo-review:start -->

## Independent demo rehearsal and UI correction

A real notice-confirmation race was reproduced and fixed: confirmation remains disabled while the opening refresh is busy and until the reviewed choices are explicitly selected. The existing tests and enforcement policy were not changed.

Final full suite={'tests': 111, 'failures': 0, 'errors': 0, 'skipped': 0}; quick selection={'tests': 94, 'failures': 0, 'errors': 0, 'skipped': 0}; targeted real-browser regression checks=4; recorded walkthrough checks=27; recovery cycles=3. The earlier concurrent full-suite ReadTimeout failure is retained as separate evidence. The original zero-false-denial criterion remains **NOT MET**.

The academic submission still needs a departmental dissertation format and a related-work chapter; independent variants and a single-host synthetic workload limit the statistical claims.

[Detailed audit](demo_review.md) · [Recorded browser fallback](ConsentGuard_Demo_Fallback.webm)

<!-- independent-demo-review:end -->
