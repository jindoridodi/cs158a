#!/usr/bin/env python3
"""Analyze E2 buffer, queueing-delay, and utilization trials.

Run from the project root with ``python3 -m analysis.e2``.
"""
from __future__ import annotations

import argparse
import math
import re
import statistics
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from utils.parser import parse_iperf_json, parse_ss_file


ROOT = Path(__file__).resolve().parents[1]
BUFFERS = (0.1, 1.0, 4.0)
ALGORITHMS = ("reno", "cubic", "bbr")
TRIALS = range(1, 6)
WARMUP_S = 5.0
FLOW_END_S = 59.5


def mean_std(values):
    values = list(values)
    return statistics.fmean(values), statistics.stdev(values) if len(values) > 1 else 0.0


def measured_rtt_min_ms(path):
    text = path.read_text()
    samples = [float(value) for value in re.findall(r"time=([\d.]+) ms", text)]
    if len(samples) < 2:
        raise ValueError(f"{path}: expected validation ping samples after the initial ARP reply")
    # The first ping includes ARP resolution, not just path propagation delay.
    return min(samples[1:])


def collect_trials(data_dir, rtt_min, capacity):
    trials = []
    for buffer in BUFFERS:
        setting = f"b{buffer:g}"
        for algorithm in ALGORITHMS:
            for trial in TRIALS:
                stem = f"e2_{setting}_{algorithm}_t{trial}"
                json_path = data_dir / f"{stem}.json"
                ss_path = data_dir / f"{stem}_ss.txt"
                if not json_path.is_file() or not ss_path.is_file():
                    raise FileNotFoundError(f"missing E2 trial files: {json_path} and/or {ss_path}")

                iperf = parse_iperf_json(json_path, WARMUP_S)
                if iperf.get("cc") and iperf["cc"] != algorithm:
                    raise ValueError(f"{json_path}: recorded {iperf['cc']}, expected {algorithm}")
                ss_rows = [
                    row for row in parse_ss_file(ss_path)
                    if WARMUP_S <= row["t"] < FLOW_END_S and row["rtt"] is not None
                ]
                if not ss_rows:
                    raise ValueError(f"{ss_path}: no usable steady-state RTT samples")

                trials.append({
                    "buffer": buffer,
                    "algorithm": algorithm,
                    "trial": trial,
                    "rtt_ms": statistics.fmean(row["rtt"] for row in ss_rows),
                    "rtt_min_ms": rtt_min,
                    "throughput_mbps": iperf["x"],
                    "capacity_mbps": capacity,
                })
    return trials


def summarize(trials):
    groups = defaultdict(list)
    for row in trials:
        groups[(row["buffer"], row["algorithm"])].append(row)
    summaries = {}
    for key, rows in groups.items():
        # Incomplete sweeps must not silently change the five-trial statistics.
        if len(rows) != len(TRIALS):
            raise ValueError(f"{key}: expected {len(TRIALS)} trials, found {len(rows)}")
        summaries[key] = {
            "queue_delay_ms": mean_std(row["rtt_ms"] - row["rtt_min_ms"] for row in rows),
            "utilization": mean_std(row["throughput_mbps"] / row["capacity_mbps"] for row in rows),
        }
    return summaries


def print_summary(summaries, rtt_min, capacity):
    print(f"RTT_min={rtt_min:.2f} ms; bottleneck capacity={capacity:g} Mbps")
    print("buffer_bdp algorithm queue_delay_ms_mean_sd utilization_percent_mean_sd predicted_peak_delay_ms")
    for buffer in BUFFERS:
        for algorithm in ALGORITHMS:
            values = summaries[(buffer, algorithm)]
            delay, delay_sd = values["queue_delay_ms"]
            util, util_sd = values["utilization"]
            print(
                f"{buffer:g} {algorithm:<9} {delay:.2f} +/- {delay_sd:.2f} "
                f"{100 * util:.1f} +/- {100 * util_sd:.1f} {buffer * rtt_min:.2f}"
            )


def plot_summary(summaries, rtt_min, output):
    positions = range(len(BUFFERS))
    offsets = {"reno": -0.16, "cubic": 0.0, "bbr": 0.16}
    colors = {"reno": "#257de0", "cubic": "#f47230", "bbr": "#00b894"}
    fig, (delay_ax, util_ax) = plt.subplots(1, 2, figsize=(11, 4.8), layout="constrained")

    for algorithm in ALGORITHMS:
        delay = [summaries[(buffer, algorithm)]["queue_delay_ms"] for buffer in BUFFERS]
        utilization = [summaries[(buffer, algorithm)]["utilization"] for buffer in BUFFERS]
        xs = [position + offsets[algorithm] for position in positions]
        delay_ax.errorbar(
            xs, [value[0] for value in delay], yerr=[value[1] for value in delay],
            color=colors[algorithm], marker="o", capsize=3,
            label=f"{algorithm.upper()} (mean ± SD, n=5)",
        )
        util_ax.errorbar(
            xs, [100 * value[0] for value in utilization],
            yerr=[100 * value[1] for value in utilization], color=colors[algorithm],
            marker="o", capsize=3, label=f"{algorithm.upper()} (mean ± SD, n=5)",
        )

    delay_ax.plot(positions, [buffer * rtt_min for buffer in BUFFERS], "k--", label="Predicted peak (B/C)")
    for ax in (delay_ax, util_ax):
        ax.set_xticks(list(positions), labels=[f"{buffer:g}" for buffer in BUFFERS])
        ax.set_xlabel("Bottleneck buffer (BDP)")
        ax.grid(True, alpha=0.25)
        ax.legend(fontsize=8)
    delay_ax.set_ylabel("Mean queueing delay (ms)")
    delay_ax.set_title("Queueing delay and predicted peak")
    util_ax.set_ylabel("Link utilization (%)")
    util_ax.set_ylim(bottom=0)
    util_ax.set_title("Steady-state utilization")
    fig.suptitle("E2: Buffer size, queueing delay, and utilization")
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=180)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data/e2")
    parser.add_argument("--output", type=Path, default=ROOT / "plots/e2_buffer_delay_utilization.png")
    parser.add_argument("--capacity-mbps", type=float, default=50.0)
    parser.add_argument("--rtt-min-ms", type=float)
    args = parser.parse_args()
    if not math.isfinite(args.capacity_mbps) or args.capacity_mbps <= 0:
        parser.error("--capacity-mbps must be finite and positive")

    rtt_min = args.rtt_min_ms
    if rtt_min is None:
        rtt_min = measured_rtt_min_ms(ROOT / "data/validation/ping.txt")
    if not math.isfinite(rtt_min) or rtt_min <= 0:
        parser.error("RTT_min must be a finite positive value")

    summaries = summarize(collect_trials(args.data_dir, rtt_min, args.capacity_mbps))
    print_summary(summaries, rtt_min, args.capacity_mbps)
    plot_summary(summaries, rtt_min, args.output)
    print(f"\nWrote {args.output}")


if __name__ == "__main__":
    main()
