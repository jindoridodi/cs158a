"""Helpers shared by the analysis/eN.py scripts.

  - network constants (C, RTT_min, BDP) used for predictions
  - load_single_flow(): every trial of a single-flow experiment, parsed
  - small statistics helpers (steady-state slice, loss-event detection)
  - one plotting style so every figure looks the same

Run the scripts from project-cc/:  python3 -m analysis.e1
"""
import os
import re
import statistics
from collections import defaultdict

import matplotlib
matplotlib.use('Agg')   # write PNGs; no display needed (VM / ssh)
import matplotlib.pyplot as plt  # noqa: E402

from utils.parser import list_trials, mean_std, parse_iperf_json, parse_ss_file  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
PLOTS = os.path.join(ROOT, 'plots')

# ---------------------------------------------------------------------------
# Network constants (all experiments run with --bw 50 --delay 10ms)
# ---------------------------------------------------------------------------

C_MBPS = 50.0                       # bottleneck capacity C (--bw)
MSS = 1448                          # TCP payload per packet (ss mss:)
WIRE = 1514                         # bytes htb charges per full packet
GOODPUT_MAX = C_MBPS * MSS / WIRE   # best possible iperf3 throughput, ~47.8 Mbps
WARMUP_S = 5.0                      # skip slow start, as for throughput x
FLOW_END_S = 59.5                   # 60 s flow; ignore the close at the very end
CONFIG_RTT_S = 0.020               # 2 x --delay 10ms, used by dumbbell.py for B


def measured_rtt_min_ms(default=20.0):
    """RTT_min from the Validation ping (min reply, ARP reply excluded)."""
    path = os.path.join(DATA, 'validation', 'ping.txt')
    try:
        with open(path) as f:
            rtts = [float(x) for x in re.findall(r'time=([\d.]+) ms', f.read())][1:]
        return min(rtts) if rtts else default
    except OSError:
        return default


RTT_MIN_MS = measured_rtt_min_ms()
BDP_PKTS = C_MBPS * 1e6 * (RTT_MIN_MS / 1000) / 8 / 1500


def buf_value(setting):
    """'b0.1' -> 0.1"""
    return float(setting[1:])


def buf_pkts(buf):
    """Bottleneck buffer in packets, exactly as dumbbell.py computes it."""
    return max(1, round(buf * C_MBPS * 1e6 * CONFIG_RTT_S / 8 / 1500))


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------

def load_single_flow(exp):
    """{(setting, alg): [trial, ...]} for a single-flow experiment, where each
    trial is {'trial': n, 'ss': [rows], 'iperf': {...}}, sorted by trial.
    Trials missing either file are skipped with a warning."""
    files = defaultdict(dict)
    for info in list_trials(os.path.join(DATA, exp)):
        files[(info['setting'], info['alg'], info['trial'])][info['kind']] = info['path']

    out = defaultdict(list)
    for (setting, alg, trial), paths in sorted(files.items()):
        if set(paths) != {'ss', 'json'}:
            print(f'warning: {exp} {setting} {alg} t{trial}: missing {set(paths) ^ {"ss", "json"}}')
            continue
        try:
            iperf = parse_iperf_json(paths['json'], WARMUP_S)
        except ValueError as e:      # empty (trial still running) or iperf3 error
            print(f'warning: skipping {exp} {setting} {alg} t{trial}: {e or "empty JSON"}')
            continue
        out[(setting, alg)].append(dict(trial=trial, ss=parse_ss_file(paths['ss']), iperf=iperf))
    return dict(out)


def steady(rows, warmup=WARMUP_S, end=FLOW_END_S):
    """ss rows from the steady-state part of the trace: warmup <= t < end.
    The end cut drops the last samples, where the connection is closing."""
    return [r for r in rows if warmup <= r['t'] < end]


def fmt(mean, std, digits=1):
    """'12.3 ± 0.4'"""
    return f'{mean:.{digits}f} ± {std:.{digits}f}'


def summarize(values, digits=1):
    """mean ± std over trials, formatted."""
    return fmt(*mean_std(values), digits)


def percentile(values, q):
    """Simple nearest-rank percentile (q in 0..100)."""
    v = sorted(values)
    if not v:
        return float('nan')
    return v[min(len(v) - 1, max(0, round(q / 100 * (len(v) - 1))))]


