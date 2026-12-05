# TCP Congestion Control Study: Reno vs CUBIC vs BBR

We measure how Reno, CUBIC and BBR behave on an emulated dumbbell network in Mininet, then compare the measurements against the models from lecture.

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
- [x] `run_experiments.py`: automated runner for Validation and E1–E5 (naming convention, two-flow support, `--resume`, cleanup on Ctrl-C)
- [x] Checked offline: parser tested on synthetic `ss`/iperf3 output; topology and buffer math tested against stubbed Mininet (B = 83 packets at the defaults)
- [x] Tested in the VM (2026-12-05). Results are in the Validation section.
  - E3/E5 qdiscs: loss only on `s1-eth1`, 40 ms delay on `snd1-eth0`, offloads off, metrics cache off.
  - Short 10 s smoke trials: single-flow (E1, reno and bbr) and two-flow (E4, bbr vs cubic). Both flows start together, files are named correctly, and the parser handles real kernel 7.0 `ss` output (data socket chosen, BBR fields parsed, ~20 ms sample spacing). These test files were deleted.
  - Fixed: the runner crashed on the multipass shared folder (chown not allowed); giving files back to the user is now best-effort.
- [x] Validation run; Environment table filled in

**Experiments**
- [ ] E1: single flow, cwnd(t)
- [ ] E2: vary B / BDP ∈ {0.1, 1, 4}
- [x] E3: two flows, same algorithm, RTT 20 vs 80 ms
- [x] E4: BBR vs CUBIC across buffer sizes
- [ ] E5: random loss vs Mathis model
- [ ] E6: own experiment (hypothesis not chosen yet)
- [ ] E7: extension (optional)

**Analysis**
- [ ] `analysis/e1.py`, `e2.py`, `e5.py`, and `e6.py` plotting scripts
- [x] `analysis/e3.py` and `e4.py` plots and analyses
- [ ] Report write-up for E1, E2, E5, and E6 remains

## Project Layout

```
project-cc/
├── dumbbell.py           # topology; run it alone for the interactive mininet> CLI, or import it
├── run_experiments.py    # automated trials -> data/<exp>/
├── utils/parser.py       # shared parsers: parse_ss_file, parse_iperf_json, parse_trial_name, list_trials
├── analysis/             # e1.py … e6.py plotting scripts (to be written)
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

All commands run on the Linux VM, from inside `project-cc/`.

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

**Experiments** (5 trials × 60 s each by default; watch `top` in a second shell while they run)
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

**Regenerate plots** (once the analysis scripts exist; run from `project-cc/`, figures go to `plots/`)
```bash
python3 -m analysis.e1
python3 -m analysis.e2   # ... through analysis.e6
```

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

_TODO: cwnd vs time for Reno, CUBIC, BBR (`--buf 1`), compared with the AIMD sawtooth, the CUBIC W(t) curve (C_c = 0.4, β = 0.7), and BBR's ProbeBW / ProbeRTT behavior._

## E2. Vary B / BDP

_TODO: queueing delay (measured rtt − RTT_min vs predicted peak buf × RTT_min) and utilization U = x / C for buf ∈ {0.1, 1, 4}, with error bars over 5 trials._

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

_TODO: throughput vs p on log–log axes, with the Mathis curve (MSS = 1448 B, RTT = measured mean, capped at C)._

## E6. Our own experiment

_TODO: hypothesis, setup, result._
