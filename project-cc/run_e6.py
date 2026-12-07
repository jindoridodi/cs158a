#!/usr/bin/env python3
"""Collect E6 trials: 1, 2, and 4 simultaneous Reno flows.

Run inside the Linux VM from the project root:

    sudo python3 run_e6.py

Use --trials 1 for a short smoke run or --resume to keep valid existing files.
"""
import argparse
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(HERE, "data", "e6")
sys.path.insert(0, HERE)

from utils.parser import parse_iperf_json  # noqa: E402


def flow_plan(n):
    # Each iperf3 server handles one test at a time. For n=4, two clients
    # connect to each receiver on separate ports.
    plans = []
    for flow in range(1, n + 1):
        sender_index = 0 if flow <= (n + 1) // 2 else 1
        if n == 4:
            port = 5201 if flow in (1, 2) else 5202
            sender_index = 0 if flow in (1, 3) else 1
        else:
            port = 5201
        plans.append(
            {
                "flow": flow,
                "sender": f"snd{sender_index}",
                "destination": f"10.0.0.{101 + sender_index}",
                "port": port,
                "path": os.path.join(
                    DATA_DIR, f"e6_n{n}_reno_t{{trial}}_f{flow}.json"
                ),
            }
        )
    return plans


def trial_is_complete(n, trial):
    for spec in flow_plan(n):
        path = spec["path"].format(trial=trial)
        try:
            parse_iperf_json(path)
        except (OSError, ValueError):
            return False
    return True


def run_trial(net, n, trial):
    specs = flow_plan(n)
    procs = []
    for spec in specs:
        path = spec["path"].format(trial=trial)
        if os.path.exists(path):
            os.remove(path)
        command = [
            "iperf3", "-c", spec["destination"], "-p", str(spec["port"]),
            "-C", "reno", "-t", "60", "-i", "0.5", "-J",
            "--logfile", path,
        ]
        procs.append(net.get(spec["sender"]).popen(
            command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE
        ))

    failures = []
    try:
        for spec, proc in zip(specs, procs):
            _, stderr = proc.communicate(timeout=95)
            if proc.returncode:
                failures.append(
                    f"flow {spec['flow']} exited {proc.returncode}: "
                    f"{stderr.decode(errors='replace').strip()}"
                )
        if failures:
            raise RuntimeError("; ".join(failures))
        for spec in specs:
            path = spec["path"].format(trial=trial)
            report = parse_iperf_json(path)
            if report.get("cc") and report["cc"] != "reno":
                raise RuntimeError(f"{path}: expected Reno, got {report['cc']}")
        print(f"  n={n} trial={trial}: complete", flush=True)
    except BaseException:
        # Remove partial logs so a failed trial cannot be mistaken for a resumable result.
        for proc in procs:
            if proc.poll() is None:
                proc.terminate()
        for proc in procs:
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
        for spec in specs:
            path = spec["path"].format(trial=trial)
            if os.path.exists(path):
                os.remove(path)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=5)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--duration", type=int, default=60)
    args = parser.parse_args()
    if args.duration != 60:
        parser.error("E6 requires 60-second trials")
    if args.trials < 1 or args.trials > 5:
        parser.error("--trials must be between 1 and 5")

    from dumbbell import build_net, stop_net

    os.makedirs(DATA_DIR, exist_ok=True)
    for n in (1, 2, 4):
        print(f"Starting E6 network for n={n} flows", flush=True)
        net, _ = build_net(bw=50, delay="10ms", buf=1, loss=0, verbose=True)
        try:
            if n == 4:
                # Build_net already starts default iperf3 servers on :5201.
                for receiver in ("rcv0", "rcv1"):
                    output = net.get(receiver).cmd("iperf3 -s -D -p 5202")
                    if output.strip():
                        raise RuntimeError(f"could not start server on {receiver}: {output}")
            for trial in range(1, args.trials + 1):
                if args.resume and trial_is_complete(n, trial):
                    print(f"  n={n} trial={trial}: already complete", flush=True)
                    continue
                run_trial(net, n, trial)
                time.sleep(2)
        finally:
            stop_net(net)


if __name__ == "__main__":
    main()
