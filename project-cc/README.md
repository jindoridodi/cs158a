# TCP Congestion Control Study: Reno vs CUBIC vs BBR

We measure how Reno, CUBIC and BBR behave on an emulated dumbbell network in Mininet, then compare the measurements against the models from lecture.

## Environment

We ran the experiments in an Ubuntu VM on an Apple M5 Mac.

| | Setup |
|---|---|
| Host | Apple M5, 32 GB RAM, macOS 27.0 |
| VM | Multipass 1.17.2, Ubuntu 26.04.1 LTS, 2 vCPUs, 4 GB allocated RAM, 10 GB disk |
| Software | Linux 7.0.0-44-generic, Python 3.14.4, Mininet 2.3.0, iperf3 3.20, Open vSwitch 3.7.1 |

We ran one low-priority busy loop per vCPU during data collection. Raw trial data is in `data/e1/` through `data/e6/`, and figures are in `plots/`.

## E1. Single-flow congestion control

How does the congestion window change when Reno, CUBIC, or BBR has the
bottleneck to itself?

### Setup

We ran one flow over a 50 Mbps link with a 20 ms minimum RTT and a
one-BDP buffer (83 packets). Each algorithm ran five 60-second trials.
We used `ss` to record the congestion window (`cwnd`) and iperf3 to
measure throughput.

- Run the experiment in the Linux VM with
  `sudo python3 run_experiments.py --exp e1 --trials 5`.
- Generate the plots and summary from the saved data with
  `python3 -m analysis.e1`.

[Raw trials](data/e1/) · [Full results](plots/e1_summary.md)

### Expected behavior

Reno should add about one packet to its window per RTT and halve the
window after a loss. CUBIC should keep about 70% of its window after a
loss. We compare its growth with the cubic curve alone and with the
TCP-friendly adjustment used by Linux. BBR should vary its pacing
during ProbeBW and briefly reduce its window during ProbeRTT.

### Results

![Congestion window over the full 60-second trial](plots/e1_cwnd.png)

![Close-ups of congestion windows and model curves](plots/e1_cwnd_zoom.png)

| Algorithm | Throughput (Mbps) | Mean TCP RTT (ms) |
|---|---:|---:|
| Reno | 47.3 ± 0.6 | 30.6 ± 0.5 |
| CUBIC | 47.6 ± 0.1 | 34.4 ± 0.6 |
| BBR | 46.7 ± 0.1 | 24.4 ± 0.4 |

Values are steady-state means ± sample standard deviation across five trials.

**Reno.** The window usually climbed to about 166 packets, the BDP plus
the buffer, then halved to about 83. That left enough data in flight to
keep the link busy. The sawtooth lasted 2.57 s versus 2.47 s in the model.
TCP's baseline RTT was slightly above 20 ms, so Reno had fewer round
trips per second in which to grow its window.

**CUBIC.** The window fell to about 70% of its peak after loss, as
expected. It backed off less than Reno and left more data waiting in
the queue, which helps explain the higher RTT. Its 3.44 s cycle was
much closer to the model with TCP-friendly growth (3.31 s) than to
the cubic curve alone (5.00 s). One close-up shows a second window
drop during recovery, an event the single-drop model does not capture.

**BBR.** BBR paced its sending and had the lowest mean RTT. Its sampled
pacing gains were close to the expected ProbeBW proportions. The roughly
24 ms sampling interval was too long to resolve individual phases.
ProbeRTT reduced the window to four packets about every 10.3 s, as
expected. Accounting for those brief dips gives a throughput estimate
of 46.8 Mbps, close to the measured 46.7 Mbps.

**Timing artifacts.** Some Reno and CUBIC window drops occurred below
the predicted 166-packet threshold. The saved trace from one Reno trial
shows RTT spikes to 45–58 ms, above the roughly 40 ms expected with a
full queue. A VM scheduling pause could delay packet release and then
send a burst into the queue, explaining both the extra delay and the
early drops. The trace does not establish that a pause occurred.

## E2. Vary B / BDP

E2 collected five 60-second trials for each buffer and algorithm (45 trials in
total) using `--bw 50 --delay 10ms --loss 0`. Queueing delay is the mean of
the steady-state `ss` RTT samples from 5 to 59.5 seconds minus the measured
validation `RTT_min = 20.0 ms`. Link utilization is each trial's steady-state
iperf3 throughput divided by the configured bottleneck capacity, `C = 50
Mbps`. Values are mean ± sample standard deviation across five trials.

