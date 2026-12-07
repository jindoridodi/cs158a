"""Analyze throughput unfairness between equal algorithms with different RTTs."""
import statistics

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from analysis.paired import ALGORITHMS, TRIALS, ROOT, align_throughput, jain, load_flow, sliding_jain
from utils.parser import mean_std


def main():
    results = {alg: [] for alg in ALGORITHMS}
    for alg in ALGORITHMS:
        for trial in TRIALS:
            f0 = load_flow('e3', 'd40', alg, trial, 'snd0')
            f1 = load_flow('e3', 'd40', alg, trial, 'snd1')
            rtts0 = [row['rtt'] for row in f0['samples'] if row['rtt'] is not None]
            rtts1 = [row['rtt'] for row in f1['samples'] if row['rtt'] is not None]
            if not rtts0 or not rtts1:
                raise ValueError(f'E3 {alg} t{trial}: missing measured RTTs')
            times, rates0, rates1 = align_throughput(f0, f1)
            jt, jv = sliding_jain(times, rates0, rates1)
            rtt0, rtt1 = statistics.fmean(rtts0), statistics.fmean(rtts1)
            results[alg].append(dict(
                rtt0=rtt0, rtt1=rtt1,
                x0=f0['json']['x'], x1=f1['json']['x'],
                retrans0=f0['json']['retransmits'], retrans1=f1['json']['retransmits'],
                rtt_ratio=rtt1 / rtt0,
                throughput_ratio=f0['json']['x'] / f1['json']['x'],
                jain_t=jt, jain=jv,
            ))

    colors = {'reno': 'tab:blue', 'cubic': 'tab:orange', 'bbr': 'tab:green'}
    fig, ax = plt.subplots(figsize=(7.2, 5.2), layout='constrained')
    all_x = [r['rtt_ratio'] for rows in results.values() for r in rows]
    lo, hi = max(0.0, min(all_x) * 0.85), max(all_x) * 1.15
    model_x = [lo + (hi - lo) * i / 200 for i in range(201)]
    ax.plot(model_x, model_x, 'k--', label='Linear model: y = x')
    ax.plot(model_x, [x * x for x in model_x], 'k:', label='Squared model: y = x²')
    for alg, rows in results.items():
        mx, sx = mean_std(r['rtt_ratio'] for r in rows)
        my, sy = mean_std(r['throughput_ratio'] for r in rows)
        ax.errorbar(mx, my, xerr=sx, yerr=sy, fmt='o', capsize=4,
                    color=colors[alg], label=f'{alg} mean ± SD (n=5)')
        ax.scatter([r['rtt_ratio'] for r in rows], [r['throughput_ratio'] for r in rows],
                   color=colors[alg], alpha=0.4, s=22)
        rtt0, rtt0_sd = mean_std(r['rtt0'] for r in rows)
        rtt1, rtt1_sd = mean_std(r['rtt1'] for r in rows)
        x0, x0_sd = mean_std(r['x0'] for r in rows)
        x1, x1_sd = mean_std(r['x1'] for r in rows)
        retx0, _ = mean_std(r['retrans0'] for r in rows)
        retx1, _ = mean_std(r['retrans1'] for r in rows)
        print(f'E3 {alg}: RTT snd0 {rtt0:.2f} ± {rtt0_sd:.2f} ms, '
              f'snd1 {rtt1:.2f} ± {rtt1_sd:.2f} ms; '
              f'x0 {x0:.2f} ± {x0_sd:.2f}, x1 {x1:.2f} ± {x1_sd:.2f} Mbps; '
              f'RTT ratio {mx:.3f} ± {sx:.3f}, throughput ratio {my:.3f} ± {sy:.3f}; '
              f'mean retransmits snd0/snd1 {retx0:.1f}/{retx1:.1f}')
    ax.set(xlabel='Measured RTT ratio, RTT₁ / RTT₀ (dimensionless)',
           ylabel='Steady-state throughput ratio, x₀ / x₁ (dimensionless)',
           title='E3: Throughput ratio versus measured RTT ratio')
    ax.grid(True, alpha=0.25)
    ax.legend(fontsize=8)
    ROOT.joinpath('plots').mkdir(exist_ok=True)
    fig.savefig(ROOT / 'plots' / 'e3_rtt_throughput_ratio.png', dpi=160)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 5), layout='constrained')
    for alg, rows in results.items():
        # Use only the shared duration so every plotted time point includes all five trials.
        length = min(len(r['jain']) for r in rows)
        times = [statistics.fmean(r['jain_t'][i] for r in rows) for i in range(length)]
        means, stds = zip(*(mean_std(r['jain'][i] for r in rows) for i in range(length)))
        ax.errorbar(times, means, yerr=stds, color=colors[alg], capsize=2,
                    errorevery=10, label=f'{alg} mean ± SD (n=5)')
        print(f'E3 {alg}: final 5 s Jain index {means[-1]:.3f} ± {stds[-1]:.3f}')
    ax.set(xlabel='Window center (s after later flow start)',
           ylabel="Jain's fairness index (dimensionless)", ylim=(0.45, 1.02),
           title="E3: Fairness over time (sliding 5 s windows)")
    ax.grid(True, alpha=0.25)
    ax.legend()
    fig.savefig(ROOT / 'plots' / 'e3_jains_fairness.png', dpi=160)
    plt.close(fig)


if __name__ == '__main__':
    main()
