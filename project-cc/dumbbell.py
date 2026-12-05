#!/usr/bin/env python3
"""Dumbbell topology for the TCP congestion control project.

    snd0 --[delay d ]--+                                         +-- rcv0
                       |-- s1 ==[bottleneck: C, buffer B]== s2 --|
    snd1 --[delay d1]--+                                         +-- rcv1

Usage:
    sudo python3 dumbbell.py [--bw 50] [--delay 10ms] [--delay1 40ms]
                             [--buf 1] [--loss 0]

Addresses: snd<i> = 10.0.0.<1+i>, rcv<i> = 10.0.0.<101+i>
Bottleneck queue: s1-eth1 (s1 -> s2 direction)

Keep the command-line options, host names, and addresses unchanged: the
commands in the handout depend on them.

This module is also importable: run_experiments.py calls build_net() /
stop_net() so the topology is defined in exactly one place.
"""
import argparse
import os
import re

from mininet.cli import CLI
from mininet.link import TCLink
from mininet.log import setLogLevel
from mininet.net import Mininet
from mininet.node import OVSBridge
from mininet.topo import Topo

MTU = 1500             # bytes; the buffer is counted in full-size packets
ACCESS_QUEUE = 10000   # packets; sender access links must never drop


class Dumbbell(Topo):
    def build(self, n=2, bw=50, delay='10ms', delay1=None, q=83, loss=0):
        """n:      number of sender/receiver pairs
           bw:     bottleneck capacity C in Mbps
           delay:  one-way delay d on each sender link (e.g. '10ms')
           delay1: one-way delay d1 for snd1 only (E3); None = same as delay
           q:      bottleneck buffer B in packets
           loss:   random loss on the bottleneck in percent (E5)"""
        s1, s2 = self.addSwitch('s1'), self.addSwitch('s2')

        # Bottleneck s1 <-> s2. Added FIRST so it becomes s1-eth1 / s2-eth1.
        # Both directions are rate-limited to bw with a q-packet queue, but
        # loss is applied only on s1's end, i.e. to data going s1 -> s2
        # (a qdisc only affects packets leaving its interface). No delay
        # here: propagation delay lives on the sender access links.
        data_dir = dict(bw=bw, max_queue_size=q)
        if loss > 0:
            data_dir['loss'] = loss
        ack_dir = dict(bw=bw, max_queue_size=q)
        self.addLink(s1, s2, params1=data_dir, params2=ack_dir)

        for i in range(n):
            snd = self.addHost(f'snd{i}', ip=f'10.0.0.{1 + i}/24')
            rcv = self.addHost(f'rcv{i}', ip=f'10.0.0.{101 + i}/24')

            # Sender access link carries the propagation delay. TCLink applies
            # it on both ends (snd-eth0 and s1-ethX), so RTT_min = 2 * delay.
            # The large queue guarantees drops happen only at the bottleneck.
            d = delay1 if (i == 1 and delay1 is not None) else delay
            self.addLink(snd, s1, delay=d, max_queue_size=ACCESS_QUEUE)

            # Receiver access link: no shaping.
            self.addLink(rcv, s2)


# ---------------------------------------------------------------------------
# Helpers shared with run_experiments.py
# ---------------------------------------------------------------------------

_DELAY_RE = re.compile(r'^\s*([0-9]*\.?[0-9]+)\s*(us|ms|s)?\s*$')


def delay_to_seconds(delay):
    """'10ms' -> 0.010, '500us' -> 0.0005, '0.02s' -> 0.02, '10' -> 0.010.
    A bare number is treated as milliseconds, matching tc/netem usage."""
    m = _DELAY_RE.match(str(delay))
    if not m:
        raise ValueError(f'cannot parse delay {delay!r} (use e.g. 10ms)')
    value, unit = float(m.group(1)), m.group(2) or 'ms'
    return value * {'us': 1e-6, 'ms': 1e-3, 's': 1.0}[unit]


def buffer_params(bw, delay, buf):
    """Return (rtt_min_s, bdp_bytes, bdp_pkts, q_pkts) for snd0's path.

    RTT_min = 2 * delay (delay is on the access link, applied both ways).
    BDP     = C * RTT_min.
    B_pkts  = max(1, round(buf * BDP_bytes / MTU)).
    """
    rtt = 2 * delay_to_seconds(delay)
    bdp_bytes = bw * 1e6 * rtt / 8
    bdp_pkts = bdp_bytes / MTU
    q = max(1, round(buf * bdp_pkts))
    return rtt, bdp_bytes, bdp_pkts, q


def build_net(bw=50, delay='10ms', delay1=None, buf=1, loss=0, verbose=True):
    """Create, start and prepare the dumbbell. Returns (net, info dict).

    Preparation: offloads off on every interface, TCP metrics cache off on
    every host, an iperf3 server daemon on every receiver.
    """
    rtt, bdp_bytes, bdp_pkts, q = buffer_params(bw, delay, buf)
    info = dict(bw=bw, delay=delay, delay1=delay1 if delay1 else delay,
                buf=buf, loss=loss, rtt_min_s=rtt, bdp_bytes=bdp_bytes,
                bdp_pkts=bdp_pkts, q_pkts=q)
    if verbose:
        print(f'*** RTT_min = {rtt * 1000:.0f} ms, '
              f'BDP = {bdp_bytes:.0f} B = {bdp_pkts:.0f} pkts, '
              f'B = {buf} x BDP = {q} pkts')

    topo = Dumbbell(bw=bw, delay=delay, delay1=delay1, q=q, loss=loss)
    # Standalone learning switches: no OpenFlow controller needed
    net = Mininet(topo=topo, link=TCLink, switch=OVSBridge, controller=None)
    net.start()

    # Clean cwnd traces: no TCP/Generic Segmentation Offload (TSO/GSO) or
    # Generic Receive Offload (GRO) anywhere, so the queue
    # limit counts real 1500 B packets rather than 64 KB super-packets
    for node in net.hosts + net.switches:
        for intf in node.intfNames():
            if intf != 'lo':
                node.cmd(f'ethtool -K {intf} tso off gso off gro off')

    for h in net.hosts:
        # Don't reuse cached ssthresh from the previous trial
        h.cmd('sysctl -w net.ipv4.tcp_no_metrics_save=1')
        if h.name.startswith('rcv'):
            h.cmd('iperf3 -s -D')

    return net, info


def stop_net(net):
    """Kill the iperf3 servers and tear the network down."""
    os.system('pkill -f "iperf3 -s"')
    net.stop()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--bw', type=float, default=50,
                   help='bottleneck capacity C in Mbps (default 50)')
    p.add_argument('--delay', default='10ms',
                   help='one-way delay d on each sender link; RTT_min = 2d (default 10ms)')
    p.add_argument('--delay1', default=None,
                   help='one-way delay d1 for snd1 only, for E3 (default: same as --delay)')
    p.add_argument('--buf', type=float, default=1,
                   help='bottleneck buffer B in units of BDP (default 1)')
    p.add_argument('--loss', type=float, default=0,
                   help='random loss on the bottleneck in percent, for E5 (default 0)')
    a = p.parse_args()

    net, _ = build_net(bw=a.bw, delay=a.delay, delay1=a.delay1,
                       buf=a.buf, loss=a.loss)
    try:
        CLI(net)
    finally:
        stop_net(net)


if __name__ == '__main__':
    setLogLevel('info')
    main()
