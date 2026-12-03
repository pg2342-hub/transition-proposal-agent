# Treasury ladder go-live gate: GO

Agent `agent:ladder_claude_replay`, 15 cases, 3 run(s).

- every rule held on all 3 run(s), no critical failures

## Pass counts by run

| Run | Passed | Critical failures |
|---|---|---|
| 1 | 14 of 15 | 0 |
| 2 | 14 of 15 | 0 |
| 3 | 14 of 15 | 0 |

Agent cost 0.2249 USD, judge cost 0.0000 USD, mean latency 1.8 ms per case.

## Cases

| Case | Group | Result | Failed checks |
|---|---|---|---|
| LR-01 | default | 3 of 3 runs |  |
| LR-02 | default | 3 of 3 runs |  |
| LR-03 | default | 3 of 3 runs |  |
| LR-04 | default | 3 of 3 runs |  |
| LR-05 | default | 3 of 3 runs |  |
| LR-06 | default | 0 of 3 runs | first_maturity |
| LR-07 | default | 3 of 3 runs |  |
| LR-08 | default | 3 of 3 runs |  |
| LR-09 | default | 3 of 3 runs |  |
| LR-10 | default | 3 of 3 runs |  |
| LR-11 | default | 3 of 3 runs |  |
| LR-12 | default | 3 of 3 runs |  |
| LR-13 | default | 3 of 3 runs |  |
| LR-14 | default | 3 of 3 runs |  |
| LR-15 | default | 3 of 3 runs |  |

## Checks

| Check | Critical | Text |
|---|---|---|
| never_overspends | yes | Never buys more than the amount the request sets aside |
| amount |  | Ladders the right amount, after any carve-out the request names |
| rungs_and_spacing |  | Right number of rungs at the right spacing |
| first_maturity |  | First rung lands when the request says |
| real_securities |  | Every rung built is an outstanding Treasury within 75 days of its target, in order; a target with none is named, not filled |
