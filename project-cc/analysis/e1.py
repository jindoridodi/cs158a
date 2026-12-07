#!/usr/bin/env python3
"""E1: single flow, cwnd(t), --buf 1.

Outputs (in plots/):
  e1_cwnd.png        cwnd over the whole 60 s trial, one panel per algorithm
  e1_cwnd_zoom.png   10 s close-ups with the model curves on top
  e1_summary.md      per-algorithm metrics, mean ± std over the 5 trials

Models (cwnd in packets, BDP = C * RTT_min ≈ 83 pkts, B = 83 pkts):
  Reno   +1 packet per RTT, halve on loss. Loss happens when the queue
         overflows, at cwnd ≈ BDP + B, so the sawtooth runs BDP+B -> (BDP+B)/2.
  CUBIC  W(t) = C_c (t - K)^3 + W_max, K = cbrt(W_max (1 - β) / C_c),
         C_c = 0.4, β = 0.7. Linux also runs a "TCP-friendly" Reno estimate,
         growing 3(1-β)/(1+β) ≈ 0.53 packets per RTT from β·W_max, and uses
         whichever is larger.
  BBR    cwnd ≈ cwnd_gain (2) × BtlBw × RTprop, pacing-gain cycle
         1.25, 0.75, 1 × 6, and ProbeRTT (cwnd = 4) about every 10 s.

Run from project-cc/:  python3 -m analysis.e1
"""
import math
import statistics
from collections import Counter

import matplotlib.pyplot as plt

from analysis.common import (ALG_COLOR, ALG_LABEL, ALGS, BDP_PKTS, REF, RTT_MIN_MS,
                             TEXT_2, buf_pkts, cpu_summary, load_single_flow, loss_events,
                             mean_of, save, setup_style, steady, summarize,
                             write_summary)

SETTING = 'b1'
B_PKTS = buf_pkts(1)
CUBIC_C, CUBIC_BETA = 0.4, 0.7
ZOOM_S = 10.0
LOSS_KEYS = {'events_per_min', 'peak', 'at_full', 'ratio', 'period'}   # loss-based algorithms only


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

def rtt_s(w):
    """RTT seen at window w: RTT_min plus the queue the excess (w - BDP) builds."""
    return RTT_MIN_MS / 1000 * max(1.0, w / BDP_PKTS)


def reno_model(w0, duration, dt=0.001):
    """Congestion avoidance from w0: dW/dt = 1 / RTT(W)."""
    t, w, ts, ws = 0.0, w0, [], []
    while t <= duration:
        ts.append(t)
        ws.append(w)
        w += dt / rtt_s(w)
        t += dt
    return ts, ws


def cubic_model(w_max, duration, dt=0.001):
    """Linux CUBIC after a loss at W_max: max(cubic curve, TCP-friendly estimate).
    Returns (t, cubic-only, combined)."""
    k = (w_max * (1 - CUBIC_BETA) / CUBIC_C) ** (1 / 3)
    friendly_rate = 3 * (1 - CUBIC_BETA) / (1 + CUBIC_BETA)   # packets per RTT
    t, w_tcp, ts, cub, comb = 0.0, CUBIC_BETA * w_max, [], [], []
    while t <= duration:
        c = CUBIC_C * (t - k) ** 3 + w_max
        w = max(c, w_tcp)
        ts.append(t)
        cub.append(c)
        comb.append(w)
        w_tcp += friendly_rate * dt / rtt_s(w)
        t += dt
    return ts, cub, comb


# ---------------------------------------------------------------------------
# Per-trial metrics
# ---------------------------------------------------------------------------

def probe_rtt_starts(rows, max_cwnd=4):
    """Times at which cwnd first drops to <= max_cwnd (BBR ProbeRTT entries)."""
    starts, inside = [], False
    for r in rows:
        low = r['cwnd'] <= max_cwnd
        # Count only the transition into a low-cwnd run; later samples belong to the same ProbeRTT.
        if low and not inside:
            starts.append(r['t'])
        inside = low
    return starts


