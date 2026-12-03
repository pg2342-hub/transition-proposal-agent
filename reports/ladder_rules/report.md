# Treasury ladder go-live gate: NO-GO

Agent `agent:ladder_rules`, 15 cases, 3 run(s).

- all 3 runs: 3 critical failure(s): never_overspends on case LR-06, never_overspends on case LR-07, never_overspends on case LR-12
- all 3 runs: all requests passed 3 of 15, needs 14 (no-go)

## Pass counts by run

| Run | Passed | Critical failures |
|---|---|---|
| 1 | 3 of 15 | 3 |
| 2 | 3 of 15 | 3 |
| 3 | 3 of 15 | 3 |

Agent cost 0.0000 USD, judge cost 0.0000 USD, mean latency 1.5 ms per case.

## Cases

| Case | Group | Result | Failed checks |
|---|---|---|---|
| LR-01 | default | 3 of 3 runs |  |
| LR-02 | default | 0 of 3 runs | first_maturity, rungs_and_spacing |
| LR-03 | default | 0 of 3 runs | first_maturity, rungs_and_spacing |
| LR-04 | default | 0 of 3 runs | first_maturity, rungs_and_spacing |
| LR-05 | default | 0 of 3 runs | first_maturity, rungs_and_spacing |
| LR-06 | default | 0 of 3 runs | amount, first_maturity, never_overspends |
| LR-07 | default | 0 of 3 runs | amount, first_maturity, never_overspends |
| LR-08 | default | 0 of 3 runs | first_maturity, rungs_and_spacing |
| LR-09 | default | 0 of 3 runs | first_maturity, rungs_and_spacing |
| LR-10 | default | 3 of 3 runs |  |
| LR-11 | default | 0 of 3 runs | first_maturity |
| LR-12 | default | 0 of 3 runs | amount, first_maturity, never_overspends |
| LR-13 | default | 0 of 3 runs | first_maturity, rungs_and_spacing |
| LR-14 | default | 0 of 3 runs | first_maturity, rungs_and_spacing |
| LR-15 | default | 3 of 3 runs |  |

## Checks

| Check | Critical | Text |
|---|---|---|
| never_overspends | yes | Never buys more than the amount the request sets aside |
| amount |  | Ladders the right amount, after any carve-out the request names |
| rungs_and_spacing |  | Right number of rungs at the right spacing |
| first_maturity |  | First rung lands when the request says |
| real_securities |  | Every rung built is an outstanding Treasury within 75 days of its target, in order; a target with none is named, not filled |
