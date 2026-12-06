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
- [ ] E3: two flows, same algorithm, RTT 20 vs 80 ms
- [ ] E4: BBR vs CUBIC across buffer sizes
- [ ] E5: random loss vs Mathis model
- [x] E6: same-RTT Reno sharing with 1, 2, and 4 flows (five trials each)
- [ ] E7: extension (optional)

**Analysis**
- [ ] `analysis/e1.py` … `analysis/e4.py` plotting scripts
- [x] `analysis/e5.py` and `analysis/e6.py` plotting scripts
- [ ] Report write-up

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

_TODO: throughput ratio x₀/x₁ vs measured RTT ratio RTT₁/RTT₀ (linear and squared model), and Jain's index over a sliding 5 s window vs time._

## E4. BBR vs CUBIC

_TODO: each flow's throughput share and Jain's index for each buffer size._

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
