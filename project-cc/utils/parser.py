#!/usr/bin/env python3
"""Shared parsers for the raw data produced by run_experiments.py.

Two file types per flow:

  <name>_ss.txt  sampler output: repeated blocks of
                     <date +%s.%N timestamp>
                     State  Recv-Q Send-Q Local Address:Port Peer Address:Port
                     ESTAB  0 0 10.0.0.1:43210 10.0.0.101:5201
                          cubic wscale:7,7 rto:204 rtt:20.5/1.2 mss:1448 cwnd:83 bytes_acked:...
                     ESTAB  ...   (iperf3 control connection)
                          ...
  <name>.json    iperf3 -J report

Only the standard library is required. If pandas is installed,
to_dataframe() turns any list of row dicts into a DataFrame.

Quick check from the command line:
    python3 utils/parser.py data/e1/e1_b1_reno_t1_ss.txt data/e1/e1_b1_reno_t1.json
"""
import json
import os
import re
import statistics

# ---------------------------------------------------------------------------
# ss -tin sampler files
# ---------------------------------------------------------------------------

# A timestamp line printed by `date +%s.%N`, e.g. 1760000000.123456789
_TS_RE = re.compile(r'^\d{9,}\.\d+$')

# First line of a socket entry: a TCP state followed by the queue counters.
_STATE_RE = re.compile(r'^(ESTAB|SYN-SENT|SYN-RECV|FIN-WAIT-1|FIN-WAIT-2|'
                       r'TIME-WAIT|CLOSE-WAIT|LAST-ACK|CLOSING|CLOSE|UNCONN)\s')

# Field patterns. The negative look-behind stops 'rtt:' from matching inside
# 'minrtt:' / 'rcv_rtt:', 'mss:' inside 'advmss:', etc.
_FIELD = {
    'cwnd': re.compile(r'(?<![\w])cwnd:(\d+)'),
    'rtt': re.compile(r'(?<![\w])rtt:([\d.]+)/'),           # smoothed RTT, ms
    'mss': re.compile(r'(?<![\w])mss:(\d+)'),
    'bytes_acked': re.compile(r'(?<![\w])bytes_acked:(\d+)'),
}
_BBR_RE = re.compile(r'bbr:\(([^)]*)\)')
_RATE_RE = re.compile(r'^([\d.]+)([KMG]?)bps$')
_RATE_SCALE = {'': 1e-6, 'K': 1e-3, 'M': 1.0, 'G': 1e3}   # -> Mbps


def _rate_to_mbps(text):
    """'48.5Mbps' -> 48.5, '900Kbps' -> 0.9; None if unparsable."""
    m = _RATE_RE.match(text)
    return float(m.group(1)) * _RATE_SCALE[m.group(2)] if m else None


def _parse_socket(text):
    """Extract the fields we care about from one socket entry (all lines of
    that entry joined). Returns None if the entry has no cwnd (e.g. a socket
    still in SYN-SENT)."""
    out = {}
    for key, rx in _FIELD.items():
        m = rx.search(text)
        out[key] = float(m.group(1)) if m else None
    if out['cwnd'] is None:
        return None
    out['cwnd'] = int(out['cwnd'])
    out['mss'] = int(out['mss']) if out['mss'] is not None else None
    out['bytes_acked'] = int(out['bytes_acked'] or 0)

    # Optional BBR state: bbr:(bw:48.5Mbps,mrtt:20.1,pacing_gain:1.25,cwnd_gain:2)
    out['bw'] = out['mrtt'] = out['pacing_gain'] = None
    m = _BBR_RE.search(text)
    if m:
        for kv in m.group(1).split(','):
            k, _, v = kv.partition(':')
            if k == 'bw':
                out['bw'] = _rate_to_mbps(v)          # Mbps
            elif k == 'mrtt':
                out['mrtt'] = float(v)                # ms
            elif k == 'pacing_gain':
                out['pacing_gain'] = float(v)
    return out


def _iter_samples(lines):
    """Yield (timestamp, [socket entry text, ...]) for every sample."""
    ts, sockets, current = None, [], None
    for raw in lines:
        line = raw.rstrip('\n')
        stripped = line.strip()
        if _TS_RE.match(stripped):
            if current is not None:
                sockets.append(current)
            if ts is not None:
                yield ts, sockets
            ts, sockets, current = float(stripped), [], None
        elif _STATE_RE.match(stripped):
            if current is not None:
                sockets.append(current)
            current = stripped
        elif current is not None and stripped and not stripped.startswith('State'):
            current += ' ' + stripped          # continuation (the info line)
    if current is not None:
        sockets.append(current)
    if ts is not None:
        yield ts, sockets


def parse_ss_file(filepath):
    """Parse one `ss -tin` sampler file.

    For every timestamp, all socket entries are parsed and only the one with
    the largest bytes_acked is kept: iperf3's data connection (the control
    connection on the same port barely moves any bytes). Samples with no
    usable socket (before the connection opens / after it closes) are
    skipped, but t is always relative to the FIRST timestamp in the file.

    Returns a list of dicts, one per sample, with keys:
        t            seconds since the first timestamp in the file
        ts           absolute timestamp (to align snd0 / snd1 traces)
        cwnd         packets
        rtt          smoothed RTT, ms
        mss          bytes
        bytes_acked  bytes
        bw           BBR bottleneck-bandwidth estimate, Mbps (None if not BBR)
        mrtt         BBR min-RTT estimate, ms (None if not BBR)
        pacing_gain  BBR pacing gain (None if not BBR)
    """
    with open(filepath) as f:
        samples = list(_iter_samples(f))
    if not samples:
        return []
    t0 = samples[0][0]
    rows = []
    for ts, entries in samples:
        parsed = [p for p in (_parse_socket(e) for e in entries) if p]
        if not parsed:
            continue
        best = max(parsed, key=lambda p: p['bytes_acked'])
        best['t'] = ts - t0
        best['ts'] = ts
        rows.append(best)
    return rows


