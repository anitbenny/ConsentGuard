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