The predicted peak queueing delay is `B/C = buffer × RTT_min`: 2, 20, and
80 ms for buffers of 0.1, 1, and 4 BDP. These are full-queue peak estimates;
the measured values below average RTT over the queue's operating cycle and
are not expected to equal the peak.

| Buffer (BDP) | Algorithm | Mean queueing delay (ms) | Link utilization (%) | Predicted peak (ms) |
|---:|---|---:|---:|---:|
| 0.1 | Reno | 0.74 ± 0.17 | 50.5 ± 5.0 | 2 |
| 0.1 | CUBIC | 0.50 ± 0.02 | 65.4 ± 2.8 | 2 |
| 0.1 | BBR | 0.87 ± 0.05 | 92.0 ± 0.4 | 2 |
| 1 | Reno | 10.42 ± 0.33 | 94.4 ± 0.5 | 20 |
| 1 | CUBIC | 13.36 ± 0.82 | 94.9 ± 0.2 | 20 |
| 1 | BBR | 11.32 ± 1.81 | 90.4 ± 1.1 | 20 |
| 4 | Reno | 56.82 ± 3.34 | 88.3 ± 10.5 | 80 |
| 4 | CUBIC | 64.69 ± 2.36 | 88.5 ± 4.0 | 80 |
| 4 | BBR | 15.17 ± 3.41 | 88.0 ± 0.6 | 80 |

With a 0.1-BDP queue, Reno and CUBIC use only about half to two-thirds of
the link, while BBR reaches 92% utilization with similarly low average delay.
At 1 BDP, Reno and CUBIC utilization rises to about 94–95%, with 10–13 ms
mean queueing delay. Raising the buffer to 4 BDP does not improve utilization:
all three algorithms average about 88%, while Reno and CUBIC queueing delay
rises to 57–65 ms. BBR's mean queueing delay stays near 15 ms. Reno's 4-BDP
utilization varies more across trials (10.5 percentage points SD); one trial
measured 34.76 Mbps while the other four were between 45.64 and 47.02 Mbps.
The peak estimate therefore describes the delay if the queue fills, not the
average delay or a guarantee of higher throughput. These results show the
buffer trade-off directly: a very shallow queue keeps delay down but can
underutilize loss-based flows, while a much deeper queue adds delay without
increasing measured link use.

![E2 queueing delay and link utilization by buffer size, with five-trial standard-deviation error bars](plots/e2_buffer_delay_utilization.png)

The runner command used to collect the five-trial sweep in the Linux VM is:

```bash
sudo python3 run_experiments.py --exp e2 --trials 5
```

Raw sampler and iperf3 files are in [`data/e2/`](data/e2/), with the VM CPU
log in `data/e2/cpu_mpstat.txt`. Kernel CPU load per core (`%sys + %irq +
%soft`) averaged 9.9%, reached a 19.6% p99, and peaked at 28.1%; no core came
near saturation. Regenerate the table and plot from the project root with:

```bash
python3 -m analysis.e2
```

## E3. Two flows, same algorithm, different RTTs

Five 60-second trials were collected for each same-algorithm pair with `--delay 10ms --delay1 40ms --buf 1`. The runner launched both flows together. Throughput is the mean of iperf3 intervals starting at or after 5 seconds. RTT is the mean `ss` RTT over each trial. Values below are mean ± sample standard deviation across five trials.

| Algorithm | Mean RTT snd0 (ms) | Mean RTT snd1 (ms) | Throughput snd0 / snd1 (Mbps) | RTT ratio RTT₁/RTT₀ | Throughput ratio x₀/x₁ | Final-window Jain index |
|---|---:|---:|---:|---:|---:|---:|
| Reno | 29.72 ± 0.32 | 90.24 ± 0.40 | 37.62 ± 1.14 / 8.53 ± 1.38 | 3.037 ± 0.029 | 4.532 ± 0.928 | 0.756 ± 0.096 |
| CUBIC | 31.83 ± 0.83 | 92.47 ± 0.51 | 37.00 ± 2.01 / 9.37 ± 2.01 | 2.906 ± 0.061 | 4.152 ± 1.233 | 0.704 ± 0.024 |
| BBR | 39.27 ± 0.33 | 100.28 ± 1.28 | 23.36 ± 0.44 / 21.33 ± 1.31 | 2.554 ± 0.016 | 1.098 ± 0.071 | 0.985 ± 0.014 |

