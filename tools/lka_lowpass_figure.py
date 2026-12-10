#!/usr/bin/env python3
"""Figure for docs/lka/starpilot_lowpass_and_settings.md: simulated steering command and wheel motion per option, relative to the current setup.

Run: python tools/lka_lowpass_figure.py [--out img]   (reads data/summaries/lka_lowpass_and_settings.json)
"""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OPTIONS = [
  ('smoothing_30_lowpass_0_lanecentering_0', 'Highway Smoothing 30 %'),
  ('smoothing_50_lowpass_0_lanecentering_0', 'Highway Smoothing 50 %'),
  ('smoothing_0_lowpass_0_lanecentering_1', 'Lane Centering on'),
  ('smoothing_0_lowpass_1_lanecentering_0', '1 Hz low-pass (patch)'),
  ('smoothing_30_lowpass_1_lanecentering_0', 'low-pass + smoothing 30 %'),
  ('smoothing_50_lowpass_1_lanecentering_0', 'low-pass + smoothing 50 %'),
]


def main():
  ap = argparse.ArgumentParser()
  ap.add_argument('--out', default=str(ROOT / 'img'))
  args = ap.parse_args()
  d = json.load(open(ROOT / 'data/summaries/lka_lowpass_and_settings.json'))['lateral']['v24']
  fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), sharey=True)
  y = list(range(len(OPTIONS)))[::-1]
  for ax, metric, title in ((axes[0], 'command', 'steering command, 1-5 Hz'), (axes[1], 'wheel', 'steering wheel motion, 1-5 Hz')):
    for yi, (key, _) in zip(y, OPTIONS):
      c = d[key]
      v, (lo, hi) = c[f'{metric}_ratio'], c[f'{metric}_ci90']
      color = '#2a7ab9' if 'lowpass_1' in key else '#9a9a9a'
      ax.barh(yi, v - 1, left=1, color=color, height=0.6)
      ax.plot([lo, hi], [yi, yi], color='black', lw=1.2)
      ax.text(min(v, lo) - 0.01, yi, f'×{v:.2f}', va='center', ha='right', fontsize=9)
    ax.axvline(1, color='black', lw=0.8)
    ax.set_xlim(0.6, 1.1)
    ax.set_title(title, fontsize=11)
    ax.set_xlabel('relative to the current setup (lower = calmer)')
    ax.spines[['top', 'right']].set_visible(False)
  axes[0].set_yticks(y, [label for _, label in OPTIONS])
  fig.suptitle('Closed-loop simulation, RAV4 LKA on StarPilot 7.0.3, hands-off windows at >= 24 m/s (90 % CI)', fontsize=11)
  fig.tight_layout()
  Path(args.out).mkdir(parents=True, exist_ok=True)
  fig.savefig(Path(args.out) / 'lka_lowpass_options.png', dpi=130)
  print('wrote', Path(args.out) / 'lka_lowpass_options.png')


if __name__ == '__main__':
  main()
