# Observed withdrawal propagation

Sources: `runs\propagation_full\propagation_stack_0.csv`, `runs\propagation_full\propagation_stack_1.csv`, `runs\propagation_full\propagation_stack_2.csv`

These are finite-window observations. Censored trials do not establish settled enforcement.
Counts and windows below describe only the supplied source files; short validation runs are not the full campaign.

| Design | Mode | Cache/refresh seconds | Condition | Window | Trials | First denial median | Last grant median | Late grants | False denials | Censored |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| b1 | push | 30.0000 | drop10 | 60.0000 | 30 | 0.4050 | 0.3031 | 0 | 0 | 0 |
| b1 | push | 30.0000 | normal | 60.0000 | 30 | 0.3899 | 0.2906 | 0 | 0 | 0 |
| b1 | push | 30.0000 | offline20 | 120.0000 | 30 | 0.6714 | 0.5684 | 0 | 0 | 0 |
| b2 | poll | 10.0000 | drop10 | 60.0000 | 30 | 5.3447 | 5.2417 | 0 | 0 | 0 |
| b2 | poll | 10.0000 | normal | 60.0000 | 30 | 4.5779 | 4.3481 | 0 | 0 | 1 |
| b2 | poll | 10.0000 | offline20 | 120.0000 | 30 | 26.4106 | 26.2547 | 0 | 0 | 0 |
| h | poll | 0.0000 | drop10 | 60.0000 | 30 | 0.5054 | 0.0000 | 0 | 0 | 0 |
| h | poll | 0.0000 | normal | 60.0000 | 30 | 0.4986 | 0.0000 | 0 | 0 | 0 |
| h | poll | 0.0000 | offline20 | 120.0000 | 30 | 0.2692 | 0.0000 | 0 | 0 | 1 |
| h | poll | 5.0000 | drop10 | 60.0000 | 30 | 2.5989 | 2.3825 | 0 | 1 | 0 |
| h | poll | 5.0000 | normal | 60.0000 | 30 | 2.6370 | 2.4621 | 0 | 1 | 0 |
| h | poll | 5.0000 | offline20 | 120.0000 | 30 | 23.7741 | 2.2959 | 0 | 1 | 1 |
| h | poll | 30.0000 | drop10 | 60.0000 | 30 | 16.1989 | 16.0617 | 0 | 0 | 0 |
| h | poll | 30.0000 | normal | 60.0000 | 30 | 17.3619 | 17.2129 | 0 | 0 | 1 |
| h | poll | 30.0000 | offline20 | 120.0000 | 30 | 23.8304 | 2.2128 | 0 | 0 | 1 |
| h | push | 0.0000 | drop10 | 60.0000 | 30 | 0.5076 | 0.0000 | 0 | 4 | 0 |
| h | push | 0.0000 | normal | 60.0000 | 30 | 0.3491 | 0.0000 | 0 | 0 | 0 |
| h | push | 0.0000 | offline20 | 120.0000 | 30 | 0.2976 | 0.0000 | 0 | 0 | 0 |
| h | push | 5.0000 | drop10 | 60.0000 | 30 | 0.8047 | 0.5577 | 0 | 2 | 0 |
| h | push | 5.0000 | normal | 60.0000 | 30 | 0.6934 | 0.5521 | 0 | 1 | 0 |
| h | push | 5.0000 | offline20 | 120.0000 | 30 | 0.7213 | 0.4706 | 0 | 2 | 0 |
| h | push | 30.0000 | drop10 | 60.0000 | 30 | 0.8294 | 0.6279 | 0 | 0 | 0 |
| h | push | 30.0000 | normal | 60.0000 | 30 | 0.8471 | 0.6746 | 0 | 0 | 0 |
| h | push | 30.0000 | offline20 | 120.0000 | 30 | 0.7456 | 0.4722 | 0 | 0 | 0 |

Full median, p95, max, mean and bootstrap confidence intervals are in the companion CSV.
Cache/refresh seconds is the fixed flag-cache lifetime for B1, periodic refresh interval for B2, and status-cache TTL for H.
A single observation yields a degenerate bootstrap interval and cannot quantify repeatability.
Windows scheduling, loopback networking and injected latency limit external validity.
