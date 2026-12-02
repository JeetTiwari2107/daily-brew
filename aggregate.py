"""Summarize saved Daily Brew token, latency, retry, cost, and hand-mark data."""

import argparse
import json
import statistics
import sys
from pathlib import Path
import re

# Google pricing page, checked 2026-12-02.
INPUT_USD_PER_M = 0.25
OUTPUT_USD_PER_M = 1.50
# Assumed USD-to-INR rate, set 2026-12-02; not an official rate.
USD_TO_INR = 92

ROOT = Path(__file__).parent


def load_results(filename):
    path = ROOT / filename
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"{filename}: {error}") from None
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"{filename}: expected a non-empty result list")

    for index, row in enumerate(rows, start=1):
        for field in ("input_tokens", "output_tokens"):
            if row.get(field) is None:
                raise ValueError(f"{filename} row {index}: {field} is None")
    return rows


def count_good_marks(filename):
    text = (ROOT / filename).read_text(encoding="utf-8")
    blocks = []
    current = None
    for line in text.splitlines():
        match = re.match(r"^\s*(\d+)\.\s+", line)
        if match:
            if current is not None:
                blocks.append(current)
            current = {"number": int(match.group(1)), "mark": None}
        elif current is not None and line.startswith("Mark (good/bad):"):
            current["mark"] = line.partition(":")[2].strip()
    if current is not None:
        blocks.append(current)

    problems = []
    if len(blocks) != 15:
        problems.append(
            f"{filename}: expected 15 blocks, found {len(blocks)}"
        )
    good = 0
    for position in range(1, 16):
        block = next((item for item in blocks if item["number"] == position), None)
        if block is None or block["mark"] not in ("good", "bad"):
            problems.append(f"{filename}: block {position} has a blank or invalid mark")
        elif block["mark"] == "good":
            good += 1
    return good, problems


def summarize(filename, rows, good_marks):
    input_values = [row["input_tokens"] for row in rows]
    output_values = [row["output_tokens"] for row in rows]
    latencies = [row["latency_s"] for row in rows]
    single_attempt_latencies = [
        row["latency_s"] for row in rows if row.get("attempts") == 1
    ]
    attempts = [row.get("attempts", 1) for row in rows]
    retry_wait = sum(row.get("retry_wait_s", 0) or 0 for row in rows)
    cached_values = [row.get("cached_tokens") for row in rows]
    cached_total = sum(value or 0 for value in cached_values)
    cached_label = (
        f"{cached_total} (all null)"
        if all(value is None for value in cached_values)
        else str(cached_total)
    )
    average_input = statistics.mean(input_values)
    average_output = statistics.mean(output_values)
    cost_usd = (
        average_input / 1_000_000 * INPUT_USD_PER_M
        + average_output / 1_000_000 * OUTPUT_USD_PER_M
    ) * 1000

    return [
        filename,
        f"{average_input:.2f}",
        f"{average_output:.2f}",
        f"${cost_usd:.6f}",
        f"Rs {cost_usd * USD_TO_INR:.4f}",
        f"{statistics.mean(latencies):.2f}",
        f"{statistics.median(latencies):.2f}",
        f"{statistics.mean(single_attempt_latencies):.2f}"
        if single_attempt_latencies else "n/a",
        str(sum(attempt > 1 for attempt in attempts)),
        f"{retry_wait:.2f}",
        cached_label,
        good_marks,
    ]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-marks", action="store_true")
    args = parser.parse_args()

    try:
        baseline = load_results("results_baseline.json")
        mine = load_results("results_mine.json")
        if args.skip_marks:
            baseline_marks = mine_marks = "not marked"
        else:
            baseline_count, baseline_problems = count_good_marks(
                "eval/score_baseline.md"
            )
            mine_count, mine_problems = count_good_marks("eval/score_mine.md")
            problems = baseline_problems + mine_problems
            if problems:
                for problem in problems:
                    print(problem, file=sys.stderr)
                return 1
            baseline_marks = f"{baseline_count}/15"
            mine_marks = f"{mine_count}/15"

        rows = [
            summarize("baseline", baseline, baseline_marks),
            summarize("mine", mine, mine_marks),
        ]
    except (ValueError, OSError, KeyError, TypeError) as error:
        print("Error: " + str(error), file=sys.stderr)
        return 1

    headers = [
        "Run", "Avg input tokens", "Avg output tokens", "Cost / 1,000 (USD)",
        "Cost / 1,000 (Rs)", "Mean latency (s)", "Median latency (s)",
        "Mean latency (attempts=1)", "Rows attempts > 1", "Total retry_wait_s",
        "Cached tokens", "Good answers / 15",
    ]
    print("| " + " | ".join(headers) + " |")
    print("| " + " | ".join("---" for _ in headers) + " |")
    for row in rows:
        print("| " + " | ".join(row) + " |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
