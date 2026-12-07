#!/usr/bin/env python3
"""Analyze E5 random-loss trials.

Run from the project root with::

    python3 -m analysis.e5

The script uses the shared parsers, computes steady-state throughput from the
iperf3 JSON files, estimates MSS and RTT from the ss sampler, and compares the
measurements with the capped Mathis model.
"""
from __future__ import annotations

import argparse
import math
import re
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt

from utils.parser import parse_iperf_json, parse_ss_file, parse_trial_name


CAPACITY_MBPS = 50.0
ALGORITHMS = ("reno", "cubic", "bbr")
LOSS_PERCENT = (0.01, 0.1, 0.5, 1.0, 2.0)


def mean(values):
    return sum(values) / len(values) if values else float("nan")


def sample_mean(rows, key):
    values = [row[key] for row in rows if row.get(key) is not None]
    return mean(values)


def sample_std(values):
    if len(values) < 2:
        return 0.0
    avg = mean(values)
    return math.sqrt(sum((value - avg) ** 2 for value in values) / (len(values) - 1))


def mathis_mbps(mss_bytes, rtt_ms, probability):
    """Return the Mathis prediction in Mbps, capped at bottleneck capacity."""
    if not mss_bytes or not rtt_ms or probability <= 0:
        return float("nan")
    bytes_per_second = (mss_bytes / (rtt_ms / 1000.0)) * math.sqrt(3.0 / (2.0 * probability))
    return min(CAPACITY_MBPS, bytes_per_second * 8.0 / 1e6)


def collect_trials(data_dir):
    trials = []
    for json_path in sorted(data_dir.glob("e5_*.json")):
        meta = parse_trial_name(json_path.name)
        # Ignore files that do not match the E5 trial naming convention.
        if not meta or meta["exp"] != "e5":
            continue
        ss_path = json_path.with_name(json_path.stem + "_ss.txt")
        json_data = parse_iperf_json(json_path)
        ss_rows = parse_ss_file(ss_path)
        if not ss_rows:
            raise ValueError(f"{ss_path}: no usable samples")
        if json_data.get("cc") and json_data["cc"] != meta["alg"]:
            raise ValueError(
                f"{json_path}: recorded {json_data['cc']}, expected {meta['alg']}"
            )

        loss_percent = float(re.fullmatch(r"l([0-9.]+)", meta["setting"]).group(1))
        probability = loss_percent / 100.0
        mss = sample_mean(ss_rows, "mss")
        rtt = sample_mean(ss_rows, "rtt")
        trials.append(
            {
                "setting": meta["setting"],
                "loss_percent": loss_percent,
                "p": probability,
                "algorithm": meta["alg"],
                "trial": meta["trial"],
                "throughput_mbps": json_data["x"],
                "receiver_mbps": json_data["rcv_mbps"],
                "retransmits": json_data["retransmits"],
                "mss": mss,
                "rtt_ms": rtt,
                "mathis_mbps": mathis_mbps(mss, rtt, probability),
            }
        )
    # Check the expected file count before calculating five-trial summaries.
    expected = len(LOSS_PERCENT) * len(ALGORITHMS) * 5
    if len(trials) != expected:
        raise ValueError(f"expected {expected} trials, found {len(trials)}")
    return trials


def summarize(trials):
    grouped = defaultdict(list)
    for trial in trials:
        grouped[(trial["loss_percent"], trial["algorithm"])].append(trial)
    rows = []
    for loss_percent in LOSS_PERCENT:
        for algorithm in ALGORITHMS:
            group = grouped[(loss_percent, algorithm)]
            rows.append(
                {
                    "loss_percent": loss_percent,
                    "p": loss_percent / 100.0,
                    "algorithm": algorithm,
                    "n": len(group),
                    "throughput_mean": mean([x["throughput_mbps"] for x in group]),
                    "throughput_std": sample_std([x["throughput_mbps"] for x in group]),
                    "rtt_mean": mean([x["rtt_ms"] for x in group]),
                    "mss_mean": mean([x["mss"] for x in group]),
                    "mathis_mean": mean([x["mathis_mbps"] for x in group]),
                    "retransmits_mean": mean([x["retransmits"] for x in group]),
                }
            )
    return rows


def print_summary(rows):
    print("loss_percent probability algorithm throughput_mbps mean_std rtt_ms mss mathis_mbps retransmits")
    for row in rows:
        print(
            f"{row['loss_percent']:>11g} {row['p']:<11g} {row['algorithm']:<9} "
            f"{row['throughput_mean']:>7.2f} +/- {row['throughput_std']:<6.2f} "
            f"{row['rtt_mean']:>7.2f} {row['mss_mean']:>6.1f} "
            f"{row['mathis_mean']:>7.2f} {row['retransmits_mean']:>11.1f}"
        )


def plot_summary(rows, output_path):
    fig, ax = plt.subplots(figsize=(8.2, 5.6))
    colors = {"reno": "tab:blue", "cubic": "tab:orange", "bbr": "tab:green"}
    markers = {"reno": "o", "cubic": "s", "bbr": "^"}

    for algorithm in ALGORITHMS:
        selected = [row for row in rows if row["algorithm"] == algorithm]
        selected.sort(key=lambda row: row["p"])
        p = [row["p"] for row in selected]
        throughput = [row["throughput_mean"] for row in selected]
        error = [row["throughput_std"] for row in selected]
        ax.errorbar(
            p,
            throughput,
            yerr=error,
            label=algorithm.upper(),
            color=colors[algorithm],
            marker=markers[algorithm],
            linewidth=1.8,
            capsize=3,
        )

    # Mathis models Reno, so draw its prediction against Reno's loss settings only.
    reno = [row for row in rows if row["algorithm"] == "reno"]
    reno.sort(key=lambda row: row["p"])
    ax.plot(
        [row["p"] for row in reno],
        [row["mathis_mean"] for row in reno],
        "k--",
        linewidth=1.8,
        label="Capped Mathis prediction",
    )
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("Random loss probability, p")
    ax.set_ylabel("Steady-state throughput (Mbps)")
    ax.set_title("E5: TCP throughput under random packet loss")
    ax.grid(True, which="both", linestyle=":", alpha=0.45)
    ax.legend()
    fig.tight_layout()
    fig.savefig(output_path, dpi=180)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data/e5"))
    parser.add_argument("--output", type=Path, default=Path("plots/e5_throughput.png"))
    args = parser.parse_args()

    trials = collect_trials(args.data_dir)
    rows = summarize(trials)
    print_summary(rows)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    plot_summary(rows, args.output)
    print(f"\nWrote {args.output}")


if __name__ == "__main__":
    main()
