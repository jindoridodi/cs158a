"""Analyze BBR and CUBIC throughput sharing across buffer sizes."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from analysis.paired import ROOT, TRIALS, jain, load_flow
from utils.parser import mean_std

BUFFERS = (0.1, 1, 4)


def main():
    results, summaries = {}, {}
    for buf in BUFFERS:
        setting = f'b{buf:g}'
        results[buf] = []
        for trial in TRIALS:
            bbr = load_flow('e4', setting, 'bbr', trial, 'snd0')['json']['x']
            cubic = load_flow('e4', setting, 'cubic', trial, 'snd1')['json']['x']
            total = bbr + cubic
            # Normalize within each trial before summarizing, so high-throughput trials do not dominate.
            results[buf].append(dict(bbr=bbr / total, cubic=cubic / total,
                                     jain=jain(bbr, cubic)))
        rows = results[buf]
        summaries[buf] = {key: mean_std(row[key] for row in rows)
                           for key in ('bbr', 'cubic', 'jain')}
        print(f'E4 buffer {buf:g} BDP: '
              f'BBR share {summaries[buf]["bbr"][0]:.3f} ± {summaries[buf]["bbr"][1]:.3f}; '
              f'CUBIC share {summaries[buf]["cubic"][0]:.3f} ± {summaries[buf]["cubic"][1]:.3f}; '
              f'Jain {summaries[buf]["jain"][0]:.3f} ± {summaries[buf]["jain"][1]:.3f}')

    colors = {'bbr': 'tab:blue', 'cubic': 'tab:orange', 'jain': 'tab:green'}
    fig, (share_ax, jain_ax) = plt.subplots(1, 2, figsize=(10, 4.8), layout='constrained')
    for key, label in (('bbr', 'BBR (snd0)'), ('cubic', 'CUBIC (snd1)')):
        means = [summaries[b][key][0] for b in BUFFERS]
        stds = [summaries[b][key][1] for b in BUFFERS]
        share_ax.errorbar(BUFFERS, means, yerr=stds, marker='o', capsize=4,
                          color=colors[key], label=f'{label}, mean ± SD (n=5)')
    means = [summaries[b]['jain'][0] for b in BUFFERS]
    stds = [summaries[b]['jain'][1] for b in BUFFERS]
    jain_ax.errorbar(BUFFERS, means, yerr=stds, marker='o', capsize=4,
                     color=colors['jain'], label='Mean ± SD (n=5)')
    share_ax.set(xlabel='Bottleneck buffer (BDP)', ylabel='Throughput share (fraction)',
                 ylim=(0, 1), title='Per-flow throughput share')
    jain_ax.set(xlabel='Bottleneck buffer (BDP)', ylabel="Jain's fairness index (dimensionless)",
                ylim=(0.45, 1.02), title='Two-flow fairness')
    for ax in (share_ax, jain_ax):
        ax.set_xscale('log')
        ax.set_xticks(BUFFERS, labels=('0.1', '1', '4'))
        ax.grid(True, alpha=0.25)
        ax.legend(fontsize=8)
    fig.suptitle('E4: BBR versus CUBIC across buffer sizes')
    ROOT.joinpath('plots').mkdir(exist_ok=True)
    fig.savefig(ROOT / 'plots' / 'e4_buffer_shares_fairness.png', dpi=160)
    plt.close(fig)


if __name__ == '__main__':
    main()