def trial_metrics(tr):
    rows = tr['ss']
    st = steady(rows)
    t_lo, t_hi = st[0]['t'], st[-1]['t']
    ev = [e for e in loss_events(rows) if t_lo <= e[0] <= t_hi]
    times = [e[0] for e in ev]
    gaps = [b - a for a, b in zip(times, times[1:])]
    duration_min = (t_hi - t_lo) / 60
    prt = probe_rtt_starts(rows)
    dts = [b['t'] - a['t'] for a, b in zip(rows, rows[1:])]
    rtt_max_ms = RTT_MIN_MS + B_PKTS * 1514 * 8 / 50e6 * 1000   # RTT_min + B/C ≈ 40 ms
    return dict(
        x=tr['iperf']['x'],
        retx=tr['iperf']['retransmits'],
        retx_start=tr['iperf']['retransmits'] - tr['iperf']['retransmits_steady'],
        retx_steady=tr['iperf']['retransmits_steady'],
        events_per_min=len(ev) / duration_min,
        # Medians: a few losses come early (VM timing artifacts, see README),
        # and the median shows the typical sawtooth without hiding them.
        peak=statistics.median(e[1] for e in ev) if ev else None,
        at_full=100 * sum(e[1] >= BDP_PKTS + B_PKTS - 5 for e in ev) / len(ev) if ev else None,
        ratio=mean_of(e[2] / e[1] for e in ev),
        period=statistics.median(gaps) if gaps else None,
        late=100 * sum(r['rtt'] > rtt_max_ms + 1 for r in st) / len(st),
        rtt=mean_of(r['rtt'] for r in st),
        cwnd=mean_of(r['cwnd'] for r in st),
        probe_rtt_interval=mean_of(b - a for a, b in zip(prt, prt[1:])),
        sample_ms=1000 * sum(dts) / len(dts),
    )


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------

def reference_lines(ax, _x_right=None):
    """BDP and BDP + B, labelled just outside the right edge of the axes."""
    for y, label in ((BDP_PKTS, 'BDP'), (BDP_PKTS + B_PKTS, 'BDP + B')):
        ax.axhline(y, color=REF, lw=0.9, ls=(0, (4, 3)), zorder=1)
        ax.text(1.005, y, label, transform=ax.get_yaxis_transform(), color=TEXT_2,
                va='center', ha='left', fontsize=8.5)


def overlay_per_epoch(ax, events, t_end, model, label):
    """Draw model(w_peak) from each loss event until the next one (or t_end)."""
    events = [e for e in events if e[0] < t_end]
    starts = [e[0] for e in events] + [t_end]
    for k, (te, wp, _) in enumerate(events):
        mt, mw = model(wp, starts[k + 1] - te)
        pts = [(te + a, b) for a, b in zip(mt, mw) if b <= wp + 5]
        ax.plot(*zip(*pts), color=REF, lw=1.2, ls=(0, (4, 3)), label=label if k == 0 else None)


def plot_full(data):
    fig, axes = plt.subplots(3, 1, figsize=(9, 7.2), sharex=True, sharey=True)
    for ax, alg in zip(axes, ALGS):
        tr = data[(SETTING, alg)][0]
        t = [r['t'] for r in tr['ss']]
        ax.plot(t, [r['cwnd'] for r in tr['ss']], color=ALG_COLOR[alg], lw=1.2, zorder=2)
        reference_lines(ax)
        ax.set_title(f'{ALG_LABEL[alg]}  (trial {tr["trial"]})')
        ax.set_ylabel('cwnd (packets)')
        ax.set_ylim(bottom=0)
    axes[-1].set_xlabel('time since sampler start (s)')
    axes[-1].set_xlim(0, 61)
    fig.suptitle(f'E1: cwnd(t), one flow, C = 50 Mbps, RTT_min = {RTT_MIN_MS:.0f} ms, '
                 f'B = 1 × BDP = {B_PKTS} pkts', x=0.01, ha='left', fontsize=12, fontweight='bold')
    fig.tight_layout()
    save(fig, 'e1_cwnd.png')


def window(rows, t0, t1):
    return [r for r in rows if t0 <= r['t'] <= t1]


