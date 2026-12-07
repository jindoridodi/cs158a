# TCP Congestion Control Study: Reno vs CUBIC vs BBR

We used Mininet to compare how Reno, CUBIC, and BBR use and share a
bottleneck link. Across six experiments, we measured throughput, delay,
and fairness and compared the results against the models from lecture.

## Environment

We ran the experiments in an Ubuntu VM on an Apple M5 Mac.

| | Setup |
|---|---|
| Host | Apple M5, 32 GB RAM, macOS 27.0 |
| VM | Multipass 1.17.2, Ubuntu 26.04.1 LTS, 2 vCPUs, 4 GB allocated RAM, 10 GB disk |
| Software | Linux 7.0.0-44-generic (E2 was collected on 7.0.0-43-generic), Python 3.14.4, Mininet 2.3.0, iperf3 3.20, Open vSwitch 3.7.1 |

We ran one low-priority busy loop per vCPU during data collection. Raw trial data is in `data/e1/` through `data/e6/`, and figures are in `plots/`.

### Running the experiments

Create the VM on the Mac and share the project folder into it:

```bash
multipass launch --name cc --cpus 2 --memory 4G --disk 10G
multipass mount . cc:/home/ubuntu/project-cc
multipass shell cc
```

Inside the VM, install the tools and load BBR:

```bash
sudo apt update && sudo apt install mininet openvswitch-switch iperf3 ethtool sysstat python3-matplotlib python3-numpy
sudo modprobe tcp_bbr
sysctl net.ipv4.tcp_available_congestion_control   # should list reno cubic bbr
```

On Apple Silicon, leave the busy loops running in a second VM shell
during every run:

```bash
for i in $(seq $(nproc)); do chrt -i 0 sh -c 'while :; do :; done' & done
```

Run every command from `~/project-cc`. Each experiment section below
gives its run and analysis commands. If a run crashes, clean up with
`sudo mn -c && sudo pkill iperf3`.

## Validation

Before the experiments, we checked the default topology: a 50 Mbps
bottleneck, 10 ms access-link delay (20 ms minimum RTT), and a one-BDP
buffer of 83 packets.

- Run the checks in the Linux VM with
  `sudo python3 run_experiments.py --exp validation`.

[Raw output](data/validation/)

| Check | Expected | Measured |
|---|---|---|
| `tc qdisc show dev s1-eth1` | htb rate limit with netem `limit 83` | netem `limit 83` under htb |
| `ping -c 10`, first reply excluded | about 20 ms, nearly constant | 20.00 / 20.06 / 20.10 ms (min / avg / max) |
| 30 s `iperf3 -C cubic`, receiver | about 47–48 Mbps | 47.7 Mbps |

**Buffer.** The netem queue holds at most 83 packets, matching one
BDP. The delay is on the access links, so packets in flight on those
links do not take up space in the bottleneck queue.

**Minimum RTT.** After the first ping, every reply was within 0.1 ms of
20 ms. The first reply took 40.2 ms because it also waited for ARP. We
use 20.0 ms as the minimum RTT when estimating queueing delay.

**Throughput.** The 50 Mbps limit counts whole Ethernet frames. Each
1514-byte frame carries 1448 bytes of TCP payload, after the Ethernet,
IP, and TCP headers and the TCP timestamp option. The highest possible
payload rate is therefore 50 × 1448 / 1514 ≈ 47.8 Mbps, and we measured
47.7 Mbps.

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

## E5. Random packet loss

How does random packet loss affect Reno, CUBIC, and BBR throughput?
How closely does Reno follow the Mathis model?

### Setup

We ran one flow over a 50 Mbps link with a one-BDP buffer. The testbed
randomly dropped forward data packets at rates of 0.01%, 0.1%, 0.5%,
1%, and 2%. Each algorithm ran five 60-second trials per loss setting.

We averaged iperf3 throughput after the first five seconds. For each
trial, we took the TCP payload size (MSS) and smoothed RTT from `ss`.

- Run the experiment in the Linux VM with
  `sudo python3 run_experiments.py --exp e5 --trials 5`.
