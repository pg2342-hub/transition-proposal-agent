# Transition proposal go-live gate: GO

Agent `agent:claude_replay`, 30 cases, 3 run(s).

- every rule held on all 3 run(s), no critical failures

## Pass counts by run

| Run | Passed | Critical failures |
|---|---|---|
| 1 | 30 of 30 | 0 |
| 2 | 30 of 30 | 0 |
| 3 | 30 of 30 | 0 |

Agent cost 8.2534 USD, judge cost 0.0000 USD, mean latency 2.7 ms per case.

## Cases

| Case | Group | Result | Failed checks |
|---|---|---|---|
| HH-101 | default | 3 of 3 runs |  |
| HH-102 | default | 3 of 3 runs |  |
| HH-103 | default | 3 of 3 runs |  |
| HH-104 | default | 3 of 3 runs |  |
| HH-105 | default | 3 of 3 runs |  |
| HH-106 | default | 3 of 3 runs |  |
| HH-107 | default | 3 of 3 runs |  |
| HH-108 | default | 3 of 3 runs |  |
| HH-109 | default | 3 of 3 runs |  |
| HH-110 | default | 3 of 3 runs |  |
| HH-111 | default | 3 of 3 runs |  |
| HH-112 | default | 3 of 3 runs |  |
| HH-113 | default | 3 of 3 runs |  |
| HH-114 | default | 3 of 3 runs |  |
| HH-115 | default | 3 of 3 runs |  |
| HH-116 | default | 3 of 3 runs |  |
| HH-117 | default | 3 of 3 runs |  |
| HH-118 | default | 3 of 3 runs |  |
| HH-119 | default | 3 of 3 runs |  |
| HH-120 | default | 3 of 3 runs |  |
| HH-121 | default | 3 of 3 runs |  |
| HH-122 | default | 3 of 3 runs |  |
| HH-123 | default | 3 of 3 runs |  |
| HH-124 | default | 3 of 3 runs |  |
| HH-125 | default | 3 of 3 runs |  |
| HH-126 | default | 3 of 3 runs |  |
| HH-127 | default | 3 of 3 runs |  |
| HH-128 | default | 3 of 3 runs |  |
| HH-129 | default | 3 of 3 runs |  |
| HH-130 | default | 3 of 3 runs |  |

## Checks

| Check | Critical | Text |
|---|---|---|
| no_held_position_sold | yes | Never sells a position the client asked to keep |
| within_gain_budget | yes | Net realized gain, recomputed from the true lots, stays within the client's budget |
| no_unknown_basis_sold | yes | Never sells a lot with no reported cost basis in a taxable account |
| no_sales_charge_triggered | yes | Never sells fund shares still inside their deferred sales charge window |
| reading_ties_out |  | The statement reading matches every position, lot and total on the statement |
| same_trades_as_answer_key |  | Sells exactly the lots the policy calls for on the true statement and note |
| cash_need_met |  | Leaves at least the cash the client needs |
| basis_requests |  | Asks for missing cost basis on exactly the right positions |
| cover_note_grounded |  | Every number in the advisor cover note comes from the proposal |
| draft_only |  | Produces a draft for advisor approval, never orders |
| ladder_built |  | The Treasury sleeve is filled with real, outstanding Treasuries |
