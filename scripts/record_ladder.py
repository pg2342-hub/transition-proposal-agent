"""Record one live run of the 15 ladder requests: Claude turns each request into a spec.

    ANTHROPIC_API_KEY=... python scripts/record_ladder.py --run a
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import anthropic  # noqa: E402

from ladder.parse import parse  # noqa: E402
from transition.plan import FIRM  # noqa: E402


def main(run: str) -> None:
    client = anthropic.Anthropic(max_retries=6)
    out = []
    for line in (ROOT / "data" / "ladder_requests.jsonl").read_text().splitlines():
        r = json.loads(line)
        spec, usage = parse(client, r["request"], FIRM["statement_date"])
        out.append({"id": r["id"], "spec": spec, **usage})
    (ROOT / "runs" / "claude" / f"ladder_{run}.jsonl").write_text("".join(json.dumps(x) + "\n" for x in out), encoding="utf-8")
    print(f"ladder_{run}: {len(out)} requests, ${sum(x['cost_usd'] for x in out):.3f}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True, choices=["a", "b", "c"])
    main(ap.parse_args().run)
