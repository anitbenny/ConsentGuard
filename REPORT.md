# ConsentGuard: measured consent enforcement and revocation

Generated from complete real campaigns. This is a consent enforcement and revocation prototype aligned to DPDP obligations.

## Problem and course case

The supplied ShopSense–IFA case concerns secondary use: data supplied for delivery becomes useful for analytics. A consent checkbox alone cannot constrain a processor. ConsentGuard makes purpose, recipient, subject and fields part of enforceable credentials and measures what happens after purpose-specific withdrawal. The order agent illustrates least privilege when an automated caller attempts a broader task.

## Legal triggers and scope

The verified source archive yields 2027-05-13 for the main consent duties and 2026-11-13 for the Consent Manager provision and rule. See [legal source review](docs/legal_sources.md) for authoritative links, publication-date interpretation, corrigenda and the CERT-In agent advisory. Verify operative instruments again before submission. This is an educational mapping and forward-looking engineering prototype, not a current-compliance claim. Recorded propagation is measured evidence of technically achievable propagation; it does not define reasonable time.

## Architecture and controls

```mermaid
flowchart LR
 P[Simulated principal] --> C[Consent service]
 C --> T[Signed purpose token and receipt]
 C --> S[Signed revocation status]
 T --> H[Holder client or order agent]
 H --> E[Processor PEP]
 S --> E
 F[Fiduciary seeder] --> D[Sealed synthetic processor records]
 E --> D
 E --> A[Decision audit]
```

The consent service is payload-blind and retains pseudonymous consent metadata. Separate delivery and analytics processes decrypt only fields permitted by their enforcement path. H checks holder proof, complete signed requests, replay, scope and signed revocation with persisted version/hash high-water state. The status format is adapted from W3C Bitstring Status List v1.0. B1 is the deliberately weak cached plain flag with notification and fail-open behavior. B2 verifies scoped signed tokens and periodically loads signed status, retaining a stale snapshot across restart; it omits request proof, replay and rollback protection. These are this project's baseline definitions.

## Experiment method

Propagation completed 720 trials over 24 configurations, with 30 repetitions per configuration. H configurations=18; baseline configurations=6. Observed windows (seconds): 60.0, 120.0. Outage completed 180 trials over 6 configurations, with 30 repetitions per configuration and window 75 seconds. Workers: 3 for propagation and 3 for outage. Sources: runs/propagation_full/manifest.json, runs/outage_full/manifest.json and their CSV checkpoints.

The handover's stated configuration total contradicted its enumerated combinations. The user selected the explicitly enumerated matrix. This prunes the broader specification while retaining both baseline designs, push/poll, cache settings and normal/dropped-notification/reconnect conditions. Each repetition uses a fresh synthetic principal and consent events; each configuration owns an isolated service stack. Queues balance observation time and resumes use new stacks for missing repetitions. No completed row was edited or discarded.

Bootstrap resamples=10000; seed=1; confidence level=95 percent. Source: runs/report_context.json. Intervals estimate the median. First denial is the received policy denial of a request sent after withdrawal was initiated. Last grant records the last successful response in the window; the zero sentinel means no successful post-withdrawal request. Connection errors and server errors are unavailable. An unavailable or successful tail is censored. Finite windows cannot prove permanent cessation.

## Attack results

| Design | BLOCKED | DETECTED | NOT_APPLICABLE | SUCCEEDED |
|---|---|---|---|---|
| b1 | 1 | 1 | 1 | 11 |
| b2 | 9 | 1 | 0 | 4 |
| h | 13 | 1 | 0 | 0 |

Source: runs/attacks.csv, generated reports/attack_matrix.csv and [complete matrix](reports/attack_matrix.md). Stored-field attacks exercise data actually present at the target processor. The B1 rollback case is NOT_APPLICABLE because B1 has no status list. Every block retains its reason; different-control blocks are flagged and cannot establish the attacked control. Token-to-event detection is reported as detection.

## Propagation results

