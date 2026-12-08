# H normal-condition false-denial investigation

Source: `runs/false_denial_investigation.json`; all rows below are generated from original campaign CSV/raw observations and read-only processor/consent databases. Rep is the zero-based CSV value; repetition is its human-readable ordinal. No original campaign CSV or raw observation was changed.

Matched processor denials: 2 over 180 normal-condition H trials and 70340 delivery requests. Audit reason counts: `cm_down`=2.

| Mode | TTL s | CSV rep | Repetition | Principal | HTTP | Audit reason | Audit rowid | Send s after t0 | Receive s after t0 |
|---|---:|---:|---:|---|---:|---|---:|---:|---:|
| push | 5 | 19 | 20 | P020 | 403 | cm_down | 14987 | 5.820107 | 5.948083 |
| poll | 5 | 16 | 17 | P017 | 403 | cm_down | 5877 | 35.605078 | 35.686634 |

Raw responses and processor audit agree on cm_down while delivery consent remains active. The harness correctly counts a genuine fail-closed availability denial. No measurement-code fix or campaign rerun is justified by these cases.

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
