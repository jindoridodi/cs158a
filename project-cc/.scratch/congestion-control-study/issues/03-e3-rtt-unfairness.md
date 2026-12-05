# E3: Same algorithm with different RTTs

Status: complete

## Goal

Measure how different round-trip times affect throughput sharing and convergence when two flows run the same congestion-control algorithm.

## Experiment

- Use `--bw 50 --delay 10ms --delay1 40ms --buf 1`, yielding configured propagation RTTs of 20 ms and 80 ms.
- Run simultaneous Reno/Reno, CUBIC/CUBIC, and BBR/BBR pairs.
- Collect five 60-second trials per algorithm pair, sampling both senders.
- Retain each sender's raw sampler and iperf3 JSON files under `data/e3/`, with `_snd0` and `_snd1` suffixes.

The runner supports this sweep:

```bash
sudo python3 run_experiments.py --exp e3 --trials 5
```

## Analysis

- Use each sender's mean measured RTT from its `ss` samples; do not use the configured delay values as the measured RTT ratio.
- Compare throughput ratio `x₀/x₁` with measured RTT ratio `RTT₁/RTT₀` and its square. Discuss Reno's inverse-RTT model and the possibility that drop-tail behavior produces a ratio closer to the squared model; compare CUBIC and BBR as well.
- Compute Jain's fairness index from paired 0.5-second throughput intervals in a sliding five-second window (10 intervals) and plot it over time.
- Preserve the five-trial results for uncertainty reporting.

## Deliverables

- `analysis/e3.py` and plots in `plots/` showing throughput-ratio/model comparisons and Jain's index over time.
- Replace the E3 TODO in `README.md` with the method, plots, measured RTTs, observed results, and explanations for significant trends or deviations.

## Acceptance criteria

- [x] All 15 expected paired trials (30 flow outputs and 30 sampler files) are present and valid under `data/e3/`.
- [x] Both flows start together, and every paired observation uses the corresponding snd0 and snd1 files from the same trial.
- [x] The analysis uses measured RTTs and aligns intervals by absolute start time for the sliding fairness calculation.
- [x] Plot axes include units; five-trial summaries show error bars.
- [x] The report compares the measured ratios to the stated models and explains deviations rather than dismissing the models.
