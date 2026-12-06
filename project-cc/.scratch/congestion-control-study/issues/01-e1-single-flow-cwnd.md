# E1: Single-flow congestion window over time

State: complete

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

- `analysis/e1.py` and generated plot(s) in `plots/`:
  - A `cwnd(t)` time-series plot (packets vs. elapsed seconds) using a representative trial per algorithm (optionally with `t2`–`t5` overlaid faintly) so out-of-phase loss events and ProbeRTT dips are not smeared out by pointwise averaging.
  - A 5-trial summary (`mean ± std` with error bars) of phase-independent metrics across all five trials (e.g., steady-state throughput `x`, mean/peak `cwnd`, observed drop factor `β`, and BBR ProbeRTT interval).
- Compare Reno with the AIMD sawtooth; compare CUBIC with `W(t) = C_c(t − K)^3 + W_max`, using `C_c = 0.4`, `β = 0.7`, and `K = ∛(W_max(1 − β)/C_c)`; identify BBR's ProbeBW cycling and periodic ProbeRTT dip.
- Replace the E1 TODO in `README.md` with the plots, method, observed results, and explanations for significant trends or deviations from the models.

## Acceptance criteria

- [x] All 15 expected trials have valid raw sampler and iperf3 files under `data/e1/`.
- [x] The analysis uses sampler timestamps relative to the first timestamp and the data socket selected by the existing parser.
- [x] Plot axes include units, the three algorithms are identifiable, representative `cwnd(t)` shapes are clearly visible alongside model comparisons, and multi-trial summary metrics show five-trial error bars (`mean ± std`).
- [x] The report describes observed behavior and explains deviations by identifying an assumption or emulation artifact; it does not conclude only that a model is wrong.
