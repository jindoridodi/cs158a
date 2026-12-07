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

## E2. Buffer size, delay, and utilization

How does buffer size affect queueing delay and link utilization for a
single Reno, CUBIC, or BBR flow?

### Setup

We tested buffers of 0.1, 1, and 4 BDP on a 50 Mbps link, with five
60-second trials per algorithm and buffer size. We estimated mean
queueing delay by subtracting the validated 20.0 ms minimum RTT from
the mean steady-state TCP RTT. We calculated utilization by dividing
steady-state iperf3 throughput by 50 Mbps.

- Run the experiment in the Linux VM with
  `sudo python3 run_experiments.py --exp e2 --trials 5`.
- Generate the plot and print the results table from the saved data with
  `python3 -m analysis.e2`.

[Raw trials and CPU log](data/e2/)

### Expected behavior

A full buffer takes about 2, 20, or 80 ms to drain at the three sizes.
These are peak delay estimates. The measured mean depends on how full
the queue stays during a trial. A shallow buffer can leave Reno and CUBIC
with too little data in flight after a loss to keep the link busy.
BBR's pacing should keep its mean queue shorter than theirs in a deep buffer.

### Results

![Queueing delay and link utilization by buffer size](plots/e2_buffer_delay_utilization.png)

Points are means across five trials. Error bars show one sample standard
deviation.

**Shallow buffer.** Mean queueing delay stayed below 1 ms for all three
algorithms. Reno and CUBIC used 51% and 65% of the link. A shallow queue
can overflow before either flow has built up enough of a window to keep
the link busy after backing off. BBR, which paces using a bandwidth
estimate, reached 92%.

**One BDP.** Reno and CUBIC reached 94–95% utilization, with mean queueing
delays of 10–13 ms. The extra buffer let them keep more data in flight
through a loss and recover without leaving as much link capacity idle.

**Deep buffer.** Mean queueing delay rose to 57 ms for Reno and 65 ms for
CUBIC as the larger queue let more packets wait. BBR averaged 15 ms,
consistent with pacing that kept the queue shorter. All three averaged
about 88% utilization. Reno and CUBIC were already near the payload
limit at one BDP, leaving little room for a deeper queue to help.
Reno’s utilization also varied more across trials at this buffer size,
as shown by its wider error bar.

## E3. RTT and throughput sharing

Does a shorter RTT give a TCP flow more bandwidth when both flows use
the same congestion-control algorithm?

### Setup

We started two flows together on a shared 50 Mbps link with a one-BDP
buffer. One flow had a 20 ms minimum RTT and the other had an 80 ms
minimum RTT. We ran five 60-second trials each for Reno, CUBIC, and BBR.

We used mean TCP RTT from `ss` and mean iperf3 throughput after the first
five seconds. For the fairness plot, we aligned the two throughput
reports by their start timestamps and computed Jain's index over rolling
five-second windows.

- Run the experiment in the Linux VM with
  `sudo python3 run_experiments.py --exp e3 --trials 5`.
- Generate the plots from the saved data with `python3 -m analysis.e3`.

[Raw trials](data/e3/)

### Expected behavior

A shorter RTT returns ACKs sooner and can give a flow an advantage.
If the longer measured RTT is three times the shorter one, the linear
model predicts a 3:1 throughput advantage for the shorter path. The
squared model predicts 9:1.

### Results

![Throughput ratio versus measured RTT ratio, with both model predictions](plots/e3_rtt_throughput_ratio.png)

![Jain's fairness over time in rolling five-second windows](plots/e3_jains_fairness.png)

| Algorithm | RTT ratio (long / short) | Throughput ratio (short / long) | Final-window Jain index |
|---|---:|---:|---:|
| Reno | 3.04 ± 0.03 | 4.53 ± 0.93 | 0.756 ± 0.096 |
| CUBIC | 2.91 ± 0.06 | 4.15 ± 1.23 | 0.704 ± 0.024 |
| BBR | 2.55 ± 0.02 | 1.10 ± 0.07 | 0.985 ± 0.014 |

Values are means ± sample standard deviation across five trials.

**Reno and CUBIC.** The shorter path got more throughput, as expected.
Queueing added delay to both paths, so the measured RTT ratios fell
below the empty-queue ratio of four. The throughput ratios were closer
to the linear predictions of about 3.0 and 2.9 than to the squared
predictions of about 9.2 and 8.4. Both reference curves use RTT alone.
Window growth and loss recovery also affect how much each flow can send,
so the RTT ratios explain the direction of the split better than its size.

**BBR.** The flows split throughput nearly evenly even though the longer
path had about 2.55 times the measured RTT. This fits BBR's use of
estimated delivery rate to pace traffic. The split still came with
roughly 11,000–13,000 retransmissions per flow over a trial.

## E4. BBR versus CUBIC

How does buffer size affect the way BBR and CUBIC share a bottleneck?

### Setup

We ran BBR on `snd0` and CUBIC on `snd1` at the same time. Both flows
had the same minimum RTT and shared a 50 Mbps link. We ran five
60-second trials at each buffer size: 0.1, 1, and 4 BDP.

For each trial, we averaged each flow's iperf3 throughput after the
first five seconds. We divided each rate by the combined throughput
to get its share and calculated Jain's fairness from the two rates.

- Run the experiment in the Linux VM with
  `sudo python3 run_experiments.py --exp e4 --trials 5`.
- Generate the plot and print the results from the saved data with
  `python3 -m analysis.e4`.

[Raw trials](data/e4/)

### Expected behavior

We expected BBR to take a larger share with a shallow buffer. A small
queue can overflow during bursts, and CUBIC cuts its window in response
to loss. A deeper buffer gives CUBIC more room to grow before the queue
overflows, so we expected its share to rise.

### Results

![Throughput shares and Jain's fairness by buffer size](plots/e4_buffer_shares_fairness.png)

| Buffer (BDP) | BBR share | CUBIC share | Jain's fairness |
|---:|---:|---:|---:|
| 0.1 | 97.2% | 2.8% | 0.529 |
| 1 | 91.3% | 8.7% | 0.594 |
| 4 | 43.3% | 56.7% | 0.974 |

The table shows means across five trials. Plot error bars show one
sample standard deviation.

BBR took most of the throughput at 0.1 and 1 BDP. At 4 BDP, CUBIC
pulled slightly ahead, and the split was much closer to even. That
matches the expected direction. A deeper queue can absorb bursts that
would overflow a shallow queue, giving CUBIC more room to keep data
in flight before a loss forces it to back off. The throughput results
show the shift in shares. The analysis leaves open how much queueing
and which loss events drove it.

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
