"""Shared loading and time alignment for two-flow experiment analyses."""
import math
from pathlib import Path

from utils.parser import parse_iperf_json, parse_ss_file, parse_trial_name

ROOT = Path(__file__).resolve().parents[1]
TRIALS = range(1, 6)
ALGORITHMS = ('reno', 'cubic', 'bbr')


def load_flow(exp, setting, alg, trial, flow):
    stem = f'{exp}_{setting}_{alg}_t{trial}_{flow}'
    json_path = ROOT / 'data' / exp / f'{stem}.json'
    ss_path = ROOT / 'data' / exp / f'{stem}_ss.txt'
    for path, kind in ((json_path, 'json'), (ss_path, 'ss')):
        info = parse_trial_name(path.name)
        expected = (exp, setting, alg, trial, flow, kind)
        actual = tuple(info[k] for k in ('exp', 'setting', 'alg', 'trial', 'flow', 'kind')) if info else None
        if actual != expected:
            raise ValueError(f'{path}: filename metadata {actual!r} does not match {expected!r}')
        if not path.is_file():
            raise FileNotFoundError(f'missing trial output: {path}')

    result = parse_iperf_json(json_path)
    samples = parse_ss_file(ss_path)
    if result['start_ts'] is None:
        raise ValueError(f'{json_path}: missing iperf3 start timestamp needed to align flows')
    if result['cc'] and result['cc'] != alg:
        raise ValueError(f'{json_path}: expected {alg}, got {result["cc"]}')
    if not samples or not any(row['rtt'] is not None for row in samples):
        raise ValueError(f'{ss_path}: no usable RTT samples')
    return dict(json=result, samples=samples)


def align_throughput(flow0, flow1, interval_s=0.5, warmup_s=5.0):
    """Rebin both iperf traces on common absolute-time bins by overlap."""
    a, b = flow0['json'], flow1['json']
    # Start after both flows have begun, and stop with the first one to end.
    origin = max(a['start_ts'], b['start_ts'])
    start = origin + warmup_s
    end = min(a['start_ts'] + a['t_end'][-1], b['start_ts'] + b['t_end'][-1])
    count = math.floor((end - start + 1e-9) / interval_s)
    if count < 10:
        raise ValueError('paired flows have fewer than ten complete post-warmup intervals')

    def average_in_bin(result, bin_start, bin_end):
        weighted, covered = 0.0, 0.0
        # iperf intervals may straddle bin edges; weight each rate by its overlap.
        for left, right, mbps in zip(result['t'], result['t_end'], result['mbps']):
            overlap = max(0.0, min(bin_end, result['start_ts'] + right)
                          - max(bin_start, result['start_ts'] + left))
            weighted += overlap * mbps
            covered += overlap
        width = bin_end - bin_start
        if covered < width * 0.98:
            raise ValueError(f'iperf intervals cover only {covered:.3f}s of a {width:.3f}s aligned bin')
        return weighted / covered

    times, rates0, rates1 = [], [], []
    for i in range(count):
        left = start + i * interval_s
        right = left + interval_s
        rates0.append(average_in_bin(a, left, right))
        rates1.append(average_in_bin(b, left, right))
        times.append((left + right) / 2 - origin)
    return times, rates0, rates1


def jain(x0, x1):
    total = x0 + x1
    return total * total / (2 * (x0 * x0 + x1 * x1)) if total else 0.0


def sliding_jain(times, rates0, rates1, window_intervals=10):
    """Jain index from each flow's mean rate in each 10-interval window."""
    out_t, out_j = [], []
    for end in range(window_intervals - 1, len(times)):
        start = end - window_intervals + 1
        mean0 = sum(rates0[start:end + 1]) / window_intervals
        mean1 = sum(rates1[start:end + 1]) / window_intervals
        out_t.append((times[start] + times[end]) / 2)
        out_j.append(jain(mean0, mean1))
    return out_t, out_j
