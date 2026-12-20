"""Keep one evidence root per concurrent main-study dispatcher."""

import json

from ecostream.provenance import sha256_file


def main_run_roots(plan):
    receipt = plan / "parallel-dispatch.json"
    if not receipt.is_file():
        return {1: plan / "runs", 2: plan / "runs"}
    recorded = json.loads(receipt.read_text(encoding="utf-8"))
    if recorded.get("order_sha256") != sha256_file(plan / "order.json"):
        raise ValueError("the main parallel dispatch receipt has a different assignment order")
    return {part: plan / f"runs-part-{part}" for part in (1, 2)}
