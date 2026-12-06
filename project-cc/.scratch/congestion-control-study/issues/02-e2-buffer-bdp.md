# E2: Buffer size, queueing delay, and utilization

State: complete

## Goal

Measure how bottleneck buffer size changes queueing delay and link utilization for Reno, CUBIC, and BBR.

## Experiment

- Sweep `--buf 0.1`, `--buf 1`, and `--buf 4` for each of Reno, CUBIC, and BBR.
- Use five 60-second trials per algorithm and buffer setting.
- Use the measured validation `RTT_min` (20.0 ms in the current environment), not a re-derived configured value.
- Retain raw files in `data/e2/` with the existing naming convention.

The runner supports this sweep:

```bash
sudo python3 run_experiments.py --exp e2 --trials 5
```

## Analysis

- Compute measured queueing delay as each `ss` sample's RTT minus validation `RTT_min`.
- Compute the predicted peak queueing delay as `buf × RTT_min` (equivalent to B/C).
- Compute per-trial link utilization as steady-state throughput x divided by bottleneck capacity C (`--bw`, default 50 Mbps).
- Compare delay and utilization across buffers and algorithms; the expected trade-off is that loss-based algorithms can fill the queue while BBR keeps it relatively small, and shallow buffers can leave loss-based flows underutilizing the link.

## Deliverables

- `analysis/e2.py` and plots in `plots/` for queueing delay versus the predicted peak and utilization versus buffer size, with five-trial error bars.
- Replace the E2 TODO in `README.md` with the method, plots, observations, and explanations for significant trends or deviations.

## Acceptance criteria

- [x] All 45 expected trials have valid raw sampler and iperf3 files under `data/e2/`.
- [x] The analysis uses `RTT_min` from validation, parser steady-state throughput, and the actual `--bw` value.
- [x] Plot axes include units; multi-trial summaries show error bars.
- [x] The report distinguishes predicted peak delay from the measured delay over a loss cycle and explains the utilization/delay trade-off.

## Comments

Completed on 2026-12-05. Collected all 45 five-trial runs in the Linux VM
under the documented Apple Silicon CPU conditions. Added `analysis/e2.py`,
generated `plots/e2_buffer_delay_utilization.png`, and replaced the README
TODO with the method, results, and interpretation. All JSON and sampler
files parsed successfully.