def loss_events(rows, min_drop=0.15, window_s=0.3):
    """Find multiplicative decreases in a cwnd trace.

    A loss event is a local cwnd maximum followed, within window_s, by a cwnd
    at least min_drop (fraction) lower. Returns [(t_peak, w_peak, w_after)]
    where w_after is the lowest cwnd within window_s after the peak (Linux
    lowers cwnd over about one RTT with PRR, so the drop is not one sample).
    Samples with cwnd <= 4 (BBR ProbeRTT) are ignored as peaks.
    """
    events, i, n = [], 0, len(rows)
    while i < n:
        t0, w0 = rows[i]['t'], rows[i]['cwnd']
        j, w_min, j_min = i + 1, w0, i
        while j < n and rows[j]['t'] - t0 <= window_s:
            if rows[j]['cwnd'] > w0:          # still rising: not the peak
                break
            if rows[j]['cwnd'] < w_min:
                w_min, j_min = rows[j]['cwnd'], j
            j += 1
        if w0 > 4 and w_min <= (1 - min_drop) * w0:
            events.append((t0, w0, w_min))
            i = j_min + 1
        else:
            i += 1
    return events


def mean_of(values):
    values = [v for v in values if v is not None]
    return statistics.fmean(values) if values else float('nan')


# ---------------------------------------------------------------------------
# Plot style
# ---------------------------------------------------------------------------

# Reference categorical palette, first three slots (validated all-pairs for
# colour-vision deficiency). Colour follows the algorithm in every figure.
ALG_COLOR = {'reno': '#257de0', 'cubic': '#f47230', 'bbr': '#00b894'}
ALG_LABEL = {'reno': 'Reno', 'cubic': 'CUBIC', 'bbr': 'BBR'}
ALGS = ['reno', 'cubic', 'bbr']
TEXT = '#191919'
TEXT_2 = '#666666'
GRID = '#e6e6e6'
REF = '#8a8a8a'          # reference / model lines (neutral, never a series colour)


def setup_style():
    plt.rcParams.update({
        'figure.dpi': 110, 'savefig.dpi': 160, 'savefig.bbox': 'tight',
        'font.size': 10, 'axes.titlesize': 11, 'axes.titleweight': 'bold',
        'axes.titlelocation': 'left', 'axes.labelcolor': TEXT_2,
        'axes.edgecolor': '#bdbdbd', 'axes.linewidth': 0.8,
        'axes.spines.top': False, 'axes.spines.right': False,
        'axes.grid': True, 'grid.color': GRID, 'grid.linewidth': 0.8,
        'axes.axisbelow': True, 'xtick.color': TEXT_2, 'ytick.color': TEXT_2,
        'text.color': TEXT, 'legend.frameon': False, 'lines.linewidth': 1.6,
    })


def save(fig, name):
    os.makedirs(PLOTS, exist_ok=True)
    path = os.path.join(PLOTS, name)
    fig.savefig(path)
    plt.close(fig)
    print(f'wrote {os.path.relpath(path, ROOT)}')


def cpu_summary(exp):
    """One line on kernel CPU load from data/<exp>/cpu_mpstat.txt (mpstat -P ALL 5).

    The Apple Silicon busy loops fill %usr, so load is judged by
    %sys + %irq + %soft per core, where netem, htb and the TCP stack run."""
    path = os.path.join(DATA, exp, 'cpu_mpstat.txt')
    try:
        with open(path) as f:
            lines = f.read().splitlines()
    except OSError:
        return f'No CPU log ({os.path.relpath(path, ROOT)} missing).'
    header, loads = None, []
    for line in lines:
        cols = line.split()
        if 'CPU' in cols and '%sys' in cols:
            header = cols
        elif header and len(cols) == len(header) and cols[header.index('CPU')].isdigit():
            v = {h: cols[i] for i, h in enumerate(header)}
            loads.append(sum(float(v[k]) for k in ('%sys', '%irq', '%soft')))
    if not loads:
        return 'CPU log has no per-core samples.'
    return (f'Kernel CPU load per core (%sys + %irq + %soft, 5 s mpstat samples over the run): '
            f'mean {statistics.fmean(loads):.1f} %, p99 {percentile(loads, 99):.1f} %, '
            f'max {max(loads):.1f} %. '
            + ('No core came near saturation.' if max(loads) < 70 else
               'WARNING: a core came close to saturation; check those trials.'))


def write_summary(name, text):
    """Markdown tables next to the plots, so README numbers are reproducible."""
    os.makedirs(PLOTS, exist_ok=True)
    path = os.path.join(PLOTS, name)
    with open(path, 'w') as f:
        f.write(text)
    print(f'wrote {os.path.relpath(path, ROOT)}')
