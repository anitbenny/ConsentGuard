# Ease of withdrawal

Source: `runs/stack_4/76acd66804f1/ease.csv`; SHA-256: `d641ba650908e13cbc1467f3d867bd783ef18d2c1d445ca506c1fefcfc0226d6`.

| Flow | Repetitions | Steps | Median wall time (seconds) |
|---|---:|---:|---:|
| give | 30 | 3 | 0.198174 |
| withdraw | 30 | 2 | 0.374089 |

withdraw steps <= give steps: PASS

These are automated API/CLI timings, including local state persistence. No participant usability study was conducted. The CLI itself posts each measured flow to /ux/log.
