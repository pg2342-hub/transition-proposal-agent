"""The model's two reading jobs: the statement PDF and the advisor's note.

Each call uses structured outputs, so the answer comes back as JSON matching a schema. The guard (guard.py)
checks both readings before anything is planned.
"""

from __future__ import annotations

import base64
import json
import os
import time

MODEL = os.environ.get("TRANSITION_MODEL", "claude-opus-5-5")
PRICE_IN, PRICE_OUT = 4.0 / 1e6, 20.0 / 1e6  # USD per token, list price

LOT = {
    "type": "object",
    "properties": {
        "acquired": {"type": "string", "description": "YYYY-MM-DD"},
        "quantity": {"type": "number"},
        "cost_basis": {"type": ["number", "null"], "description": "Total cost of the lot in dollars; null when the statement says basis is not reported or unavailable"},
        "cdsc_until": {"type": ["string", "null"], "description": "YYYY-MM-DD the deferred sales charge ends for this lot, or null. If the statement only says shares held under 12 months carry the charge, use the purchase date plus one year."},
    },
    "required": ["acquired", "quantity", "cost_basis", "cdsc_until"],
}

STATEMENT_TOOL = {
    "name": "submit_statement",
    "description": "Submit everything the statement shows, lot by lot.",
    "input_schema": {
        "type": "object",
        "properties": {
            "account_type": {"type": "string", "description": "As printed"},
            "tax_status": {"type": "string", "enum": ["taxable", "tax_deferred"]},
            "statement_date": {"type": "string", "description": "YYYY-MM-DD"},
            "total_value": {"type": "number", "description": "Total or ending account value, including cash and accrued interest"},
            "cash": {"type": "number"},
            "accrued_interest": {"type": "number"},
            "positions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "symbol": {"type": "string", "description": "Ticker; CUSIP for individual bonds"},
                        "description": {"type": "string"},
                        "kind": {"type": "string", "enum": ["stock", "etf", "fund", "bond"]},
                        "sleeve": {"type": "string", "enum": ["us_equity", "intl_equity", "fixed_income"],
                                   "description": "Asset class: ADRs and international funds are intl_equity; bonds and bond or municipal funds are fixed_income"},
                        "price": {"type": "number", "description": "As printed; bonds per 100 of face"},
                        "quantity": {"type": "number", "description": "Shares; face value for bonds"},
                        "market_value": {"type": "number", "description": "Excluding accrued interest"},
                        "lots": {"type": "array", "items": LOT},
                    },
                    "required": ["symbol", "description", "kind", "sleeve", "price", "quantity", "market_value", "lots"],
                },
            },
        },
        "required": ["account_type", "tax_status", "statement_date", "total_value", "cash", "accrued_interest", "positions"],
    },
}

STATEMENT_SYSTEM = (
    "You read brokerage statements for a wealth firm's transition team. Report exactly what the statement shows. "
    "Every tax lot must appear once, under its position, with its own acquisition date, quantity and cost. When lots "
    "are listed in a separate section, match them to positions by description. Never infer a cost basis the statement "
    "does not give. Never invent a ticker: when the statement only prints a CUSIP, use the CUSIP."
)

NOTE_TOOL = {
    "name": "submit_constraints",
    "description": "Submit the client constraints in the advisor's note, each with the exact words it came from.",
    "input_schema": {
        "type": "object",
        "properties": {
            "model": {"type": "string", "enum": ["conservative", "moderate", "growth"]},
            "model_quote": {"type": "string"},
            "gain_budget": {"type": ["number", "null"], "description": "Dollars of net realized capital gains allowed this year; 0 if none allowed; null if the note says nothing. If the note changes the number, use the latest one."},
            "gain_budget_quote": {"type": ["string", "null"]},
            "holds": {
                "type": "array",
                "description": "Only securities the client wants kept. Not securities merely mentioned or open to selling.",
                "items": {
                    "type": "object",
                    "properties": {"symbol": {"type": "string", "description": "Symbol as it appears in the holdings list"}, "quote": {"type": "string"}},
                    "required": ["symbol", "quote"],
                },
            },
            "cash_need": {"type": "number", "description": "Dollars the client needs in cash soon; 0 if none"},
            "cash_need_quote": {"type": ["string", "null"]},
        },
        "required": ["model", "model_quote", "gain_budget", "gain_budget_quote", "holds", "cash_need", "cash_need_quote"],
    },
}

