#!/usr/bin/env python3
"""Automated trial runner for the congestion-control study.

It runs exactly the handout's "one trial = two commands" procedure through
the Mininet API instead of typing it at the mininet> prompt:

  1. start the ss -tin sampler on every sender (timeout duration+5 s, ~10 ms)
  2. start iperf3 -c ... -C <alg> -t <duration> -i 0.5 -J on every sender
  3. wait for iperf3 to finish, then cool down so the sampler exits

Files go to data/<exp>/ and are named <exp>_<setting>_<alg>_t<trial>
(+ _snd0 / _snd1 for the two-flow experiments E3 and E4), e.g.
    data/e1/e1_b1_reno_t1_ss.txt   data/e1/e1_b1_reno_t1.json
    data/e4/e4_b0.1_bbr_t3_snd0.json   data/e4/e4_b0.1_cubic_t3_snd1.json

One fresh network is built per setting (the topology options change between
settings) and reused for all algorithms and trials of that setting.

Usage (on the Linux VM, from this directory):
    sudo python3 run_experiments.py --exp validation
    sudo python3 run_experiments.py --exp e1 --trials 5
    sudo python3 run_experiments.py --exp e2 --values 0.1 4 --algs bbr
    sudo python3 run_experiments.py --exp e4 --resume      # skip finished trials
    python3 run_experiments.py --exp e5 --dry-run          # list trials, no root needed
"""
import argparse
import os
import re
import shlex
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(HERE, 'data')
sys.path.insert(0, HERE)

from utils.parser import parse_iperf_json, parse_ss_file  # noqa: E402

# ---------------------------------------------------------------------------
# Experiment definitions (from the handout)
# ---------------------------------------------------------------------------

# Topology options shared by every experiment unless overridden.
BASE = dict(bw=50, delay='10ms', delay1=None, buf=1, loss=0)

ALGS = ['reno', 'cubic', 'bbr']

# flows:  1 = snd0 only; 2 = snd0 and snd1 at the same time
# vary:   the dumbbell option this experiment sweeps (also names the setting)
# values: the values swept
# algs:   single-flow -> one algorithm per run
#         two-flow    -> (snd0 alg, snd1 alg) per run
EXPERIMENTS = {
    'e1': dict(flows=1, vary='buf', values=[1], algs=ALGS),
    'e2': dict(flows=1, vary='buf', values=[0.1, 1, 4], algs=ALGS),
    'e3': dict(flows=2, vary='delay1', values=['40ms'],
               algs=[(a, a) for a in ALGS]),
    'e4': dict(flows=2, vary='buf', values=[0.1, 1, 4],
               algs=[('bbr', 'cubic')]),
    'e5': dict(flows=1, vary='loss', values=[0.01, 0.1, 0.5, 1, 2], algs=ALGS),
    # 'e6': your own experiment. Add an entry here once it is designed.
}

SETTING_PREFIX = {'buf': 'b', 'delay1': 'd', 'loss': 'l'}

PORT = 5201
SAMPLE_SLEEP = 0.01   # s between ss samples
SAMPLER_SLACK = 5     # s the sampler outlives the flow (65 s for a 60 s flow)


def delay_ms(delay):
    """'40ms' -> 40.0, '0.04s' -> 40.0, '500us' -> 0.5. Kept here (not imported
    from dumbbell.py) so --dry-run works on machines without Mininet."""
    m = re.fullmatch(r'\s*([0-9]*\.?[0-9]+)\s*(us|ms|s)?\s*', str(delay))
    if not m:
        raise ValueError(f'cannot parse delay {delay!r}')
    return float(m.group(1)) * {'us': 1e-3, 'ms': 1.0, 's': 1e3}[m.group(2) or 'ms']


def setting_name(vary, value):
    """b<buf>, d<delay1 in ms>, or l<loss>: e.g. b0.1, d40, l0.01."""
    if vary == 'delay1':
        value = delay_ms(value)
    return f'{SETTING_PREFIX[vary]}{float(value):g}'


def coerce_value(vary, text):
    """CLI --values come in as strings; buf/loss are numbers, delay1 a delay."""
    if vary == 'delay1':
        return text if re.search(r'[a-z]', text) else f'{text}ms'
    return float(text)