# ---------------------------------------------------------------------------
# iperf3 -J files
# ---------------------------------------------------------------------------

def parse_iperf_json(filepath, warmup_s=5.0):
    """Parse one iperf3 -J log.

    Returns a dict:
        start_ts    iperf3 test-start epoch time in seconds (None if absent)
        t            list of interval start times, s
        t_end        list of interval end times, s
        mbps         list of per-interval throughput, Mbps
                     (intervals[*].sum.bits_per_second, sender side)
        x            steady-state throughput, Mbps: mean of the intervals
                     whose start is >= warmup_s (skips slow start)
        retx         list of per-interval retransmits (intervals[*].sum.retransmits)
        retransmits  end.sum_sent.retransmits (whole run)
        retransmits_steady  retransmits in intervals starting at >= warmup_s
        rcv_mbps     end.sum_received.bits_per_second in Mbps (receiver line)
        cc           congestion control reported by iperf3, if present

    Raises ValueError if iperf3 reported an error or there are no intervals
    after the warm-up.
    """
    with open(filepath) as f:
        d = json.load(f)
    if 'error' in d:
        raise ValueError(f'{filepath}: iperf3 error: {d["error"]}')

    t, t_end, mbps, retx = [], [], [], []
    for iv in d.get('intervals', []):
        s = iv['sum']
        if s.get('omitted'):
            continue
        t.append(s['start'])
        t_end.append(s['end'])
        mbps.append(s['bits_per_second'] / 1e6)
        retx.append(s.get('retransmits', 0))

    steady = [m for start, m in zip(t, mbps) if start >= warmup_s]
    if not steady:
        raise ValueError(f'{filepath}: no intervals start at >= {warmup_s} s')

    end = d.get('end', {})
    stamp = d.get('start', {}).get('timestamp', {})
    start_ts = stamp.get('timemillisecs')
    if start_ts is not None:
        start_ts = float(start_ts) / 1000
    elif stamp.get('timesecs') is not None:
        start_ts = float(stamp['timesecs'])
    return dict(
        t=t, t_end=t_end, mbps=mbps, retx=retx,
        start_ts=start_ts,
        x=statistics.fmean(steady),
        retransmits=end.get('sum_sent', {}).get('retransmits'),
        retransmits_steady=sum(r for start, r in zip(t, retx) if start >= warmup_s),
        rcv_mbps=end.get('sum_received', {}).get('bits_per_second', 0) / 1e6,
        cc=end.get('sender_tcp_congestion'),
    )


# ---------------------------------------------------------------------------
# File naming: <exp>_<setting>_<alg>_t<trial>[_snd0|_snd1][_ss].{txt,json}
# ---------------------------------------------------------------------------

_NAME_RE = re.compile(r'^(?P<exp>e\d+)_(?P<setting>[^_]+)_(?P<alg>[^_]+)'
                      r'_t(?P<trial>\d+)(?:_(?P<flow>snd\d))?(?P<ss>_ss)?'
                      r'\.(?:txt|json)$')


def parse_trial_name(filename):
    """'e3_d40_reno_t2_snd1.json' ->
    {'exp': 'e3', 'setting': 'd40', 'alg': 'reno', 'trial': 2,
     'flow': 'snd1', 'kind': 'json'}.  Returns None if the name doesn't fit."""
    m = _NAME_RE.match(os.path.basename(filename))
    if not m:
        return None
    g = m.groupdict()
    return dict(exp=g['exp'], setting=g['setting'], alg=g['alg'],
                trial=int(g['trial']), flow=g['flow'],
                kind='ss' if g['ss'] else 'json')


def list_trials(exp_dir):
    """Index every data file in exp_dir by name.

    Returns a list of dicts like parse_trial_name()'s, plus 'path', sorted
    by (setting, alg, trial, flow, kind)."""
    out = []
    for fn in os.listdir(exp_dir):
        info = parse_trial_name(fn)
        if info:
            info['path'] = os.path.join(exp_dir, fn)
            out.append(info)
    out.sort(key=lambda r: (r['setting'], r['alg'], r['trial'],
                            r['flow'] or '', r['kind']))
    return out


def mean_std(values):
    """(mean, sample std) of a list; std is 0 for a single value."""
    values = list(values)
    if not values:
        return float('nan'), float('nan')
    return statistics.fmean(values), (statistics.stdev(values) if len(values) > 1 else 0.0)


def to_dataframe(rows):
    """Convert a list of row dicts to a pandas DataFrame (pandas optional)."""
    import pandas as pd
    return pd.DataFrame(rows)


if __name__ == '__main__':
    import sys
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    for path in sys.argv[1:]:
        if path.endswith('.json'):
            r = parse_iperf_json(path)
            print(f'{path}: x = {r["x"]:.2f} Mbps (receiver {r["rcv_mbps"]:.2f}), '
                  f'retransmits = {r["retransmits"]}, {len(r["t"])} intervals')
        else:
            rows = parse_ss_file(path)
            if not rows:
                print(f'{path}: no samples')
                continue
            rtts = [r['rtt'] for r in rows if r['rtt'] is not None]
            print(f'{path}: {len(rows)} samples over {rows[-1]["t"]:.1f} s, '
                  f'max cwnd = {max(r["cwnd"] for r in rows)} pkts, '
                  f'mean rtt = {statistics.fmean(rtts):.1f} ms, '
                  f'mss = {rows[-1]["mss"]}')
