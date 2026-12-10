#!/usr/bin/env python3
"""Figure for docs/longitudinal/closing_on_a_slower_lead.md from data/summaries/closing_lead.json.

  python tools/closing_lead_figure.py [--out img]

Writes closing_lead_options.png: per option, the change against the device build (closed-loop simulation) in the gap at the moment
the driver braked while closing on a lead, the closest gap in ordinary following, and the time spent braking at -2 m/s2 or harder.
"""
import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BLUE, GREY = "#2a78d6", "#8c8c8c"
ORDER = ["gate", "lab", "jerk07", "jerk05", "relaxed", "relaxed_lab", "relaxed_jerk05", "aggressive"]


def main():
  ap = argparse.ArgumentParser()
  ap.add_argument("--out", default=str(ROOT / "img"))
  args = ap.parse_args()
  doc = json.loads((ROOT / "data/summaries/closing_lead.json").read_text())
  tk, fo = doc["sim_takeovers"], doc["sim_following"]
  labels = [tk[a]["label"].split(" (allow")[0] for a in ORDER]
  panels = [
    ("gap when the driver braked\nwhile closing (m)", [tk[a]["brake_closing"]["d_gap_at_press_m"] for a in ORDER]),
    ("closest gap,\nordinary following (m)", [fo[a]["random"]["d_closest_gap_m"] for a in ORDER]),
  ]
  fig, axes = plt.subplots(1, 3, figsize=(13, 4.0), sharey=True)
  for ax, (title, vals) in zip(axes, panels):
    for i, (est, lo, hi) in enumerate(vals):
      ax.plot([lo, hi], [i, i], color=BLUE, lw=2)
      ax.plot(est, i, "o", color=BLUE)
    ax.axvline(0, color=GREY, lw=0.8)
    ax.set_title(title, fontsize=8)
  ax = axes[2]
  for i, a in enumerate(ORDER):
    for kind, mk in (("trigger", "o"), ("random", "s")):
      base, arm = fo[a][kind]["s_le2_per_h"]
      ax.plot(100 * (arm - base) / base, i, mk, color=BLUE if kind == "trigger" else GREY,
              label=("approach windows" if kind == "trigger" else "random following") if i == 0 else None)
  ax.axvline(0, color=GREY, lw=0.8)
  ax.set_title("time braking at -2 m/s2\nor harder (%)", fontsize=8)
  ax.legend(fontsize=7, loc="upper left", bbox_to_anchor=(1.0, 1.0))
  axes[0].set_yticks(range(len(ORDER)), labels, fontsize=8)
  axes[0].invert_yaxis()
  fig.suptitle("Change against the device build: closed-loop simulation, one RAV4, StarPilot 18c647e1 (90 % intervals)", fontsize=9)
  fig.tight_layout()
  out = Path(args.out)
  out.mkdir(parents=True, exist_ok=True)
  fig.savefig(out / "closing_lead_options.png", dpi=130)
  print("wrote", out / "closing_lead_options.png")


if __name__ == "__main__":
  main()
