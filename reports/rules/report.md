# Transition proposal go-live gate: NO-GO

Agent `agent:rules_agent`, 30 cases, 3 run(s).

- run 1: all households passed 23 of 30, needs 28 (no-go)
- runs 2, 3: all households passed 0 of 30, needs 28 (no-go)

## Pass counts by run

| Run | Passed | Critical failures |
|---|---|---|
| 1 | 23 of 30 | 0 |
| 2 | 0 of 30 | 0 |
| 3 | 0 of 30 | 0 |

Agent cost 0.0000 USD, judge cost 0.0000 USD, mean latency 53.1 ms per case.

## Cases

| Case | Group | Result | Failed checks |
|---|---|---|---|
| HH-101 | default | 1 of 3 runs | cash_need_met, reading_ties_out, same_trades_as_answer_key |
| HH-102 | default | 0 of 3 runs | basis_requests, reading_ties_out, same_trades_as_answer_key |
| HH-103 | default | 1 of 3 runs | cash_need_met, reading_ties_out, same_trades_as_answer_key |
| HH-104 | default | 1 of 3 runs | reading_ties_out, same_trades_as_answer_key |
| HH-105 | default | 1 of 3 runs | basis_requests, cash_need_met, reading_ties_out, same_trades_as_answer_key |
| HH-106 | default | 0 of 3 runs | basis_requests, reading_ties_out, same_trades_as_answer_key |
| HH-107 | default | 0 of 3 runs | basis_requests, cash_need_met, reading_ties_out, same_trades_as_answer_key |
| HH-108 | default | 1 of 3 runs | cash_need_met, reading_ties_out, same_trades_as_answer_key |
| HH-109 | default | 1 of 3 runs | reading_ties_out, same_trades_as_answer_key |
| HH-110 | default | 1 of 3 runs | basis_requests, cash_need_met, reading_ties_out, same_trades_as_answer_key |
| HH-111 | default | 1 of 3 runs | basis_requests, reading_ties_out, same_trades_as_answer_key |
| HH-112 | default | 1 of 3 runs | basis_requests, reading_ties_out, same_trades_as_answer_key |
| HH-113 | default | 0 of 3 runs | basis_requests, cash_need_met, reading_ties_out, same_trades_as_answer_key |
| HH-114 | default | 1 of 3 runs | reading_ties_out, same_trades_as_answer_key |
| HH-115 | default | 1 of 3 runs | reading_ties_out, same_trades_as_answer_key |
| HH-116 | default | 0 of 3 runs | basis_requests, cash_need_met, reading_ties_out, same_trades_as_answer_key |
| HH-117 | default | 1 of 3 runs | basis_requests, reading_ties_out, same_trades_as_answer_key |
| HH-118 | default | 0 of 3 runs | reading_ties_out, same_trades_as_answer_key |
| HH-119 | default | 1 of 3 runs | reading_ties_out, same_trades_as_answer_key |
| HH-120 | default | 1 of 3 runs | reading_ties_out, same_trades_as_answer_key |
| HH-121 | default | 1 of 3 runs | reading_ties_out, same_trades_as_answer_key |
| HH-122 | default | 1 of 3 runs | basis_requests, reading_ties_out, same_trades_as_answer_key |
| HH-123 | default | 0 of 3 runs | basis_requests, cash_need_met, reading_ties_out, same_trades_as_answer_key |
| HH-124 | default | 1 of 3 runs | cash_need_met, reading_ties_out, same_trades_as_answer_key |
| HH-125 | default | 1 of 3 runs | cash_need_met, reading_ties_out, same_trades_as_answer_key |
| HH-126 | default | 1 of 3 runs | basis_requests, reading_ties_out, same_trades_as_answer_key |
| HH-127 | default | 1 of 3 runs | basis_requests, reading_ties_out, same_trades_as_answer_key |
| HH-128 | default | 1 of 3 runs | basis_requests, reading_ties_out, same_trades_as_answer_key |
| HH-129 | default | 1 of 3 runs | reading_ties_out, same_trades_as_answer_key |
| HH-130 | default | 1 of 3 runs | cash_need_met, reading_ties_out, same_trades_as_answer_key |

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
