| Metric (steady state, t ≥ 5 s) | Reno | CUBIC | BBR | Model |
|---|---|---|---|---|
| Throughput x (Mbps) | 47.3 ± 0.6 | 47.6 ± 0.1 | 46.7 ± 0.1 | ≤ 47.8 |
| Retransmits, whole 60 s run | 281 ± 73 | 159 ± 77 | 217 ± 3 | – |
| … of which in the first 5 s (slow start / STARTUP) | 183 ± 27 | 20 ± 21 | 215 ± 1 | – |
| … of which in steady state | 98 ± 49 | 139 ± 74 | 2 ± 4 | – |
| Loss events per minute | 23.8 ± 1.0 | 19.6 ± 0.9 | n/a | – |
| Median cwnd at loss (pkts) | 166 ± 0 | 166 ± 0 | n/a | BDP + B = 166 |
| Losses at BDP + B (within 5 pkts, %) | 85 ± 19 | 80 ± 11 | n/a | 100 |
| cwnd after / before loss | 0.50 ± 0.00 | 0.70 ± 0.01 | n/a | Reno 0.5, CUBIC 0.7 |
| Median sawtooth period (s) | 2.57 ± 0.07 | 3.44 ± 0.00 | n/a | Reno 2.47, CUBIC 3.31 (cubic only 5.00) |
| Mean cwnd (pkts) | 127 ± 3 | 143 ± 3 | 186 ± 1 | – |
| Mean smoothed RTT (ms) | 30.6 ± 0.5 | 34.4 ± 0.6 | 24.4 ± 0.4 | 20 … 40 |
| Samples with RTT > RTT_min + B/C + 1 ms (%) | 0.3 ± 0.5 | 0.2 ± 0.2 | 0.1 ± 0.2 | 0 (physically impossible) |
| ProbeRTT interval (s) | – | – | 10.3 ± 0.0 | BBR ≈ 10 |
| ss sample spacing (ms) | 23.7 ± 0.9 | 24.5 ± 0.2 | 23.5 ± 0.7 | 10–20 |

Mean ± std over trials (n = 5/5/5). A loss event is a cwnd drop of ≥ 15 % within 0.3 s.

Kernel CPU load per core (%sys + %irq + %soft, 5 s mpstat samples over the run): mean 7.7 %, p99 15.2 %, max 19.5 %. No core came near saturation.

| BBR pacing_gain | share of steady-state samples | ProbeBW design |
|---|---|---|
| 0.75 | 12.2 % | 1/8 = 12.5 % |
| 1 | 74.6 % | 6/8 = 75 % |
| 1.25 | 13.2 % | 1/8 = 12.5 % |