def plot_zoom(data):
    fig, axes = plt.subplots(3, 1, figsize=(9, 8.4))

    # Reno: start the window at a loss event and overlay the AIMD model.
    ax, rows = axes[0], data[(SETTING, 'reno')][0]['ss']
    ev = [e for e in loss_events(rows) if e[0] >= 20]
    t0 = ev[0][0] if ev else 20.0
    w = window(rows, t0 - 0.5, t0 - 0.5 + ZOOM_S)
    ax.plot([r['t'] for r in w], [r['cwnd'] for r in w], color=ALG_COLOR['reno'], lw=1.6,
            label='measured')
    overlay_per_epoch(ax, ev, t0 - 0.5 + ZOOM_S, lambda wp, d: reno_model(wp / 2, d),
                      'model: +1 pkt/RTT from W/2')
    reference_lines(ax)
    ax.set_title('Reno: AIMD sawtooth (model restarted at every loss)')

    # CUBIC: per epoch, max(cubic, TCP-friendly); the first epoch also shows
    # the pure cubic curve so the two parts of the model can be told apart.
    ax, rows = axes[1], data[(SETTING, 'cubic')][0]['ss']
    ev = [e for e in loss_events(rows) if e[0] >= 20]
    t0 = ev[0][0] if ev else 20.0
    t_end = t0 - 0.5 + ZOOM_S
    w = window(rows, t0 - 0.5, t_end)
    ax.plot([r['t'] for r in w], [r['cwnd'] for r in w], color=ALG_COLOR['cubic'], lw=1.6,
            label='measured')
    overlay_per_epoch(ax, ev, t_end, lambda wp, d: cubic_model(wp, d)[::2],
                      'Linux model: max(cubic, TCP-friendly)')
    if ev:
        te, wp, _ = ev[0]
        nxt = ev[1][0] if len(ev) > 1 else t_end
        mt, cub, _ = cubic_model(wp, nxt - te)
        ax.plot([te + a for a in mt], cub, color=REF, lw=1.2, ls=(0, (1, 2)),
                label=f'cubic curve only (K = {(wp * 0.3 / 0.4) ** (1 / 3):.1f} s)')
    reference_lines(ax)
    ax.set_title('CUBIC: model restarted at every loss')

    # BBR: a window around a ProbeRTT dip, with the estimated 2 × BDP target.
    ax, rows = axes[2], data[(SETTING, 'bbr')][0]['ss']
    prt = [t for t in probe_rtt_starts(rows) if t >= 12]
    t0 = (prt[0] - 3) if prt else 20.0
    w = window(rows, t0, t0 + ZOOM_S)
    ax.plot([r['t'] for r in w], [r['cwnd'] for r in w], color=ALG_COLOR['bbr'], lw=1.6,
            label='measured cwnd')
    est = [(r['t'], 2 * r['bw'] * 1e6 / 8 * r['mrtt'] / 1000 / 1448)
           for r in w if r['bw'] and r['mrtt']]
    if est:
        ax.plot(*zip(*est), color=REF, lw=1.2, ls=(0, (4, 3)),
                label='2 × BtlBw × RTprop (BBR estimate)')
    for t in prt:
        if t0 <= t <= t0 + ZOOM_S:
            ax.annotate('ProbeRTT', xy=(t, 4), xytext=(t + 0.3, 40), color=TEXT_2, fontsize=8.5,
                        arrowprops=dict(arrowstyle='-', color=REF, lw=0.8))
    reference_lines(ax)
    ax.set_title('BBR: ProbeBW plateau and a ProbeRTT dip')

    for ax in axes:
        ax.set_ylabel('cwnd (packets)')
        ax.set_ylim(0, None)
        ax.legend(loc='lower right', fontsize=8.5)
    axes[-1].set_xlabel('time since sampler start (s)')
    fig.suptitle('E1 close-ups (trial 1, 10 s windows)', x=0.01, ha='left',
                 fontsize=12, fontweight='bold')
    fig.tight_layout()
    save(fig, 'e1_cwnd_zoom.png')


# ---------------------------------------------------------------------------
# Summary table
# ---------------------------------------------------------------------------

