# E1: Single-flow congestion window over time

Status: open

## Goal

Measure and compare the congestion-window evolution of Reno, CUBIC, and BBR in the validated dumbbell network.

## Experiment

- Use the default topology: `--bw 50 --delay 10ms --buf 1`.
- Run one sender flow at a time for each algorithm: Reno, CUBIC, and BBR.
- Collect five 60-second trials per algorithm so BBR's periodic ProbeRTT behavior can appear and trial variation can be reported.
- Keep the raw `ss` sampler and iperf3 JSON files in `data/e1/` using the existing naming convention.

The runner already supports this sweep:

```bash
sudo python3 run_experiments.py --exp e1 --trials 5
```

## Deliverables

- `analysis/e1.py` and a generated plot in `plots/` showing cwnd (packets) against elapsed time (seconds) for all three algorithms.
- Align the five trials by elapsed sampler time and show their variation with error bars.
- Compare Reno with the AIMD sawtooth; compare CUBIC with `W(t) = C_c(t − K)^3 + W_max`, using `C_c = 0.4`, `β = 0.7`, and `K = ∛(W_max(1 − β)/C_c)`; identify BBR's ProbeBW cycling and periodic ProbeRTT dip.
- Replace the E1 TODO in `README.md` with the plot, method, observed results, and explanations for significant trends or deviations from the models.

## Acceptance criteria

- All 15 expected trials have valid raw sampler and iperf3 files under `data/e1/`.
- The analysis uses sampler timestamps relative to the first timestamp and the data socket selected by the existing parser.
- Plot axes include units, the three algorithms are identifiable, and five-trial error bars are visible.
- The report describes observed behavior and explains deviations by identifying an assumption or emulation artifact; it does not conclude only that a model is wrong.