| Design | Mode | Cache/refresh s | Condition | Trials | Last grant median s | CI low | CI high | p95 s | Late grants | False denials | Censored |
|---|---|---|---|---|---|---|---|---|---|---|---|
| b1 | push | 30.0000 | drop10 | 30 | 0.3031 | 0.2813 | 0.3309 | 28.1234 | 0 | 0 | 0 |
| b1 | push | 30.0000 | normal | 30 | 0.2906 | 0.2772 | 0.3271 | 0.5210 | 0 | 0 | 0 |
| b1 | push | 30.0000 | offline20 | 30 | 0.5684 | 0.4446 | 0.6737 | 2.1948 | 0 | 0 | 0 |
| b2 | poll | 10.0000 | drop10 | 30 | 5.2417 | 3.3886 | 7.2634 | 9.2071 | 0 | 0 | 0 |
| b2 | poll | 10.0000 | normal | 30 | 4.3481 | 2.7838 | 5.7232 | 8.7573 | 0 | 0 | 1 |
| b2 | poll | 10.0000 | offline20 | 30 | 26.2547 | 2.7283 | 28.0874 | 33.0873 | 0 | 0 | 0 |
| h | poll | 0.0000 | drop10 | 30 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0 | 0 | 0 |
| h | poll | 0.0000 | normal | 30 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0 | 0 | 0 |
| h | poll | 0.0000 | offline20 | 30 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0 | 0 | 1 |
| h | poll | 5.0000 | drop10 | 30 | 2.3825 | 1.4217 | 2.6425 | 3.9870 | 0 | 1 | 0 |
| h | poll | 5.0000 | normal | 30 | 2.4621 | 1.7263 | 3.0032 | 4.3011 | 0 | 1 | 0 |
| h | poll | 5.0000 | offline20 | 30 | 2.2959 | 2.2521 | 2.3669 | 2.4458 | 0 | 1 | 1 |
| h | poll | 30.0000 | drop10 | 30 | 16.0617 | 10.5926 | 21.4058 | 28.0507 | 0 | 0 | 0 |
| h | poll | 30.0000 | normal | 30 | 17.2129 | 12.7654 | 20.9596 | 27.5767 | 0 | 0 | 1 |
| h | poll | 30.0000 | offline20 | 30 | 2.2128 | 2.1768 | 2.2424 | 2.5068 | 0 | 0 | 1 |
| h | push | 0.0000 | drop10 | 30 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0 | 4 | 0 |
| h | push | 0.0000 | normal | 30 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0 | 0 | 0 |
| h | push | 0.0000 | offline20 | 30 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0 | 0 | 0 |
| h | push | 5.0000 | drop10 | 30 | 0.5577 | 0.4478 | 0.6542 | 1.0305 | 0 | 2 | 0 |
| h | push | 5.0000 | normal | 30 | 0.5521 | 0.4536 | 0.6218 | 1.0673 | 0 | 1 | 0 |
| h | push | 5.0000 | offline20 | 30 | 0.4706 | 0.4006 | 0.7045 | 0.8256 | 0 | 2 | 0 |
| h | push | 30.0000 | drop10 | 30 | 0.6279 | 0.5706 | 0.7462 | 16.1501 | 0 | 0 | 0 |
| h | push | 30.0000 | normal | 30 | 0.6746 | 0.6139 | 0.8058 | 1.2836 | 0 | 0 | 0 |
| h | push | 30.0000 | offline20 | 30 | 0.4722 | 0.3915 | 0.6690 | 0.8747 | 0 | 0 | 0 |

Source: runs/propagation_full CSV checkpoints; reports/propagation_summary.csv. First-denial, mean, maximum and additional availability statistics are in the companion CSV. ![Last successful access and median interval](reports/settled_time.png)

![Grants after first denial](reports/late_grants.png)

H normal-condition delivery false denials=2; H late grants=0; H censored trials=4. Source: runs/report_context.json derived from the complete CSVs. The normal-condition zero-false-denial criterion is NOT MET. The [independent diagnostics](reports/observation_diagnostics.md) identify cm_down and replay denials outside revocation enforcement. cm_down alone is not evidence that revocation was learned. These findings remain in the results. A replay reason can include timestamp freshness failure; the stored response reason does not establish a repeated nonce or the underlying host cause.

Archived propagation interruptions=4. Source: [campaign history](reports/campaign_history.md). Interrupted attempts are absent from completed-trial distributions, which can bias apparent performance. Withdrawal-response timeouts, startup failures and interruptions without a logged cause are disclosed. Host scheduling and pauses can affect the nominal normal condition. The preserved timelines and censoring are evidence of those limits; nominal configuration names do not guarantee uninterrupted host execution.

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

![Second-fetch transport errors by idle interval and client expiry](reports/keepalive_repro.png)

