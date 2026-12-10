#!/usr/bin/env python3
"""Figures for docs/longitudinal/radard_lead_dropouts.md from data/summaries/radard_dropout.json.

  python tools/radard_dropout_figures.py [--out img]

Writes radard_dropout_rates.png, radard_dropout_event_A.png and (if present) radard_dropout_event_B.png.
"""
import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BLUE, ORANGE, GREY, GREEN = "#2a78d6", "#eb6834", "#8c8c8c", "#1aa06a"


def rates(doc, out):
  rows = [r for r in doc["rates_per_long_hour"] if r["what"] in (">= 0.5 s", ">= 1 s")]
  order = ["older StarPilot builds (gate 0.35)", "StarPilot 7.0, drive day 1", "StarPilot 7.0, drive day 2", "StarPilot 7.0.3",
           "StarPilot 7.0-family, later drives only (out of sample)", "all StarPilot 7.0-family"]
  fig, axes = plt.subplots(1, 2, figsize=(11, 3.6), sharey=True)
  for ax, what in zip(axes, (">= 0.5 s", ">= 1 s")):
    for i, name in enumerate(order):
      r = next((x for x in rows if x["set"] == name and x["what"] == what), None)
      if r is None:
        continue
      lo, hi = r["ci90_lo"], r["ci90_hi"]
      if r["n"] == 0:
        hi = r.get("poisson90_hi") or hi
      ax.plot([lo, hi], [i, i], color=BLUE, lw=2)
      ax.plot(r["per_long_h"], i, "o", color=BLUE)
      ax.text(max(hi, r["per_long_h"]) + 0.3, i, f"{r['n']} in {r['long_h']:.2f} h", va="center", fontsize=8, color=GREY)
    ax.set_title(f"dropouts {what} per long-control hour (90 % CI)", fontsize=9)
    ax.set_xlim(0, 14)
  axes[0].set_yticks(range(len(order)), [o.replace(", later drives only (out of sample)", ", later drives") for o in order])
  axes[0].invert_yaxis()
  fig.tight_layout()
  fig.savefig(out / "radard_dropout_rates.png", dpi=130)
  plt.close(fig)


def _xy(rows, key):
  pts = [(r["t"], r[key]) for r in rows if r.get(key) is not None]
  return [p[0] for p in pts], [p[1] for p in pts]


def event(tl, out, name):
  lg = tl["logged"]
  t = [r["t"] for r in lg]
  fig, ax = plt.subplots(4, 1, figsize=(9, 8.5), sharex=True, gridspec_kw={"height_ratios": [2, 2, 1, 2]})
  ax[0].plot(*_xy(lg, "acc_range_m"), color=BLUE, lw=2, label="radar ACC target range (m); it moves to the next lane, see the lane hold section")
  ax[0].set_ylabel("range m")
  ax[0].legend(loc="upper right", fontsize=8)
  ax[1].plot(*_xy(lg, "camera_prob_raw"), color=GREY, lw=1, label="camera lead prob, raw")
  ax[1].plot(*_xy(lg, "camera_prob_filtered"), color=BLUE, lw=2, label="filtered (radard, 0.2 s decay)")
  ax[1].axhline(0.5, ls=":", color="k", lw=1)
  ax[1].axhline(0.7, ls="--", color=GREEN, lw=1)
  ax[1].text(t[0], 0.52, "gate 0.5", fontsize=8)
  ax[1].text(t[0], 0.72, "3 s lead hold holds below 0.7", fontsize=8, color=GREEN)
  ax[1].set_ylabel("probability")
  ax[1].set_ylim(0, 1.05)
  ax[1].legend(loc="lower right", fontsize=8)
  ax[2].step(t, [r["lead_state"] for r in lg], where="post", color="k", lw=1.5)
  ax[2].set_yticks([0, 1, 2], ["no lead", "vision only", "radar lead"])
  ax[3].plot(*_xy(lg, "accel_cmd"), color=GREY, lw=1.2, label="logged accel command (on the road)")
  rp = tl.get("replay")
  if rp:
    ax[3].plot([r["t"] for r in rp["base"]], [r["a_target"] for r in rp["base"]], color=ORANGE, lw=2, label="replay: current radard")
    ax[3].plot([r["t"] for r in rp["fix"]], [r["a_target"] for r in rp["fix"]], color=GREEN, lw=2,
               label="replay: 3 s lead hold (no lane test; follows the car leaving)")
  ax[3].plot(*_xy(lg, "acc_closing_mps"), color=BLUE, lw=1, alpha=0.6, label="ACC target relative speed (m/s)")
  ax[3].axhline(0, color="k", lw=0.6)
  ax[3].set_ylabel("m/s² · m/s")
  ax[3].legend(loc="lower left", fontsize=8)
  ax[3].set_xlabel("time from dropout start (s)")
  for a in ax:
    a.grid(alpha=0.3)
  start = 0.0
  end = next((r["t"] for r in lg if r["t"] > 0 and r["lead_state"] > 0), lg[-1]["t"])
  for a in ax:
    a.axvspan(start, end, color=ORANGE, alpha=0.12)
  fig.suptitle(tl["note"], fontsize=10)
  fig.tight_layout()
  fig.savefig(out / f"radard_dropout_event_{name}.png", dpi=130)
  plt.close(fig)


def main():
  ap = argparse.ArgumentParser()
  ap.add_argument("--out", default=str(ROOT / "img"))
  a = ap.parse_args()
  out = Path(a.out)
  out.mkdir(parents=True, exist_ok=True)
  plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "font.size": 9})
  doc = json.load(open(ROOT / "data/summaries/radard_dropout.json"))
  rates(doc, out)
  event(doc["timelines"]["A_worst"], out, "A")
  if "B_703" in doc["timelines"]:
    event(doc["timelines"]["B_703"], out, "B")


if __name__ == "__main__":
  main()
