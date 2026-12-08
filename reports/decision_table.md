# Outage policy decision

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