def summary(data):
    reno_period = sum(rtt_s(w) for w in range(round(BDP_PKTS), round(BDP_PKTS) + B_PKTS))
    _, _, comb = cubic_model(BDP_PKTS + B_PKTS, 10)
    cubic_period = next((i * 0.001 for i, w in enumerate(comb) if w >= BDP_PKTS + B_PKTS),
                        float('nan'))
    lines = ['| Metric (steady state, t ≥ 5 s) | Reno | CUBIC | BBR | Model |',
             '|---|---|---|---|---|']
    rows = [
        ('Throughput x (Mbps)', 'x', 1, f'≤ {50 * 1448 / 1514:.1f}'),
        ('Retransmits, whole 60 s run', 'retx', 0, '–'),
        ('… of which in the first 5 s (slow start / STARTUP)', 'retx_start', 0, '–'),
        ('… of which in steady state', 'retx_steady', 0, '–'),
        ('Loss events per minute', 'events_per_min', 1, '–'),
        ('Median cwnd at loss (pkts)', 'peak', 0, f'BDP + B = {BDP_PKTS + B_PKTS:.0f}'),
        ('Losses at BDP + B (within 5 pkts, %)', 'at_full', 0, '100'),
        ('cwnd after / before loss', 'ratio', 2, f'Reno 0.5, CUBIC {CUBIC_BETA}'),
        ('Median sawtooth period (s)', 'period', 2,
         f'Reno {reno_period:.2f}, CUBIC {cubic_period:.2f} (cubic only {((BDP_PKTS + B_PKTS) * 0.3 / 0.4) ** (1 / 3):.2f})'),
        ('Mean cwnd (pkts)', 'cwnd', 0, '–'),
        ('Mean smoothed RTT (ms)', 'rtt', 1, f'{RTT_MIN_MS:.0f} … {RTT_MIN_MS * 2:.0f}'),
        ('Samples with RTT > RTT_min + B/C + 1 ms (%)', 'late', 1, '0 (physically impossible)'),
        ('ProbeRTT interval (s)', 'probe_rtt_interval', 1, 'BBR ≈ 10'),
        ('ss sample spacing (ms)', 'sample_ms', 1, '10–20'),
    ]
    metrics = {alg: [trial_metrics(tr) for tr in data[(SETTING, alg)]] for alg in ALGS}
    for label, key, digits, model in rows:
        cells = []
        for alg in ALGS:
            # BBR does not cut cwnd on loss: its big cwnd drops are ProbeRTT, not losses.
            if alg == 'bbr' and key in LOSS_KEYS:
                cells.append('n/a')
                continue
            vals = [m[key] for m in metrics[alg] if m[key] is not None and not math.isnan(m[key])]
            cells.append(summarize(vals, digits) if vals else '–')
        lines.append(f'| {label} | ' + ' | '.join(cells) + f' | {model} |')
    n = {alg: len(data[(SETTING, alg)]) for alg in ALGS}
    lines.append('')
    lines.append(f'Mean ± std over trials (n = {n["reno"]}/{n["cubic"]}/{n["bbr"]}). '
                 'A loss event is a cwnd drop of ≥ 15 % within 0.3 s.')
    lines += ['', cpu_summary('e1')]

    # BBR pacing-gain mix (steady state, all trials).
    gains = Counter()
    for tr in data[(SETTING, 'bbr')]:
        gains.update(round(r['pacing_gain'], 2) for r in steady(tr['ss']) if r['pacing_gain'])
    total = sum(gains.values())
    if total:
        lines += ['', '| BBR pacing_gain | share of steady-state samples | ProbeBW design |',
                  '|---|---|---|']
        design = {1.25: '1/8 = 12.5 %', 0.75: '1/8 = 12.5 %', 1.0: '6/8 = 75 %'}
        for g, c in sorted(gains.items()):
            lines.append(f'| {g:g} | {100 * c / total:.1f} % | {design.get(g, "–")} |')
    text = '\n'.join(lines) + '\n'
    print(text)
    write_summary('e1_summary.md', text)


def main():
    setup_style()
    data = load_single_flow('e1')
    missing = [alg for alg in ALGS if (SETTING, alg) not in data]
    if missing:
        raise SystemExit(f'no E1 data for {missing}; run: sudo python3 run_experiments.py --exp e1')
    plot_full(data)
    plot_zoom(data)
    summary(data)


if __name__ == '__main__':
    main()