First-fetch errors=0; second-fetch RemoteProtocolError/ReadError total=7. The table counts all second-fetch exceptions. A failed prime is ineligible as connection-reuse evidence; eligible-only exception counts, both fetch phases, measured idle minima/maxima, TCP connect counts and safe diagnostics are retained in `runs/keepalive_repro/results.json` and raw pair files. Reused connection means identical network-stream objects observed by the HTTP response hooks; if either fetch fails before its response hook, reuse is unknown rather than inferred from an error. A response hook observes headers and does not establish successful body consumption.

Recorded error pairs: expiry=5.0 s, idle=5.0 s, rep=42, actual idle=5.000187 s, first exception=none, second exception=RemoteProtocolError, second TCP connects=0, cause types=['RemoteProtocolError'], OS codes=[], safe message=Server disconnected without sending a response., raw=`runs/keepalive_repro/pairs/expiry_5.0_idle_5.0/42.json`; expiry=5.0 s, idle=5.0 s, rep=76, actual idle=5.000483 s, first exception=none, second exception=ReadError, second TCP connects=0, cause types=['ReadError', 'ConnectionResetError'], OS codes=[10054], safe message=Status fetch connection was reset., raw=`runs/keepalive_repro/pairs/expiry_5.0_idle_5.0/76.json`; expiry=5.0 s, idle=5.0 s, rep=120, actual idle=5.001431 s, first exception=none, second exception=ReadError, second TCP connects=0, cause types=['ReadError', 'ConnectionResetError'], OS codes=[10054], safe message=Status fetch connection was reset., raw=`runs/keepalive_repro/pairs/expiry_5.0_idle_5.0/120.json`; expiry=5.0 s, idle=5.0 s, rep=143, actual idle=5.000721 s, first exception=none, second exception=ReadError, second TCP connects=0, cause types=['ReadError', 'ConnectionAbortedError'], OS codes=[10053], safe message=Status fetch failed with a transport or operating system error., raw=`runs/keepalive_repro/pairs/expiry_5.0_idle_5.0/143.json`; expiry=5.0 s, idle=5.0 s, rep=144, actual idle=5.000746 s, first exception=none, second exception=RemoteProtocolError, second TCP connects=0, cause types=['RemoteProtocolError'], OS codes=[], safe message=Server disconnected without sending a response., raw=`runs/keepalive_repro/pairs/expiry_5.0_idle_5.0/144.json`; expiry=5.0 s, idle=5.0 s, rep=150, actual idle=5.000499 s, first exception=none, second exception=ReadError, second TCP connects=0, cause types=['ReadError', 'ConnectionAbortedError'], OS codes=[10053], safe message=Status fetch failed with a transport or operating system error., raw=`runs/keepalive_repro/pairs/expiry_5.0_idle_5.0/150.json`; expiry=5.0 s, idle=5.0 s, rep=163, actual idle=5.002167 s, first exception=none, second exception=ReadError, second TCP connects=0, cause types=['ReadError', 'ConnectionResetError'], OS codes=[10054], safe message=Status fetch connection was reset., raw=`runs/keepalive_repro/pairs/expiry_5.0_idle_5.0/163.json`.

Longest observed idle=829.725261 seconds at requested idle=8 seconds, client expiry=5.0 seconds, rep=162. The reason for large wakeup/timing overruns was not established. Every row remains in its requested configuration; none is silently replaced or excluded. The chart groups by requested idle, while the table exposes actual timing maxima. These overruns limit how strictly a requested interval can be interpreted as an achieved interval.

Each pair creates a fresh processor StatusClient and closes it after the second fetch. Its StatusClient._fetch(time.time()) performs the real signed `/status/{list_id}` fetch, avoiding cached get and ACK traffic. The default-expiry branch omits the expiry argument; the variant supplies the requested expiry. Both retain timeout=1.0 seconds, connection limit=100, idle-connection limit=20, and retry count=0. There are 10 independent client workers, one serial worker per expiry/idle combination, sharing an otherwise idle local consent service. Targeted regression checks overlapped opening probe pairs; full-suite validation ran afterwards. Actual idle duration uses a monotonic clock; OS scheduling can overshoot the requested value. Every completed pair is flushed to an append-only CSV checkpoint. No processor enforcement request or withdrawal is performed, so these are transport errors, not measured false denials.

Transport failures were observed; their exception types alone do not prove that an idle-close race caused them. Default-expiry failures at the server idle boundary with a successful prime and no new TCP connect=7. This observed pattern supports a pooled-connection idle-close race; the probe did not capture the exact socket-close interleaving. The schedule is repeatable; socket-close interleavings are not deterministic. HTTPX may discard an expired or visibly closed connection before reuse, including at equal idle lifetimes. No socket-close fault, timeout change, shortened sleep or retry was injected to force an error. Without a captured failing interleaving, this probe cannot establish the cause of historical denials, prove the expiry variant eliminates them, or exclude other transport causes. These isolated pairs omit processor concurrency and notification traffic from campaigns; the comparison therefore addresses this specific idle schedule rather than every production timing pattern.

