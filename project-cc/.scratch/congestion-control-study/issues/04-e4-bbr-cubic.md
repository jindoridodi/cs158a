# E4: BBR versus CUBIC across buffer sizes

Status: complete

## Goal

Measure how BBR and CUBIC divide bottleneck throughput as the buffer grows.

## Experiment

- Run BBR on snd0 against CUBIC on snd1 with `--buf 0.1`, `--buf 1`, and `--buf 4`.
- Use five 60-second paired trials for each buffer setting.
- Retain both flows' raw sampler and iperf3 JSON files in `data/e4/`, using `_snd0` and `_snd1` suffixes.

The runner supports this sweep:

```bash
sudo python3 run_experiments.py --exp e4 --trials 5
```

## Analysis

- For each trial, calculate each flow's throughput share `xᵢ/(x₀ + x₁)` and the two-flow Jain fairness index.
- Compare the results across buffer sizes. Investigate the handout's expectation that BBR can dominate with shallow buffers and CUBIC can win with deeper buffers; report what the measurements show.
- Preserve the five-trial results for uncertainty reporting.

## Deliverables

- `analysis/e4.py` and plots in `plots/` showing per-flow throughput share and Jain's index across buffer sizes, with five-trial error bars.
- Replace the E4 TODO in `README.md` with the method, plots, results, and explanations for significant trends or deviations.

## Acceptance criteria

- [x] All 15 expected paired trials (30 flow outputs and 30 sampler files) are present and valid under `data/e4/`.
- [x] snd0 uses BBR and snd1 uses CUBIC in each trial.
- [x] Shares and fairness are calculated from the same trial's steady-state throughputs.
- [x] Plot axes include units; five-trial summaries show error bars.
- [x] The report explains the observed buffer-dependent behavior and any deviation from expectations.