RTT ratios are below the configured propagation ratio of 4 because queueing adds delay to both flows. Reno and CUBIC give the 20 ms propagation flow about 4.5× and 4.2× the throughput, respectively. Those ratios are above the linear model's measured-RTT prediction, but much closer to it than to the squared prediction (about 9.2 for Reno and 8.4 for CUBIC). The simple model does not capture the loss and congestion-window cycles of these finite drop-tail trials. BBR's throughput is nearly even despite its measured RTT ratio of 2.55; its final five-second Jain index is 0.985. BBR also averaged about 12,589 and 11,226 retransmissions on snd0 and snd1, respectively, so throughput fairness alone does not describe the loss cost.

For the Jain time series, each pair's iperf intervals were aligned by their absolute start timestamps, overlap-weighted into common 0.5-second bins after warm-up, and evaluated over rolling windows of ten bins (5 seconds). Error bars show mean ± sample standard deviation across the five trials.

![E3 throughput ratio against measured RTT ratio, with linear and squared model curves](plots/e3_rtt_throughput_ratio.png)

![E3 Jain fairness over time using sliding five-second windows](plots/e3_jains_fairness.png)

Regenerate the plots from `project-cc/` with:

```bash
sudo python3 run_experiments.py --exp e3 --trials 5
python3 -m analysis.e3
```

## E4. BBR vs CUBIC

Five 60-second paired trials were collected at each buffer size with BBR on snd0 and CUBIC on snd1. Throughput is the mean of iperf3 intervals starting at or after 5 seconds. Shares and Jain's index were calculated per trial from those two steady-state throughputs. Values are mean ± sample standard deviation across five trials.

| Buffer (BDP) | BBR share | CUBIC share | Jain's fairness index |
|---:|---:|---:|---:|
| 0.1 | 0.972 ± 0.003 | 0.028 ± 0.003 | 0.529 ± 0.003 |
| 1 | 0.913 ± 0.007 | 0.087 ± 0.007 | 0.594 ± 0.008 |
| 4 | 0.433 ± 0.054 | 0.567 ± 0.054 | 0.974 ± 0.023 |

BBR took nearly all throughput with shallow and standard buffers. At 4 × BDP, CUBIC's mean share rose to 56.7%, a modest lead, and fairness increased to 0.974. This matches the predicted direction for deep buffers. The measurements show that the buffer setting changes the share under this topology and kernel; E4 measures throughput share and fairness, not queue occupancy, so it does not isolate the queue dynamics causing the shift.

![E4 BBR and CUBIC throughput shares and Jain fairness across bottleneck buffer sizes](plots/e4_buffer_shares_fairness.png)

Regenerate the plot from `project-cc/` with:

```bash
sudo python3 run_experiments.py --exp e4 --trials 5
python3 -m analysis.e4
```

## E5. Random (non-congestion) loss

E5 used the validated topology with `C = 50 Mbps`, `RTT_min ≈ 20 ms`, and
`B = 1 × BDP`. Random loss was applied only to data packets leaving `s1`
toward `s2`. The runner completed five 60-second trials for each of Reno,
CUBIC, and BBR at each loss setting, for 75 trials total. The percentage
passed to `--loss` was converted to probability with `p = loss / 100`.

The analysis takes steady-state throughput from the iperf3 intervals beginning
at 5 seconds. It takes MSS and smoothed RTT from the parsed data-socket
`ss -tin` samples for each trial. The Mathis prediction is

```text
x ≈ (MSS / RTT) × sqrt(3 / (2p))
```

with RTT in seconds, converted to Mbps and capped at the 50 Mbps bottleneck
capacity. The figure shows five-trial standard-deviation error bars:

![E5 throughput under random packet loss](plots/e5_throughput.png)

| Loss (%) | p | Reno (Mbps) | CUBIC (Mbps) | BBR (Mbps) | Mathis (Mbps) |
|---:|---:|---:|---:|---:|---:|
| 0.01 | 0.0001 | 45.15 ± 0.48 | 47.20 ± 0.22 | 46.83 ± 0.07 | 50.00 |
| 0.1 | 0.001 | 22.09 ± 0.69 | 20.30 ± 1.92 | 46.99 ± 0.14 | 21.92 |
| 0.5 | 0.005 | 9.93 ± 0.41 | 8.73 ± 0.37 | 46.83 ± 0.06 | 9.65 |
| 1 | 0.01 | 6.59 ± 0.30 | 5.92 ± 0.14 | 46.61 ± 0.05 | 6.69 |
| 2 | 0.02 | 4.48 ± 0.13 | 3.84 ± 0.08 | 46.13 ± 0.16 | 4.61 |