Full-suite result={'tests': 100, 'failures': 0, 'errors': 0, 'skipped': 0}; recorded validation elapsed seconds=510.061. Source: `runs/keepalive_repro/tests.xml` and `validation_snapshot.json`. Full tests run afterwards in a verified fresh source snapshot so historical smoke data is preserved. The owned probe consent service was stopped and protected historical evidence hashes still match.


## Outage decision and withdrawal effort

Archived outage interruptions=1. Source: [outage history](reports/outage_history.md). The user-requested pause is separately preserved in runs/outage_full/pause.json. Resumes retain completed trials, but interrupted attempts are not part of the trial distributions.

### Policy selection

Source: `runs/outage_full`. Completed trials: 180. Window seconds: 75.

Branch 1: zero median AND maximum post-withdrawal grants; fewest median delivery false denials. Otherwise branch 2: lowest median exposure, then smallest TTL, then fewest false denials. Remaining ties sort by fail-mode name.

Branch used: 1. Chosen policy: fail=closed, TTL=5 seconds. Observed median post-withdrawal grants=0; median delivery false denials=27.

| Fail | TTL | Trials | Grants median [CI] | Grants maximum | False denials median [CI] | Censored |
|---|---:|---:|---|---:|---|---:|
| closed | 0 | 30 | 0 [0, 0] | 0 | 29 [28.5, 29] | 0 |
| closed | 5 | 30 | 0 [0, 0] | 0 | 27 [26, 27] | 0 |
| closed | 30 | 30 | 68 [67, 70.5] | 96 | 22 [22, 22] | 0 |
| open | 0 | 30 | 26 [26, 26] | 27 | 0 [0, 0] | 0 |
| open | 5 | 30 | 26 [26, 27] | 28 | 0 [0, 0] | 0 |
| open | 30 | 30 | 89.5 [84, 94] | 120 | 0 [0, 0] | 0 |

Intervals are bootstrap confidence intervals for the median. Full p95, maxima and unavailable response statistics are in outage_summary.csv. A finite-window observed maximum is not a future exposure bound.

Withdrawal during the outage is simulated by an atomic write to the stopped consent store. Exposure uses requests sent after that commit. Delivery false denials count policy denials, including cm_down; connection failures remain unavailable. Status fetches subtract the warm-up counter, sum pre-stop and post-restart counts, and divide by the prescribed observation minutes. Requests between the pre-stop counter read and process termination can be missed. Raw timelines retain actual fault and commit times and elapsed window overruns.


![Outage trade-off](reports/outage_tradeoff.png)

### Automated withdrawal flows

Source: `runs/stack_4/76acd66804f1/ease.csv`; SHA-256: `d641ba650908e13cbc1467f3d867bd783ef18d2c1d445ca506c1fefcfc0226d6`.

| Flow | Repetitions | Steps | Median wall time (seconds) |
|---|---:|---:|---:|
| give | 30 | 3 | 0.198174 |
| withdraw | 30 | 2 | 0.374089 |

withdraw steps <= give steps: PASS

These are automated API/CLI timings, including local state persistence. No participant usability study was conducted. The CLI itself posts each measured flow to /ux/log.


The privacy/availability choice connects the ShopSense–IFA secondary-use decision to measured exposure and lost legitimate delivery requests. Fewer UI steps do not establish faster responses or better human usability.

## Governance and incident evidence

Executed audit rows=222; consent-history events=3; injected orphans detected=1; incident post-withdrawal grants=1; recovery observations=219. Sources: reports/audit_log.csv, reports/consent_history_P001.json, runs/governance.json, runs/ir_drill.json. See [policy](docs/policy.md), [risk register](docs/risk_register.md), [educational control mapping](docs/control_mapping.md) and [executed incident drill](docs/ir_drill_record.md). The incident lead owns coordination, the service owner owns containment/availability, the security lead owns technical controls and the DPO owns legal assessment. Internal notification is a local drill record. Authorized processor status alone would not settle a real breach assessment; this lab uses synthetic data.

## Limitations

