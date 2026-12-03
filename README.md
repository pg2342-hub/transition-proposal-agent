# transition-proposal-agent

An agent that reads a prospect's brokerage statement and the advisor's intake note, then drafts a tax-aware transition proposal for the advisor to approve. A Treasury ladder builder fills the model's bond sleeve with real, outstanding Treasuries.

Demo page: [pranavgudise.dev/transition-proposal-agent](https://pranavgudise.dev/transition-proposal-agent/)

## What it does

When an advisor joins a firm, every client account they bring has to be moved into the firm's models. Each move starts with a statement from the old custodian, in that custodian's format, and a note from the advisor about what the client wants. The proposal has to read lot-level cost basis, keep the lots that must not be sold, stay inside the gains the client agreed to realize, and leave the cash they need.

1. **Reading** (`transition/reader.py`). Claude reads the statement PDF lot by lot and the advisor's note, returning structured data. Every constraint it takes from the note carries the note's exact words.
2. **Code checks** (`transition/guard.py`). A statement reading must tie to the statement's own totals (positions, lots, cash, accrued interest) before anything is planned; if it does not, Claude gets one retry with the discrepancies, and after that the household goes to a person. A gain budget whose quote is not in the note falls back to firm policy. A hold whose quote is not in the note is still kept and flagged: wrongly keeping a position is cheap, wrongly selling one is not.
3. **The plan** (`transition/plan.py`) is plain code. Losses first, then the gains that cost the least per dollar freed, up to the budget. It holds client holds, lots with no reported basis (and asks for the basis), fund shares inside their deferred sales charge window, short-term gains, and positions already in the model. Every gain is computed here, never by the model.
4. **The cover note.** Claude writes four to six sentences for the advisor; any number in it that the proposal does not contain replaces it with a plain template.
5. **Treasury ladder** (`ladder/`). Claude turns an advisor's sentence ("ladder half of it over 5 years, first one next December") into a spec. Code refuses an amount that the request's own numbers do not support, then picks outstanding Treasury notes and bonds from the Treasury's auction records and prices them off the daily par yield curve.

Nothing places orders. Every proposal is a draft for the advisor.

## Results

Live runs on `claude-opus-5-5`, recorded in GitHub Actions and graded with golive-gate. Each statement layout is a separate run over the same 30 households.

| | Layout A | Layout B | Layout C | Critical errors |
|---|---|---|---|---|
| Claude reads the statement and the note | 30 of 30 | 30 of 30 | 30 of 30 | 0 |
| Template parser plus keyword rules | 23 of 30 | 0 of 30 | 0 of 30 | 0 |

Gate: 28 of 30 on every layout with zero critical failures. Claude passes; the template parser cannot tie out layouts B and C, so it proposes nothing there, and on its own layout it misses cash needs and basis requests written in words it does not look for.

Cost: $8.25 for 90 households ($0.09 each at list price), median 24 seconds. No reading needed the retry after the tie-out check.

Treasury ladders, 15 requests, three runs: Claude 14 of 15 on every run with zero critical errors (gate 14); keyword rules 3 of 15 with three overspends. The one miss is "first one next December", read on November 30 as the coming month. Two requests ask for a last rung where no outstanding Treasury matures within 75 days; the builder names the gap rather than filling it, and the check accepts a named gap, and a test confirms the answer key's own spec runs into the same gap on this data.

Cover notes: the model sometimes adds a bold title; the pipeline strips markdown for display and changes no words or numbers.

## Run it

```
pip install -r requirements.txt
pytest -q tests                                                     # no API key
golive run golive.yml --agent agent:rules_agent --out reports/rules  # the template parser
golive run golive.yml --agent agent:claude_replay --out reports/claude  # grade the recorded Claude runs, no key
golive run ladder.yml --agent agent:ladder_claude_replay --out reports/ladder_claude
```

Replay grading maps the first, second and third golive run to layouts A, B and C. Live runs need `ANTHROPIC_API_KEY` and run in the `claude.yml` workflow: fetch the Treasury data, read every statement in each layout, parse the ladder requests, grade, and commit the recordings. `ci.yml` regenerates the statements, runs the tests and grades the recordings on every push.

## Data

Invented: the 30 households, their statements in three layouts (`scripts/make_households.py`, `scripts/render_statements.py`), the advisor notes, the firm's models and policy (`data/firm/firm.yml`), and every price on the statements. Stocks and ETFs use public tickers with illustrative prices; the mutual funds and the two individual bonds are made up.

Public: Treasury notes and bonds from the Treasury's auction records (FiscalData `auctions_query`) and the Treasury daily par yield curve (`scripts/fetch_treasury.py`). Ladder prices are indicative, computed from the curve, not dealer quotes.
