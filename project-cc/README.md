# TCP Congestion Control Study: Reno vs CUBIC vs BBR

We measure how Reno, CUBIC and BBR behave on an emulated dumbbell network in Mininet, then compare the measurements against the models from lecture.

**Submission URL:** [TCP congestion-control project](https://github.com/jindoridodi/cs158a/tree/congestion-control-integration/project-cc) (publicly reachable).

```
snd0 ─[delay d ]─┐                                         ┌─ rcv0  (10.0.0.101)
(10.0.0.1)       ├─ s1 ──[ bottleneck: C, buffer B ]── s2 ─┤
snd1 ─[delay d1]─┘                                         └─ rcv1  (10.0.0.102)
(10.0.0.2)
```

Defaults: C = 50 Mbps, d = 10 ms (RTT_min = 20 ms), BDP = 125 KB ≈ 83 packets, B = 1 × BDP = 83 packets.

## Environment

| Item | Value |
|---|---|
| Host machine | Apple M5, 32 GB, macOS 27.0 |
| VM | Multipass 1.17.2, Ubuntu 26.04.1 LTS (`multipass launch --name cc --cpus 2 --memory 4G --disk 10G`) |
| VM CPU cores / memory | 2 vCPUs / 3.8 GiB |
| Kernel | 7.0.0-44-generic |
| Mininet / iperf3 / Open vSwitch | 2.3.0 / 3.20 / 3.7.1 |
| Python (VM) | 3.14.4 |
| CPU busy loops (Apple Silicon) | yes, one `chrt -i 0` loop per vCPU during every run |
| Measured RTT_min (Validation ping) | 20.0 ms (min 20.00 / avg 20.06 / max 20.10 ms, first reply excluded) |

This is the environment used for the groundwork tests on 2026-12-05. If a teammate collects data on a different machine, add a row for it and note which experiments it ran. `sudo python3 run_experiments.py --exp validation` saves the VM-side values in `data/validation/env.txt`.

The project folder is shared into the VM with `multipass mount` (`~/project-cc` in the VM is the repo folder on the Mac), so data written by the runner lands directly in the repo.

## Progress Tracker

Last updated: 2026-12-05

**Groundwork**
- [x] Project layout (`data/e1`–`e6`, `analysis/`, `plots/`, `utils/`)
- [x] `dumbbell.py`: template TODOs completed (bottleneck link, access links with delay, BDP→packet buffer conversion)
- [x] `utils/parser.py`: `ss -tin` parser (keeps the data socket, the one with the largest `bytes_acked`) and iperf3 JSON parser (steady-state x skips intervals that start before 5 s)
- [x] `run_experiments.py`: automated runner for Validation and E1–E5 (naming convention, two-flow support, `--resume`, cleanup on Ctrl-C); E6 uses `run_e6.py`
- [x] Checked offline: parser tested on synthetic `ss`/iperf3 output; topology and buffer math tested against stubbed Mininet (B = 83 packets at the defaults)
- [x] Tested in the VM (2026-12-05). Results are in the Validation section.
  - E3/E5 qdiscs: loss only on `s1-eth1`, 40 ms delay on `snd1-eth0`, offloads off, metrics cache off.
  - Short 10 s smoke trials: single-flow (E1, reno and bbr) and two-flow (E4, bbr vs cubic). Both flows start together, files are named correctly, and the parser handles real kernel 7.0 `ss` output (data socket chosen, BBR fields parsed, ~20 ms sample spacing). These test files were deleted.
  - Fixed: the runner crashed on the multipass shared folder (chown not allowed); giving files back to the user is now best-effort.
- [x] Validation run; Environment table filled in

**Experiments**
- [x] E1: single flow, cwnd(t)
- [x] E2: vary B / BDP ∈ {0.1, 1, 4}
- [x] E3: two flows, same algorithm, RTT 20 vs 80 ms
- [x] E4: BBR vs CUBIC across buffer sizes
- [x] E5: random loss vs Mathis model
- [x] E6: same-RTT Reno sharing with 1, 2, and 4 flows (five trials each)
- [ ] E7: extension (optional)

**Analysis**
- [x] `analysis/e1.py`–`e6.py` analyses and plots
- [x] E2 report write-up

## Project Layout

```
project-cc/
├── dumbbell.py           # topology; run it alone for the interactive mininet> CLI, or import it
├── run_experiments.py    # automated trials -> data/<exp>/
├── utils/parser.py       # shared parsers: parse_ss_file, parse_iperf_json, parse_trial_name, list_trials
├── analysis/             # e1.py … e6.py plotting scripts
├── plots/                # generated figures
├── data/validation/      # tc / ping / iperf3 / environment output
├── data/e1 … data/e6/    # raw trial data, one folder per experiment
├── template/             # course starter code (unchanged)
└── mininet-handson/      # course Mininet tutorial (unchanged)
```

### File naming

`<exp>_<setting>_<alg>_t<trial>[_snd0|_snd1]{_ss.txt,.json}`

| Exp | Setting varied | Values | Flows / algorithms |
|---|---|---|---|
| E1 | `b<buf>` | b1 | 1 flow: reno, cubic, bbr |
| E2 | `b<buf>` | b0.1, b1, b4 | 1 flow: reno, cubic, bbr |
| E3 | `d<delay1 ms>` | d40 (`--delay1 40ms`) | 2 flows, same algorithm on both: reno, cubic, bbr |
| E4 | `b<buf>` | b0.1, b1, b4 | 2 flows: snd0 = bbr, snd1 = cubic |
| E5 | `l<loss %>` | l0.01, l0.1, l0.5, l1, l2 (with `--buf 1`) | 1 flow: reno, cubic, bbr |

In two-flow files, `<alg>` is that flow's own algorithm. For example, an E4 trial writes `e4_b1_bbr_t1_snd0.json` and `e4_b1_cubic_t1_snd1.json`. Every configuration has 5 trials (t1–t5).

## How to Run

Unless a block says otherwise, commands run inside the Linux VM, from `~/project-cc`.

**One-time setup**

On the Mac, from inside your clone of `project-cc/`, create the VM and share the folder into it:
```bash
multipass launch --name cc --cpus 2 --memory 4G --disk 10G
multipass mount . cc:/home/ubuntu/project-cc
multipass shell cc                                    # then: cd ~/project-cc
```
Inside the VM:
```bash
sudo apt update && sudo apt install mininet openvswitch-switch iperf3 ethtool python3-matplotlib python3-numpy
sudo modprobe tcp_bbr
sysctl net.ipv4.tcp_available_congestion_control      # must list reno cubic bbr
# Apple Silicon only, in a second VM shell that stays open:
for i in $(seq $(nproc)); do chrt -i 0 sh -c 'while :; do :; done' & done
```

**Validation**
```bash
sudo python3 run_experiments.py --exp validation      # tc, ping, 30 s iperf3; saved in data/validation/
# or by hand:
sudo python3 dumbbell.py --bw 50 --delay 10ms --buf 1
mininet> sh tc qdisc show dev s1-eth1
mininet> snd0 ping -c 10 10.0.0.101
mininet> snd0 iperf3 -c 10.0.0.101 -C cubic -t 30
```

**Experiments** (5 trials × 60 s each by default)

Watch the CPU while experiments run, in a second VM shell: `mpstat -P ALL 5` (from `sudo apt install sysstat`). The Apple Silicon busy loops keep every core at ~100% `%usr` in `top`, so `top` can't show saturation. The useful columns are `%sys` + `%soft`, where netem, htb and the TCP stack run. If those approach 100% on a core, lower `--bw`. To keep a record, run `mpstat -P ALL 5 > data/<exp>/cpu_mpstat.txt` alongside the experiment, as we did for E1 and E2.
```bash
sudo python3 run_experiments.py --exp e1 --trials 5   # 15 trials, ~17 min
sudo python3 run_experiments.py --exp e2 --trials 5   # 45 trials, ~51 min
sudo python3 run_experiments.py --exp e3 --trials 5   # 15 trials, ~17 min
sudo python3 run_experiments.py --exp e4 --trials 5   # 15 trials, ~17 min
sudo python3 run_experiments.py --exp e5 --trials 5   # 75 trials, ~85 min
```
Useful options:
- `--dry-run` lists every trial and file name without running anything (no sudo needed).
- `--resume` skips trials whose files are already complete.
- `--values 0.1 4` and `--algs bbr` run only part of a sweep.
- `--algs bbr:cubic` sets the snd0:snd1 algorithms for a two-flow run.
- `--bw 20` lowers C if the CPU saturates.

If a run crashes: `sudo mn -c && sudo pkill iperf3`.

Things you may see that are harmless:
- `Warning: sch_htb: quantum of class 50001 is big` appears when the network starts. The handout notes this.
- `iperf3 --server --interval 0` in `ps`. This is Ubuntu's own `iperf3.service`, which systemd restarts after `pkill iperf3`. It runs outside the Mininet hosts and does not interfere.
- In the first ~0.1 s of each `_ss.txt` file, only iperf3's control connection exists, so the parser reports its cwnd (10). This equals the data connection's initial cwnd.

**Quick-check a data file**
```bash
python3 utils/parser.py data/e1/e1_b1_reno_t1_ss.txt data/e1/e1_b1_reno_t1.json
```

**Regenerate plots** (run from `project-cc/`; figures go to `plots/`, and the analyses print their summary tables)
```bash
python3 -m analysis.e1  # repeat with e2, e3, e4, e5, or e6
python3 -m analysis.e2
```
The scripts use matplotlib; some also use numpy. The VM has both from the setup step. On a Mac, use a venv: `python3 -m venv .venv && .venv/bin/pip install matplotlib numpy`, then run `.venv/bin/python -m analysis.eN` with `eN` replaced by the experiment number. Don't plot inside the VM while an experiment is running: it competes for the same CPU.

## Validation

Run on 2026-12-05 with `sudo python3 run_experiments.py --exp validation` (`--bw 50 --delay 10ms --buf 1`). Raw output is in [`data/validation/`](data/validation/).

| Check | Expected | Measured | Result |
|---|---|---|---|
| `tc qdisc show dev s1-eth1` | htb + netem `limit 83` | `qdisc htb 5: root …` / `qdisc netem 10: parent 5:1 limit 83` | ✅ |
| `ping -c 10` RTT, first reply excluded | ≈ 20 ms, nearly identical | min 20.00 / avg 20.06 / max 20.10 ms | ✅ |
| `iperf3 -C cubic -t 30`, receiver line | ≈ 47–48 Mbps | 47.7 Mbps (sender line 48.0 Mbps, 20 retransmits) | ✅ |

**Bottleneck buffer.** The htb qdisc limits the rate to C. The netem queue under it holds at most 83 packets, which is exactly B = 1 × BDP = 83 packets. Delay sits on the access links, so netem's limit is not reduced by packets in a delay line.

**RTT_min.** After the first ping, every RTT is within 0.1 ms of the configured 2d = 20 ms. Timers are on time; the CPU busy loops were running. The first reply took 40.2 ms because it also waited for ARP. Later experiments use **RTT_min = 20.0 ms** for queueing delay (E2).

**Throughput gap (50 → 47.7 Mbps).** htb counts every byte of the Ethernet frame. Each full-size frame is 1514 B: 1500 B IP packet + 14 B Ethernet header. Only 1448 B of it is TCP payload: 1500 − 20 (IP) − 20 (TCP) − 12 (TCP timestamp option), the same `mss:1448` the ss samples show. Maximum goodput is therefore 50 × 1448 / 1514 = **47.8 Mbps**. The measured 47.7 Mbps is within 0.3% of that. The sender line reads slightly higher (48.0 Mbps) because it counts bytes handed to the socket, some of which are still queued when the test ends.

## E1. Single flow, cwnd(t)

**Setup.** One flow, snd0 → rcv0, `--bw 50 --delay 10ms --buf 1`: RTT_min = 20 ms, BDP = 83 packets, B = 83 packets. Five 60 s trials per algorithm, run 2026-12-05.
- Run: `sudo python3 run_experiments.py --exp e1 --trials 5`
- Plots: `python3 -m analysis.e1` writes [`plots/e1_cwnd.png`](plots/e1_cwnd.png), [`plots/e1_cwnd_zoom.png`](plots/e1_cwnd_zoom.png) and [`plots/e1_summary.md`](plots/e1_summary.md).
- Raw data: [`data/e1/`](data/e1/). The CPU log and run log are in the same folder.

![E1 cwnd over the full 60 s](plots/e1_cwnd.png)

![E1 close-ups with model curves](plots/e1_cwnd_zoom.png)

The close-ups overlay the models, each restarted at every measured loss:
- **Reno:** +1 packet per RTT, with RTT(W) = RTT_min · max(1, W/BDP).
- **CUBIC:** the Linux rule max(cubic curve, TCP-friendly Reno estimate). The dotted line in the first epoch is the pure cubic curve on its own.
- **BBR:** the dashed line is BBR's own estimate 2 × BtlBw × RTprop, computed from the `bbr:(bw, mrtt)` fields in `ss`. Because B = 1 BDP, it sits exactly on the BDP + B line.

| Metric (steady state, 5 s ≤ t < 59.5 s) | Reno | CUBIC | BBR | Model |
|---|---|---|---|---|
| Throughput x (Mbps) | 47.3 ± 0.6 | 47.6 ± 0.1 | 46.7 ± 0.1 | ≤ 47.8 (BBR 46.8) |
| Retransmits, whole 60 s run | 281 ± 73 | 159 ± 77 | 217 ± 3 | – |
| … of which in the first 5 s (slow start / STARTUP) | 183 ± 27 | 20 ± 21 | 215 ± 1 | – |
| … of which in steady state | 98 ± 49 | 139 ± 74 | 2 ± 4 | – |
| Loss events per minute | 23.8 ± 1.0 | 19.6 ± 0.9 | n/a | – |
| Median cwnd at loss (pkts) | 166 ± 0 | 166 ± 0 | n/a | BDP + B = 166 |
| Losses at BDP + B (within 5 pkts, %) | 85 ± 19 | 80 ± 11 | n/a | 100 |
| cwnd after / before loss | 0.50 ± 0.00 | 0.70 ± 0.01 | n/a | Reno 0.5, CUBIC 0.7 |
| Median sawtooth period (s) | 2.57 ± 0.07 | 3.44 ± 0.00 | n/a | Reno 2.47, CUBIC 3.31 (cubic curve alone: 5.00) |
| Mean cwnd (pkts) | 127 ± 3 | 143 ± 3 | 186 ± 1 | – |
| Mean smoothed RTT (ms) | 30.6 ± 0.5 | 34.4 ± 0.6 | 24.4 ± 0.4 | 20 … 40 |
| Samples with RTT > RTT_min + B/C + 1 ms (%) | 0.3 ± 0.5 | 0.2 ± 0.2 | 0.1 ± 0.2 | 0 (physically impossible) |
| ProbeRTT interval (s) | – | – | 10.3 ± 0.0 | ≈ 10 |
| `ss` sample spacing (ms) | 23.7 ± 0.9 | 24.5 ± 0.2 | 23.5 ± 0.7 | 10–20 (handout) |

| BBR pacing_gain | Share of steady-state samples | ProbeBW design |
|---|---|---|
| 0.75 | 12.2 % | 1/8 = 12.5 % |
| 1 | 74.6 % | 6/8 = 75 % |
| 1.25 | 13.2 % | 1/8 = 12.5 % |

All values are mean ± std over 5 trials. A loss event is a cwnd drop of ≥ 15 % within 0.3 s. Kernel CPU load per core (`%sys + %irq + %soft`) averaged 7.7 % and never exceeded 19.5 %, so the VM's CPU was not the bottleneck.

### Reno: AIMD sawtooth, as predicted

- **Where the sawtooth sits.** cwnd climbs to exactly BDP + B = 166 packets, the point where the 83-packet queue overflows. It then halves to exactly 83 = BDP (median ratio 0.50). Because the trough equals the BDP, the pipe never empties and the link stays busy through every loss. That is why B = BDP is the classic buffer size for one Reno flow: x = 47.3 Mbps, essentially the 47.8 Mbps maximum goodput.
- **Why the teeth curve.** Reno adds one packet per RTT, but RTT grows from 20 ms (empty queue) to 40 ms (full queue) as cwnd rises. So the growth per second halves over each tooth. The model with RTT(W) = RTT_min · max(1, W/BDP) reproduces the curve and predicts a 2.47 s period. The measured median is 2.57 s, about 4 % longer. Part of the gap is that real RTTs run slightly above the model: the base RTT in `ss` is 20.2–20.3 ms, not 20.0 ms, and each queued packet occupies 1514 B of link time, not 1500 B.
- **Slow-start overshoot.** At t ≈ 0.3 s cwnd reaches ~310, about 2 × (BDP + B). Slow start doubles cwnd every RTT, and the first loss signal arrives one RTT after the queue overflows. By then cwnd has doubled once more. This one burst causes 183 of Reno's 281 retransmits. In steady state a normal tooth costs 1–2 retransmits (the per-interval counts in the JSON); the occasional larger bursts come from the timing artifact described below.

### CUBIC: the TCP-friendly region dominates on this path

- **Decrease.** After each loss, cwnd drops to exactly 0.70 × W_max (β = 0.7). The trough (116 packets) stays above the BDP, so the link stays full: x = 47.6 Mbps.
- **The cubic curve does not set the shape here.** With W_max = 166, K = ∛(166 · 0.3 / 0.4) = 5.0 s. If the cubic curve alone drove cwnd, the period would be 5 s, with a visible plateau near W_max. The measured period is 3.44 s, and most teeth look like Reno's. The reason is that Linux CUBIC also tracks a "TCP-friendly" estimate of what Reno would have, growing 3(1 − β)/(1 + β) ≈ 0.53 packets per RTT, and uses whichever is larger. On a short path with a small BDP, the Reno estimate wins: it gains 50 packets in about 95 RTTs (~3 s), before the cubic curve does (5 s). CUBIC was designed for long, fat paths, where the cubic term takes over.
- **Model fit.** The combined model, restarted at each loss, follows most epochs within a few packets (2nd and 3rd epochs of the close-up). It predicts a 3.31 s period: measured is 4 % longer, the same offset as Reno. Some epochs grow more slowly than the model. The first epoch in the close-up is one; it started with a second drop to 106 packets during recovery. We have not pinned down the cause. Candidates include CUBIC's fast convergence, which lowers W_max after a loss below the previous peak, and the effect of the double drop on the TCP-friendly estimate.
- **Higher delay than Reno.** CUBIC backs off less (β = 0.7 vs 0.5), so its queue never drains as far. Mean RTT is 34.4 ms vs Reno's 30.6 ms, which matches the sawtooth model's mean queueing delay (14.4 ms vs 11.2 ms; see E2).
- **Gentle slow start.** CUBIC had only 20 retransmits in the first 5 s, against Reno's 183. The likely reason is HyStart, which Linux enables for CUBIC: it ends slow start when it sees RTT start to rise, before the queue overflows. The full-trace figure shows CUBIC topping out at ~170 packets, not ~310.

### BBR: ProbeBW gain cycling and ProbeRTT

- **The cwnd plateau is a cap, not the operating point.** BBR holds cwnd near 186 packets. That is 2 × BtlBw × RTprop = 166 (the dashed estimate, from BBR's own `bw` ≈ 48 Mbps and `mrtt` = 20 ms) plus some extra room. Linux adds a small quantization budget and an allowance for ACK aggregation on top. BBR's rate is set by pacing at gain × BtlBw, not by cwnd. So the amount of data in flight stays close to one BDP, and the queue stays short: mean RTT is 24.4 ms, a ~4 ms standing queue (about 18 packets). Reno and CUBIC average 10.6 and 14.4 ms.
- **ProbeBW gain cycling.** The sampled `pacing_gain` values are 1.25 / 0.75 / 1 in 13.2 / 12.2 / 74.6 % of samples. That matches the 8-phase cycle's 1/8, 1/8, 6/8. Each phase lasts one RTprop (~20 ms), about the `ss` sample spacing (23.5 ms). So the cycle cannot be followed phase by phase in the time trace (aliasing), only in these proportions.
- **ProbeRTT.** cwnd drops to 4 packets for ~0.2 s every 10.3 ± 0.0 s. That is the 10 s min-RTT expiry plus the time to run ProbeRTT itself. The link is nearly idle during those dips: (0.2 s + 1 RTT) / 10 s ≈ 2.2 %. That accounts for BBR's lower throughput: 46.7 Mbps measured vs 47.8 × (1 − 0.022) = 46.8 Mbps predicted.
- **Loss is not BBR's signal.** 215 of BBR's 217 retransmits happen in the first 5 s. STARTUP paces at gain 2.89 until the bandwidth estimate stops growing, which overfills the 83-packet buffer once. Over the ~55 s of steady state, BBR had 2 ± 4 retransmits; Reno had 98 and CUBIC 139.

### Deviations and artifacts

- **Early losses (VM timing).** 15–20 % of Reno and CUBIC losses happen below BDP + B, in clusters. Reno trial 3 had many between t = 20 and 47 s, which lowered its throughput to 46.4 Mbps and raised its retransmits to 388. Just before those losses, smoothed RTT jumps to 45–58 ms. A single flow at B = 1 BDP can see at most RTT_min + B/C ≈ 40 ms, so the extra delay is not queueing. It comes from the VM pausing (likely the macOS host scheduling the VM's vCPUs), which delays netem's timers. Packets then get released in bursts and overflow the queue before cwnd reaches BDP + B. The guest's kernel CPU load was below 20 % throughout, so the pauses were not caused by load inside the VM. We report medians for the per-loss metrics so these events don't distort the typical behavior, and the table counts the impossible-RTT samples (0.1–0.3 %) so the artifact stays visible.
- **Sample spacing.** `ss` samples arrive every ~23.5 ms, not 10–20 ms: each sample forks `date` and `ss` on a 2-vCPU VM. That is still ~110 samples per Reno tooth, enough to resolve the sawtooth, but too coarse for BBR's 20 ms gain phases.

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
throughput, mean per-flow throughput, and Jain's fairness index. The complete
specification and commands are in
[`e6-spec.md`](.scratch/congestion-control-study/e6-spec.md).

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
