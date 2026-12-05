# TCP Congestion Control Study

This project measures Reno, CUBIC, and BBR on an emulated bottleneck network and compares the results with congestion-control models.

## Network quantities

**Bottleneck capacity**:
The configured rate limit of the shared link, denoted by C.

**RTT_min**:
The propagation round-trip time with an empty bottleneck queue, measured by ping during validation.

**Bandwidth-delay product (BDP)**:
The amount of data the path can carry in flight at the bottleneck capacity for one **RTT_min**: C × RTT_min.

**Bottleneck buffer (B)**:
The queue in front of the bottleneck link, measured in packets by the emulated netem queue. The experiment setting expresses B as a multiple of the **BDP**.

**Queueing delay**:
The extra round-trip time caused by waiting in the bottleneck queue, estimated as measured TCP RTT minus **RTT_min**.

## Flow measurements

**Congestion window (cwnd)**:
The sender's limit on unacknowledged TCP data, reported by `ss` in packets.

**Steady-state throughput (x)**:
The mean per-interval iperf3 sender throughput after the first five seconds of a trial, in Mbps.

**Link utilization (U)**:
The fraction of bottleneck capacity used by a flow: x / C.

**Jain's fairness index (J)**:
A measure of how evenly n flows share throughput: (Σ xᵢ)² / (n × Σ xᵢ²). It is 1 for equal shares and 1/n when one flow receives all throughput.

## Loss models

**Random loss probability (p)**:
The probability that a data packet is dropped by the configured random-loss process, expressed as a fraction. The runner's `--loss` value is a percentage, so p = loss / 100.

**Mathis model**:
An approximate Reno throughput model under random loss: x ≈ (MSS / RTT) × √(3 / (2p)), with MSS in bytes and RTT in seconds; convert the result to Mbps and cap it at the bottleneck capacity for this study.