def parse_alg_arg(text, flows):
    """'reno' -> 'reno' (1 flow) or ('reno', 'reno') (2 flows);
    'bbr:cubic' -> ('bbr', 'cubic')."""
    parts = text.split(':')
    for p in parts:
        if p not in ALGS:
            raise argparse.ArgumentTypeError(f'unknown algorithm {p!r}')
    if flows == 1:
        if len(parts) != 1:
            raise argparse.ArgumentTypeError('single-flow experiment: give one algorithm')
        return parts[0]
    return (parts[0], parts[0]) if len(parts) == 1 else (parts[0], parts[1])


def flow_specs(exp, setting, algs, trial, flows, out_dir):
    """One dict per flow: who sends where, with which algorithm, into which files."""
    specs = []
    for i in range(flows):
        alg = algs if flows == 1 else algs[i]
        base = f'{exp}_{setting}_{alg}_t{trial}' + (f'_snd{i}' if flows == 2 else '')
        specs.append(dict(snd=f'snd{i}', dst=f'10.0.0.{101 + i}', alg=alg,
                          json=os.path.join(out_dir, base + '.json'),
                          ss=os.path.join(out_dir, base + '_ss.txt')))
    return specs


# ---------------------------------------------------------------------------
# Running one trial
# ---------------------------------------------------------------------------