Authentication is simulated. All traffic is loopback on this Windows host, with injected processor latency; timer granularity, thread scheduling, service-start delays and host pauses limit external validity. Baseline choices and sequential, unpaired configuration runs limit generalization. Dropped pushes are random and the workload is small. The outage withdrawal is a direct-store simulation. Keys are local files and there is no deployment-grade identity, key rotation, consent-manager registration or organizational governance. A processor bypassing its PEP can retain or copy plaintext. Acknowledgement establishes loaded status, not completion of every in-flight request or erasure of earlier copies. Selected canaries were not found in the inspected files; that inspection cannot prove absence of all payloads. Consent-history field names imply no ISO/IEC or DPV conformance. This project makes no claim that a regulator has approved its status format or that its measured delay is legally reasonable.

## Course mapping

Source: SPEC.md course mapping. Foundations and IAAA connect to signatures, separate holder identities, scope checks and measured availability. GRC connects to owner/control/test evidence; policy to ESSP/ISSP/SysSP; risk management to measured residual exposure; incident response to the executed drill; defense technologies to request proof, encryption and attack controls; privacy measurement to purpose-specific exposure; breach analysis to the DPO assessment; DPDP/GDPR to consent evidence and withdrawal ease; privacy economics to the outage trade-off and secondary-use case.

## Final verification and honest findings

Executed tests=100, failures=0, errors=0, skipped=0. Source: runs/keepalive_repro/tests.xml. The demonstration and cleanup evidence are stored in runs/final_demo.json and runs/final_process_check.json. Tests passing does not erase an unmet empirical acceptance criterion.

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

All measured table entries are generated from saved evidence. Raw runs are preserved locally and ignored by Git; generated artifacts and code are committed. [Assumptions](docs/ASSUMPTIONS.md) lists design adjustments and remaining interpretation limits. Missing required evidence causes this report builder to fail. The [workflow review](reports/workflow_review.md) distinguishes verified execution evidence from historical workflow steps that cannot be retrospectively established.

<!-- browser-evaluation:start -->

## Browser evaluation application

The project now includes a local browser interface connected to the real consent and processor services. The operator can review notices, give independent consents, request decrypted permitted fields, withdraw analytics, observe delivery and agent access continuing, inspect signed receipts, run attacks, stop and restore the owned consent service, read processor audits and export a session. The live interface and historical evidence are clearly separated.

Current browser-phase full-suite result={'tests': 108, 'failures': 0, 'errors': 0, 'skipped': 0}; browser checks passed=20. Sources: `runs/dashboard_validation/1795516406678451600/tests.xml` and `runs/dashboard_browser/1795516271096804900/result.json`. Earlier report sections retain their historical validation versions. The new suite runs in a byte-verified source snapshot with fresh test storage. It does not replace any original campaign or keep-alive result.

![Live browser evaluation after selective withdrawal](reports/dashboard_live-desktop.png)

The browser steps use actual signed requests. Replay setup requests are counted separately in the live journal; wrong-subject audit rows remain visible with their actual record subject. An attack is labelled as establishing its target only when the actual denial reason matches that control and the replay setup was allowed. A successful attack on a baseline is displayed as an attack success. No data is pre-granted when a lab starts. Consent boxes are unchecked until the operator explicitly agrees.

The terminal command starts the local web application; all demonstration interactions can then be made in the browser. Default live H uses fetch-on-every-request behavior for a clear functional demonstration; cache, propagation, design and failure policy can be selected for a fresh session. These interactions are demonstration observations, not additional campaign repetitions or proof of permanent settlement.

Security boundary: loopback binding, allowed-host checks, same-origin mutation checks, a per-process CSRF token, a restrictive content security policy, strict synthetic inputs and allowlisted evidence downloads. Bearer tokens, holder private keys and administrator credentials remain server-side. This interface uses simulated authentication and shared local operator state; it is not a production multi-user portal.

All protected historical input hashes match. The original zero-false-denial criterion remains **NOT MET**. No historical exception is retrospectively reclassified. The application does not implement deletion verification, production identity, signing-key rotation or a registered Consent Manager.

Implementation checks found and fixed an empty-Authorization-header adapter bug and a Windows MIME mapping that served JavaScript as plain text. The MIME regression was observed failing before its fix. A UI refresh race was corrected so controls remain busy until displayed state catches up. The browser QA launcher refuses occupied app/debugger ports before it can operate another session. Existing tests and acceptance criteria were not weakened.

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

[Detailed audit](reports/demo_review.md) · [Recorded browser fallback](reports/ConsentGuard_Demo_Fallback.webm)

<!-- independent-demo-review:end -->