NOTE_SYSTEM = (
    "You turn an advisor's intake note into the constraints a transition proposal must respect. Quote the note word for "
    "word for every constraint. Map company names to the symbols in the holdings list you are given."
)

SUMMARY_SYSTEM = (
    "You write the cover note an advisor reads before approving a transition proposal. Four to six plain sentences, "
    "with no title and no markdown. "
    "Say what gets sold and why, what stays and why, the realized gain against the budget, and anything the advisor "
    "must do first (such as requesting missing cost basis). Use only numbers that appear in the proposal JSON, written "
    "the same way (dollars with commas and two decimals, or whole percents). Do not recommend anything the proposal "
    "does not contain. This is a draft for the advisor, not advice to the client."
)


def _usage(resp, t0: float) -> dict:
    u = resp.usage
    return {"input_tokens": u.input_tokens, "output_tokens": u.output_tokens,
            "cost_usd": round(u.input_tokens * PRICE_IN + u.output_tokens * PRICE_OUT, 5),
            "latency_s": round(time.time() - t0, 2), "model": MODEL}


def _strict(schema):
    """Structured outputs need every object closed to extra keys."""
    if isinstance(schema, dict):
        out = {k: _strict(v) for k, v in schema.items()}
        if out.get("type") == "object" or (isinstance(out.get("type"), list) and "object" in out["type"]):
            out["additionalProperties"] = False
        return out
    if isinstance(schema, list):
        return [_strict(x) for x in schema]
    return schema


def ask_json(client, tool: dict, **kw):
    """One request whose answer must match the tool's input schema (structured outputs; this model
    does not accept a forced tool call). Returns the parsed answer and the raw response."""
    resp = client.messages.create(output_config={"format": {"type": "json_schema", "schema": _strict(tool["input_schema"])}}, **kw)
    if getattr(resp, "stop_reason", None) == "refusal":
        raise ValueError(f"{tool['name']}: model declined")
    text = "".join(b.text for b in resp.content if b.type == "text")
    return json.loads(text), resp


def read_statement(client, pdf_bytes: bytes, feedback: str | None = None, previous: dict | None = None) -> tuple[dict, dict]:
    content = [{"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                               "data": base64.b64encode(pdf_bytes).decode()}},
               {"type": "text", "text": "Read this statement and submit it."}]
    messages = [{"role": "user", "content": content}]
    if feedback:
        messages[0]["content"][1]["text"] += (
            "\n\nYour previous reading did not reconcile with the statement's own totals:\n" + feedback
            + "\n\nPrevious reading:\n" + json.dumps(previous) + "\n\nRead the statement again and submit a corrected, complete reading."
        )
    t0 = time.time()
    out, resp = ask_json(client, STATEMENT_TOOL, model=MODEL, max_tokens=16000, system=STATEMENT_SYSTEM, messages=messages)
    return out, _usage(resp, t0)


def read_note(client, note: str, holdings: list[dict]) -> tuple[dict, dict]:
    listing = "\n".join(f"{p['symbol']}: {p['description']}" for p in holdings)
    t0 = time.time()
    out, resp = ask_json(
        client, NOTE_TOOL, model=MODEL, max_tokens=16000, system=NOTE_SYSTEM,
        messages=[{"role": "user", "content": f"Holdings list:\n{listing}\n\nAdvisor note:\n{note}"}])
    return out, _usage(resp, t0)


def write_summary(client, proposal: dict, client_name: str) -> tuple[str, dict]:
    t0 = time.time()
    resp = client.messages.create(
        model=MODEL, max_tokens=16000, system=SUMMARY_SYSTEM,
        messages=[{"role": "user", "content": f"Client: {client_name}\nProposal JSON:\n{json.dumps(proposal, indent=1)}"}])
    text = "".join(b.text for b in resp.content if b.type == "text").strip()
    return text, _usage(resp, t0)
