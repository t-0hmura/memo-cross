"""Summarize benchmark results as a Markdown table."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from statistics import median


def markdown(results):
    repeats = Counter((row["case"], row["condition"]) for row in results)
    if not repeats:
        raise ValueError("No completed runs found in results.jsonl")
    low, high = min(repeats.values()), max(repeats.values())
    counts = str(low) if low == high else f"{low}–{high}"
    rows = [
        "# Agent decision-following benchmark", "",
        f"Repeats recorded per case and condition: {counts}. Total runs: {len(results)}.", "",
        "| Condition | Task type | Passed / runs | Pass rate | Median seconds | Median tokens (reported runs) |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    groups = defaultdict(list)
    for row in results:
        groups[row["condition"], "all"].append(row)
        groups[row["condition"], row["type"]].append(row)
    for (condition, kind), group in sorted(groups.items()):
        count = len(group)
        passed = sum(row["passed"] for row in group)
        seconds = median(row["wall_seconds"] for row in group)
        tokens = [row["tokens"] for row in group if row["tokens"] is not None]
        token_cell = f"{median(tokens):g} ({len(tokens)})" if tokens else "—"
        rows.append(f"| {condition} | {kind} | {passed}/{count} | {passed / count:.1%} | {seconds:.3f} | {token_cell} |")
    return "\n".join(rows) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results_dir", type=Path)
    args = parser.parse_args()
    try:
        with (args.results_dir / "results.jsonl").open(encoding="utf-8") as stream:
            results = [json.loads(line) for line in stream if line.strip()]
        print(markdown(results), end="")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