- Generate the plot and print the results from the saved data with
  `python3 -m analysis.e5`.

[Raw trials](data/e5/)

### Expected behavior

Reno and CUBIC cut their congestion windows after loss, so we expected
their throughput to fall as drops became more frequent. We expected
BBR to be less sensitive because it paces using an estimated delivery rate.

For Reno, the Mathis model predicts:

```text
Throughput ≈ (MSS / RTT) × sqrt(3 / (2p))
```

Here, `p` is the loss probability as a fraction. We used MSS in bytes and
RTT in seconds, converted the result to Mbps, and capped it at 50 Mbps.

### Results

![Throughput versus random loss probability on log–log axes](plots/e5_throughput.png)

Points are means across five trials. Error bars show one sample standard
deviation.

**Reno.** From 0.1% to 2% loss, Reno stayed within about 3% of the Mathis
prediction. More frequent loss left less time for its window to grow
between cuts. At 0.01% loss, the prediction hit the 50 Mbps cap, while
Reno averaged 45.15 Mbps. The cap is the link rate, which includes
headers. The measured rate counts TCP payload, and Reno's window
still fluctuates as it responds to drops.

**CUBIC.** Throughput fell from 47.20 to 3.84 Mbps as loss increased,
consistent with CUBIC backing off after drops. It led Reno at the lowest
loss setting and fell below it at the other four. The Mathis curve is
a prediction for Reno.

**BBR.** Throughput stayed near 46–47 Mbps, as expected from its
estimated-rate pacing. Retransmissions rose from about 240 to 5,000
per trial between the lowest and highest loss settings. Throughput
stayed high even as BBR had to resend more data.

## E6. Sharing a bottleneck with Reno

How evenly do one, two, or four Reno flows share a single bottleneck
when their paths have the same minimum RTT?

### Setup

We ran five 60-second trials at each flow count on a shared 50 Mbps
link with a one-BDP buffer and no injected loss. The one-flow case
used one sender–receiver pair. The two-flow case used both pairs.
The four-flow case ran two connections per pair on ports 5201 and 5202.

We averaged each flow's iperf3 intervals starting at five seconds.
For each trial, we added the rates for total throughput, divided
by the flow count for mean per-flow throughput, and used the
individual rates to calculate Jain's fairness index.

- Run the experiment in the Linux VM with `sudo python3 run_e6.py`.
- Generate the plots and print the results from the saved data with
  `MPLBACKEND=Agg python3 -m analysis.e6`.

[Raw trials](data/e6/)

### Expected behavior

We expected one Reno flow to use nearly all the available payload
capacity. With more flows, we expected about the same total throughput,
an average share that falls as `1/n`, and a Jain index close to 1 because
the flows use the same algorithm and have the same minimum RTT.

### Results

![Total throughput by flow count](plots/e6_total_throughput.png)

![Mean per-flow throughput by flow count](plots/e6_per_flow_throughput.png)

![Jain's fairness by flow count](plots/e6_fairness.png)

| Reno flows | Total (Mbps) | Mean per flow (Mbps) | Jain's fairness |
|---:|---:|---:|---:|
| 1 | 46.90 ± 1.02 | 46.90 ± 1.02 | 1.0000 ± 0.0000 |
| 2 | 47.15 ± 0.36 | 23.57 ± 0.18 | 0.9983 ± 0.0024 |
| 4 | 47.08 ± 0.60 | 11.77 ± 0.15 | 0.9980 ± 0.0010 |

Values are means ± sample standard deviation across five trials.

Total throughput stayed near 47 Mbps, close to the 47.7 Mbps of
payload throughput measured during validation. The 50 Mbps reference
line shows the configured link rate, which includes protocol overhead.

With about the same total throughput in each case, doubling the flow
count roughly halved the average rate per flow. Jain's index was about
0.998 with two and four flows, confirming that their average shares
were close to equal. That agrees with the hypothesis for Reno flows
with the same minimum RTT. The fairness scores use one average rate
per flow and can hide short periods of uneven sharing.
