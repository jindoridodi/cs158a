#!/usr/bin/env python3
"""Analyze E6: one, two, and four identical Reno flows.

Run from the project root after collecting E6 JSON files::

    python3 -m analysis.e6
"""
from __future__ import annotations

import argparse
import math
import re
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt

from utils.parser import parse_iperf_json


FLOW_COUNTS = (1, 2, 4)
TRIALS = 5
CAPACITY_MBPS = 50.0
NAME_RE = re.compile(r"^e6_n(?P<n>[124])_reno_t(?P<trial>[1-5])_f(?P<flow>[1-4])\.json$")


def mean(values):
    return sum(values) / len(values) if values else float("nan")


def stddev(values):
    if len(values) < 2:
        return 0.0
    avg = mean(values)
    return math.sqrt(sum((value - avg) ** 2 for value in values) / (len(values) - 1))


def parse_name(path):
    match = NAME_RE.fullmatch(path.name)
    if not match:
        return None
    return {key: int(value) for key, value in match.groupdict().items()}


def collect_trials(data_dir):
    grouped = defaultdict(dict)
    for path in sorted(data_dir.glob("e6_*.json")):
        meta = parse_name(path)
        if not meta:
            continue
        report = parse_iperf_json(path)
        if report.get("cc") and report["cc"] != "reno":
            raise ValueError(f"{path}: expected Reno, got {report['cc']}")
        steady = [rate for start, rate in zip(report["t"], report["mbps"]) if start >= 5.0]
        if not steady:
            raise ValueError(f"{path}: no steady-state intervals")
        key = (meta["n"], meta["trial"])
        if meta["flow"] in grouped[key]:
            raise ValueError(f"duplicate flow {meta['flow']} in {key}")
        grouped[key][meta["flow"]] = mean(steady)

    # Reject partial or extra runs so every flow count has the same five trials.
    expected = {(n, trial) for n in FLOW_COUNTS for trial in range(1, TRIALS + 1)}
    if set(grouped) != expected:
        missing = sorted(expected - set(grouped))
        unexpected = sorted(set(grouped) - expected)
        raise ValueError(f"trial groups missing={missing}, unexpected={unexpected}")

    trials = []
    for n, trial in sorted(grouped):
        flows = grouped[(n, trial)]
        # A missing client would bias both aggregate throughput and fairness.
        expected_flows = set(range(1, n + 1))
        if set(flows) != expected_flows:
            raise ValueError(
                f"n={n}, trial={trial}: expected flows {sorted(expected_flows)}, "
                f"found {sorted(flows)}"
            )
        rates = [flows[index] for index in sorted(flows)]
        total = sum(rates)
        fairness = total * total / (n * sum(rate * rate for rate in rates))
        trials.append(
            {
                "n": n,
                "trial": trial,
                "per_flow": mean(rates),
                "total": total,
                "fairness": fairness,
            }
        )
    return trials


def summarize(trials):
    rows = []
    for n in FLOW_COUNTS:
        selected = [trial for trial in trials if trial["n"] == n]
        rows.append(
            {
                "n": n,
                "per_flow_mean": mean([x["per_flow"] for x in selected]),
                "per_flow_std": stddev([x["per_flow"] for x in selected]),
                "total_mean": mean([x["total"] for x in selected]),
                "total_std": stddev([x["total"] for x in selected]),
                "fairness_mean": mean([x["fairness"] for x in selected]),
                "fairness_std": stddev([x["fairness"] for x in selected]),
            }
        )
    return rows


def print_summary(rows):
    print("flows per_flow_mbps total_mbps fairness")
    for row in rows:
        print(
            f"{row['n']:>5} "
            f"{row['per_flow_mean']:>7.2f} +/- {row['per_flow_std']:<6.2f} "
            f"{row['total_mean']:>7.2f} +/- {row['total_std']:<6.2f} "
            f"{row['fairness_mean']:.4f} +/- {row['fairness_std']:.4f}"
        )


def plot_results(rows, output_dir):
    output_dir.mkdir(parents=True, exist_ok=True)
    x = [row["n"] for row in rows]

    fig, ax = plt.subplots(figsize=(7.5, 5.0))
    ax.errorbar(x, [row["total_mean"] for row in rows],
                yerr=[row["total_std"] for row in rows],
                marker="o", capsize=4, label="Measured total")
    ax.axhline(CAPACITY_MBPS, color="black", linestyle="--", label="50 Mbps capacity")
    ax.set_xlabel("Number of simultaneous Reno flows")
    ax.set_ylabel("Total throughput (Mbps)")
    ax.set_title("E6: total throughput versus flow count")
    ax.set_xticks(x)
    ax.grid(True, linestyle=":", alpha=0.5)
    ax.legend()
    fig.tight_layout()
    fig.savefig(output_dir / "e6_total_throughput.png", dpi=180)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7.5, 5.0))
    ax.errorbar(x, [row["per_flow_mean"] for row in rows],
                yerr=[row["per_flow_std"] for row in rows],
                marker="o", capsize=4, label="Measured mean per-flow")
    ax.plot(x, [CAPACITY_MBPS / n for n in x], "k--", label="50/n reference")
    ax.set_xlabel("Number of simultaneous Reno flows")
    ax.set_ylabel("Mean per-flow throughput (Mbps)")
    ax.set_title("E6: per-flow throughput versus flow count")
    ax.set_xticks(x)
    ax.grid(True, linestyle=":", alpha=0.5)
    ax.legend()
    fig.tight_layout()
    fig.savefig(output_dir / "e6_per_flow_throughput.png", dpi=180)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7.5, 5.0))
    ax.errorbar(x, [row["fairness_mean"] for row in rows],
                yerr=[row["fairness_std"] for row in rows],
                marker="o", capsize=4)
    ax.set_xlabel("Number of simultaneous Reno flows")
    ax.set_ylabel("Jain's fairness index")
    ax.set_title("E6: fairness versus flow count")
    ax.set_xticks(x)
    ax.set_ylim(0, 1.05)
    ax.grid(True, linestyle=":", alpha=0.5)
    fig.tight_layout()
    fig.savefig(output_dir / "e6_fairness.png", dpi=180)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data/e6"))
    parser.add_argument("--output-dir", type=Path, default=Path("plots"))
    args = parser.parse_args()
    trials = collect_trials(args.data_dir)
    rows = summarize(trials)
    print_summary(rows)
    plot_results(rows, args.output_dir)
    print(f"\nWrote E6 plots under {args.output_dir}/")


if __name__ == "__main__":
    main()
