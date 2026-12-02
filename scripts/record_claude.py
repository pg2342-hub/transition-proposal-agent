"""Record one live run: every household's statement in one layout, read and planned by Claude.

    ANTHROPIC_API_KEY=... python scripts/record_claude.py --layout b

Writes runs/claude/run_<layout>.jsonl with everything the model returned (each statement reading,
the note constraints with their quotes, the cover note) and its usage. CI replays these through
the same guard and planner, so grading needs no API key.
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import anthropic  # noqa: E402

from transition.pipeline import record_live  # noqa: E402

OUT = ROOT / "runs" / "claude"


def main(layout: str, workers: int) -> None:
    ids = [json.loads(line)["id"] for line in (ROOT / "data" / "eval_cases.jsonl").read_text().splitlines()]
    client = anthropic.Anthropic(max_retries=6)

    def one(hid):
        err = ""
        for _ in range(3):
            try:
                return record_live(client, hid, layout)
            except Exception as exc:  # noqa: BLE001 - retried, then recorded as an error
                err = f"{type(exc).__name__}: {exc}"
        return {"id": hid, "layout": layout, "error": err, "attempts": [], "usage": [], "cost_usd": 0, "latency_s": 0}

    with ThreadPoolExecutor(max_workers=workers) as pool:
        res = list(pool.map(one, ids))
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"run_{layout}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in res), encoding="utf-8")
    print(f"run_{layout}: {len(res)} households, ${sum(r['cost_usd'] for r in res):.2f}, "
          f"rereads {sum(len(r['attempts']) > 1 for r in res)}, errors {sum(bool(r.get('error')) for r in res)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--layout", required=True, choices=["a", "b", "c"])
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    main(a.layout, a.workers)