def start_sampler(host, dst, path, duration):
    """Line 1 of the handout's trial: background ss -tin sampler."""
    loop = (f'while :; do date +%s.%N; ss -tin dst {dst}:{PORT}; '
            f'sleep {SAMPLE_SLEEP}; done > {shlex.quote(path)}')
    return host.popen(['timeout', str(duration + SAMPLER_SLACK), 'sh', '-c', loop],
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def start_flow(host, dst, alg, path, duration):
    """Line 2 of the handout's trial: a timed iperf3 flow logging JSON."""
    return host.popen(['iperf3', '-c', dst, '-C', alg, '-t', str(duration),
                       '-i', '0.5', '-J', '--logfile', path],
                      stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def kill_all(procs):
    for p in procs:
        if p.poll() is None:
            p.terminate()
    for p in procs:
        try:
            p.wait(timeout=3)
        except subprocess.TimeoutExpired:
            p.kill()


def run_trial(net, specs, duration, cooldown):
    """Run one (single- or two-flow) trial. Returns a list of problems
    (empty on success). On any exception, including Ctrl-C, the trial's
    processes are killed and its partial files deleted before re-raising."""
    paths = [s[k] for s in specs for k in ('json', 'ss')]
    for p in paths:          # iperf3 --logfile APPENDS, so start from scratch
        if os.path.exists(p):
            os.remove(p)

    samplers, clients = [], []
    try:
        # Samplers first, or slow start is missed.
        for s in specs:
            samplers.append(start_sampler(net.get(s['snd']), s['dst'], s['ss'], duration))
        # Then all flows "at once" (snd1 first, as in the handout's E3 commands).
        for s in reversed(specs):
            clients.append(start_flow(net.get(s['snd']), s['dst'], s['alg'],
                                      s['json'], duration))

        problems = []
        for c in clients:
            _, err = c.communicate(timeout=duration + 30)
            if c.returncode != 0:
                problems.append(f'iperf3 exited {c.returncode}: '
                                f'{err.decode(errors="replace").strip()}')

        time.sleep(cooldown)                 # let the sampler hit its timeout
        for p in samplers:
            try:
                p.wait(timeout=SAMPLER_SLACK + 5)
            except subprocess.TimeoutExpired:
                p.kill()
                problems.append('sampler did not exit on its own; killed')
    except BaseException:
        kill_all(samplers + clients)
        os.system("pkill -f 'while :; do date' 2>/dev/null")
        for p in paths:
            if os.path.exists(p):
                os.remove(p)
        raise

    problems += check_outputs(specs)
    fix_ownership(paths)
    return problems


def check_outputs(specs):
    """Sanity-check what the trial wrote using the shared parser."""
    problems = []
    for s in specs:
        try:
            r = parse_iperf_json(s['json'])
            if r['cc'] and r['cc'] != s['alg']:
                problems.append(f'{s["snd"]}: iperf3 used {r["cc"]}, not {s["alg"]}')
        except (OSError, ValueError) as e:
            problems.append(f'{s["snd"]} json: {e}')
        try:
            if not parse_ss_file(s['ss']):
                problems.append(f'{s["snd"]} sampler file has no samples')
        except OSError as e:
            problems.append(f'{s["snd"]} sampler: {e}')
    return problems


def trial_done(specs):
    """--resume: a trial is done if every flow's JSON parses and its ss file exists."""
    try:
        for s in specs:
            parse_iperf_json(s['json'])
            if not os.path.getsize(s['ss']):
                return False
        return True
    except (OSError, ValueError):
        return False


def fix_ownership(paths):
    """Files are created as root under sudo; give them back to the real user.
    Best effort: shared folders such as a `multipass mount` (sshfs) refuse
    chown, and there the files already belong to the host user anyway."""
    uid, gid = os.environ.get('SUDO_UID'), os.environ.get('SUDO_GID')
    if uid is None:
        return
    for p in paths:
        try:
            os.chown(p, int(uid), int(gid))
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Validation (handout "Validation" section)
# ---------------------------------------------------------------------------

def run_validation(topo_opts, verbose):
    """Build the default network and record tc, ping, iperf3 and environment
    info in data/validation/."""
    from dumbbell import build_net, stop_net
    out = os.path.join(DATA_DIR, 'validation')
    os.makedirs(out, exist_ok=True)

    def save(name, text):
        path = os.path.join(out, name)
        with open(path, 'w') as f:
            f.write(text)
        fix_ownership([path])
        return text

    save('env.txt', subprocess.run(
        'echo "uname -r: $(uname -r)"; echo "nproc: $(nproc)"; '
        'lscpu | grep -E "Model name|^CPU\\(s\\)"; free -h | head -2; '
        'cat /etc/os-release | grep PRETTY_NAME; '
        'sysctl net.ipv4.tcp_available_congestion_control',
        shell=True, capture_output=True, text=True).stdout)

    net, info = build_net(**topo_opts, verbose=True)
    try:
        snd0, s1 = net.get('snd0'), net.get('s1')
        tc = save('tc_s1-eth1.txt', s1.cmd('tc qdisc show dev s1-eth1'))
        ping = save('ping.txt', snd0.cmd('ping -c 10 10.0.0.101'))
        print('*** iperf3 cubic, 30 s ...')
        iperf = save('iperf3_cubic.txt', snd0.cmd('iperf3 -c 10.0.0.101 -C cubic -t 30'))
    finally:
        stop_net(net)

    # Summarise against the expectations in the handout.
    m = re.search(r'netem.*?limit (\d+)', tc)
    print(f'netem limit: {m.group(1) if m else "?"} pkts (expected {info["q_pkts"]})')
    rtts = [float(x) for x in re.findall(r'time=([\d.]+) ms', ping)][1:]   # skip ARP
    if rtts:
        print(f'ping RTT (excluding first): min {min(rtts):.2f} / '
              f'avg {sum(rtts) / len(rtts):.2f} / max {max(rtts):.2f} ms '
              f'(configured RTT_min {info["rtt_min_s"] * 1000:.0f} ms)')
    rcv = re.findall(r'([\d.]+) Mbits/sec.*receiver', iperf)
    print(f'iperf3 receiver: {rcv[-1] if rcv else "?"} Mbps '
          f'(expected ~47-48 for --bw {info["bw"]:g})')
    print(f'Raw output saved in {out}/')


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def check_algorithms(needed):
    subprocess.run(['modprobe', 'tcp_bbr'], stderr=subprocess.DEVNULL)
    with open('/proc/sys/net/ipv4/tcp_available_congestion_control') as f:
        available = f.read().split()
    missing = sorted(set(needed) - set(available))
    if missing:
        sys.exit(f'congestion control not available: {missing} (have {available})')


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--exp', required=True, choices=sorted(EXPERIMENTS) + ['validation'])
    p.add_argument('--trials', type=int, default=5, help='trials per configuration (default 5)')
    p.add_argument('--start-trial', type=int, default=1,
                   help='first trial number, e.g. 3 to run t3..t<trials+2> (default 1)')
    p.add_argument('--values', nargs='+',
                   help="override the swept values, e.g. --values 0.1 4 (E2) or 80ms (E3)")
    p.add_argument('--algs', nargs='+',
                   help="override algorithms; two-flow runs take 'snd0:snd1', e.g. bbr:cubic")
    p.add_argument('--bw', type=float, default=BASE['bw'], help='Mbps (default 50)')
    p.add_argument('--delay', default=BASE['delay'], help="snd0 one-way delay (default 10ms)")
    p.add_argument('--duration', type=int, default=60, help='flow length in s (default 60)')
    p.add_argument('--cooldown', type=float, default=5, help='s to wait after each flow (default 5)')
    p.add_argument('--resume', action='store_true', help='skip trials whose files are complete')
    p.add_argument('--dry-run', action='store_true', help='print the trial plan and exit')
    p.add_argument('-v', '--verbose', action='store_true', help='show Mininet info logs')
    a = p.parse_args()

    if a.exp == 'validation':
        if os.geteuid() != 0:
            sys.exit('run with sudo')
        from mininet.log import setLogLevel
        setLogLevel('info' if a.verbose else 'warning')
        run_validation(dict(BASE, bw=a.bw, delay=a.delay), a.verbose)
        return

    cfg = EXPERIMENTS[a.exp]
    flows, vary = cfg['flows'], cfg['vary']
    values = [coerce_value(vary, v) for v in a.values] if a.values else cfg['values']
    algs = [parse_alg_arg(x, flows) for x in a.algs] if a.algs else cfg['algs']
    trials = range(a.start_trial, a.start_trial + a.trials)
    out_dir = os.path.join(DATA_DIR, a.exp)

    plan = []   # (topology options, setting name, [(algs, trial, specs), ...])
    for v in values:
        opts = dict(BASE, bw=a.bw, delay=a.delay, **{vary: v})
        name = setting_name(vary, v)
        runs = [(al, t, flow_specs(a.exp, name, al, t, flows, out_dir))
                for al in algs for t in trials]
        plan.append((opts, name, runs))

    n = sum(len(r) for _, _, r in plan)
    print(f'{a.exp}: {n} trials, ~{n * (a.duration + a.cooldown + 3) / 60:.0f} min')
    if a.dry_run:
        for opts, name, runs in plan:
            print(f'  [{name}] {opts}')
            for _, _, specs in runs:
                print('    ' + '  '.join(os.path.basename(s['json']) for s in specs))
        return

    if os.geteuid() != 0:
        sys.exit('run with sudo (or use --dry-run)')
    from mininet.log import setLogLevel
    from dumbbell import build_net, stop_net
    setLogLevel('info' if a.verbose else 'warning')
    check_algorithms({x for al in algs for x in ([al] if flows == 1 else al)})
    os.makedirs(out_dir, exist_ok=True)

    failures, done = [], 0
    try:
        for opts, name, runs in plan:
            print(f'\n=== {a.exp} [{name}] {opts}')
            net, _ = build_net(**opts)
            try:
                for al, t, specs in runs:
                    done += 1
                    label = f'{a.exp}_{name}_{al if flows == 1 else ":".join(al)}_t{t}'
                    if a.resume and trial_done(specs):
                        print(f'[{done}/{n}] {label}: already done, skipping')
                        continue
                    print(f'[{done}/{n}] {label} ...', end=' ', flush=True)
                    problems = run_trial(net, specs, a.duration, a.cooldown)
                    if problems:
                        print('PROBLEM')
                        for msg in problems:
                            print(f'      {msg}')
                        failures.append((label, problems))
                    else:
                        xs = [parse_iperf_json(s['json'])['x'] for s in specs]
                        print('ok  x = ' + ' / '.join(f'{x:.1f}' for x in xs) + ' Mbps')
            finally:
                stop_net(net)
    except KeyboardInterrupt:
        print('\nInterrupted: partial files of the current trial were removed. '
              'Re-run with --resume to continue.')
        sys.exit(130)

    print(f'\nFinished {a.exp}: {n - len(failures)}/{n} trials ok. Data in {out_dir}/')
    for label, problems in failures:
        print(f'  FAILED {label}: {"; ".join(problems)}')
    sys.exit(1 if failures else 0)


if __name__ == '__main__':
    main()
