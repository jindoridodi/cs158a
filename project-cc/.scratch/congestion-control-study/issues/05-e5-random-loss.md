# E5: Random non-congestion loss and the Mathis model

State: complete

## Goal

Measure how random packet loss affects Reno, CUBIC, and BBR throughput, and compare loss-based results with the Mathis model.

## Experiment

- Use `--buf 1` and loss settings `--loss 0.01`, `0.1`, `0.5`, `1`, and `2` (percent), corresponding to probabilities `p = 0.0001`, `0.001`, `0.005`, `0.01`, and `0.02`.
- Apply loss only to data packets in the s1-to-s2 direction, as configured by the topology.
- Run a single flow for each of Reno, CUBIC, and BBR at every loss setting.
- Collect five 60-second trials per configuration and retain raw files in `data/e5/`.

The runner supports this sweep:

```bash
sudo python3 run_experiments.py --exp e5 --trials 5
```

## Analysis

- Plot steady-state throughput against p on log-log axes.
- For the Mathis curve, use `x ≈ (MSS / RTT) × √(3 / (2p))`, with MSS in bytes from the trial's `ss` samples and measured mean RTT converted from milliseconds to seconds. Convert predicted bytes/s to Mbps, then cap it at bottleneck capacity C.
- Compare Reno most closely with Mathis, since the model describes Reno; also compare how CUBIC and BBR respond as loss increases.
- Preserve the five-trial results for uncertainty reporting.

## Deliverables

- `analysis/e5.py` and a plot in `plots/` showing measured throughput and the capped Mathis prediction, with five-trial error bars.
- Replace the E5 TODO in `README.md` with the method, plot, results, and explanations for significant trends or deviations.

## Acceptance criteria

- [x] All 75 expected trials have valid raw sampler and iperf3 files under `data/e5/`.
- [x] The analysis converts loss percent to probability, uses measured MSS and RTT, and caps the model at C.
- [x] The plot uses log-log axes, labels axes with units, and shows multi-trial error bars.
- [x] The report compares Reno with Mathis most directly and explains why results differ, including link-capacity limitation at the smallest loss probability where relevant.

## Comments

Completed on 2026-12-05. All 75 expected trial pairs are present under
`data/e5/` and parse successfully with `utils/parser.py`. Added
`analysis/e5.py`, generated `plots/e5_throughput.png`, and replaced the E5
README TODO with the method, five-trial results, Mathis comparison, and
interpretation. The measured Reno throughput tracks the capped Mathis model
closely for `p >= 0.001`; BBR remains near bottleneck goodput as random loss
increases.