Reno agrees closely with Mathis once random loss, rather than link capacity,
limits the flow: the measured Reno values at `p = 0.001` through `0.02` are
within about 3% of the prediction. At `p = 0.0001`, Mathis is above the link
capacity, so the capped prediction is 50 Mbps while Reno remains below it due
to congestion-window dynamics and the finite loss sample. CUBIC follows the
same sharp loss-sensitive trend and is slightly below Reno at every tested
loss rate. BBR is comparatively insensitive to random loss and remains near
the bottleneck goodput, although its retransmission count increases markedly
at the higher loss rates. This difference is consistent with Reno and CUBIC
treating loss as a congestion signal, while BBR primarily estimates delivery
rate and propagation RTT.

Regenerate the E5 analysis and plot from the project root with:

```bash
sudo python3 run_experiments.py --exp e5 --trials 5
python3 -m analysis.e5
```

## E6. Our own experiment

### Design

E6 tests how identical Reno flows share one bottleneck as the flow count
increases. The hypothesis is that total throughput will approach the
bottleneck goodput, average per-flow throughput will decrease roughly as
`1/n`, and Jain's fairness index will remain close to 1 because all flows have
the same RTT and congestion-control algorithm.

The network settings are fixed at `--bw 50 --delay 10ms --buf 1 --loss 0`,
with `--delay1` unset so both existing sender paths have the same RTT. The
experiment uses the existing host pairs and does not change the topology:

| Flow count | Flows |
|---:|---|
| 1 | `snd0 → rcv0` |
| 2 | `snd0 → rcv0`, `snd1 → rcv1` |
| 4 | two clients from `snd0 → rcv0` and two from `snd1 → rcv1` |

Run five 60-second trials for each flow count. Give every client a distinct
JSON logfile under `data/e6/`, using names such as
`e6_n4_reno_t1_f1.json`. Each JSON file contributes the mean of its iperf3
interval throughputs beginning at 5 seconds. For each trial, calculate total
throughput, mean per-flow throughput, and Jain's fairness index.

Run the automated collection in the Linux VM with:

```bash
sudo python3 run_e6.py
```

### Results

The 15 trial groups produced 35 flow JSON files, all of which parsed
successfully. Each value below is the mean ± sample standard deviation across
five trials. The configured bottleneck was 50 Mbps; the validation run measured
about 47.7 Mbps of receiver goodput because of protocol overhead.

| Simultaneous Reno flows | Mean per-flow throughput (Mbps) | Total throughput (Mbps) | Jain's fairness index |
|---:|---:|---:|---:|
| 1 | 46.90 ± 1.02 | 46.90 ± 1.02 | 1.0000 ± 0.0000 |
| 2 | 23.57 ± 0.18 | 47.15 ± 0.36 | 0.9983 ± 0.0024 |
| 4 | 11.77 ± 0.15 | 47.08 ± 0.60 | 0.9980 ± 0.0010 |

![E6 total throughput by flow count](plots/e6_total_throughput.png)

![E6 mean per-flow throughput by flow count](plots/e6_per_flow_throughput.png)

![E6 Jain fairness by flow count](plots/e6_fairness.png)

The measurements support the hypothesis. Total throughput is effectively
unchanged as the number of flows rises from one to four, indicating that one
Reno flow already fills nearly all available goodput in this configuration.
Mean per-flow throughput falls from 46.90 Mbps to 23.57 Mbps and 11.77 Mbps,
close to equal divisions of the measured aggregate throughput. Jain's index
stays above 0.998 for the multi-flow cases, consistent with very even sharing
among equal-RTT Reno flows. These are steady-state averages; they do not show
short-term convergence or fairness fluctuations within a trial.

To regenerate the summary and figures from the project root, run:

```bash
MPLBACKEND=Agg python3 -m analysis.e6
```

This will generate total-throughput, per-flow-throughput, and fairness plots
under `plots/`, each with labeled axes and five-trial error bars.
