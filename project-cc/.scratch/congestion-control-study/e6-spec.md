# E6: Scaling identical Reno flows

Status: complete

## Hypothesis

With identical RTTs, Reno flows should divide the bottleneck fairly as the
number of simultaneous flows increases. Total throughput should approach the
bottleneck goodput, while mean per-flow throughput should decrease roughly as
`1/n` and Jain's fairness index should remain close to 1.

## Setup

Use the existing two sender/receiver pairs and keep the validated network
parameters fixed:

```text
--bw 50 --delay 10ms --buf 1 --loss 0
```

Leave `--delay1` unset, so both sender paths have the same propagation delay
and approximately the same RTT. Use Reno for every flow. To avoid changing the
topology, run multiple iperf3 clients from the existing hosts for the four-flow
case:

```text
one flow:   snd0 -> rcv0
two flows:  snd0 -> rcv0, snd1 -> rcv1
four flows: two clients on snd0 -> rcv0 and two clients on snd1 -> rcv1
```

Each client receives a distinct JSON logfile. The receiver's iperf3 server on
port 5201 accepts the simultaneous clients.

## Trials and files

Run five 60-second trials for each of 1, 2, and 4 flows, for 15 trials total.
Use filenames such as:

```text
e6_n1_reno_t1_f1.json
e6_n2_reno_t1_f1.json
e6_n2_reno_t1_f2.json
e6_n4_reno_t1_f1.json
```

All E6 files belong under `data/e6/`.

## Manual commands

Start a fresh network for each flow-count configuration:

```bash
sudo python3 dumbbell.py --bw 50 --delay 10ms --buf 1 --loss 0
```

Use an absolute path for each logfile inside the VM. For trial 1, the one-flow
case is:

```text
snd0 iperf3 -c 10.0.0.101 -C reno -t 60 -i 0.5 -J --logfile /home/ubuntu/project-cc/data/e6/e6_n1_reno_t1_f1.json
```

The two-flow case starts both clients together, leaving the final command in
the foreground:

```text
snd1 iperf3 -c 10.0.0.102 -C reno -t 60 -i 0.5 -J --logfile /home/ubuntu/project-cc/data/e6/e6_n2_reno_t1_f2.json &
snd0 iperf3 -c 10.0.0.101 -C reno -t 60 -i 0.5 -J --logfile /home/ubuntu/project-cc/data/e6/e6_n2_reno_t1_f1.json
```

For the four-flow case, the collector starts an additional iperf3 server on
port 5202 on each receiver. This avoids asking one server instance to accept
two concurrent tests. The four clients use ports 5201 and 5202 as appropriate.
Run all five trials for each flow count with the repository collector:

```bash
sudo python3 run_e6.py
```

The collector starts every client in a trial back-to-back through Mininet's
host API, waits for all to finish, validates the JSON, and then continues to
the next trial. It builds a fresh network for each flow count. Use
`--trials 1` for one trial of each count, and `--resume` to skip complete
trials. The sampler is not required for E6; iperf3 JSON intervals are the
measured input.

## Analysis

For each JSON file, ignore intervals beginning before 5 seconds and average
`intervals[*].sum.bits_per_second` over the remaining 0.5-second intervals.
For each trial, calculate:

```text
mean per-flow throughput = mean(x_1, ..., x_n)
total throughput         = sum(x_1, ..., x_n)
Jain fairness            = (sum x_i)^2 / (n * sum(x_i^2))
```

Summarize each flow count over five trials with means and standard deviations.
Plot total throughput, mean per-flow throughput, and Jain's fairness index
against the number of flows with labeled axes and error bars.

## Success criteria

- All 15 trial groups and their expected flow JSON files are present and parse.
- Every flow reports Reno and uses the expected host pair.
- The analysis runs from the project root and produces labeled plots.
- The report distinguishes measured TCP goodput from the nominal 50 Mbps link
  capacity and explains any departure from equal sharing or the `1/n` model.

## Completion

Collected five 60-second trials at each flow count in the validated `cc` VM.
All 35 expected JSON files parsed successfully. `analysis/e6.py` generated the
three plots, and the measured summaries and interpretation are recorded in the
E6 section of `README.md`.
