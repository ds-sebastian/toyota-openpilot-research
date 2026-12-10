#!/usr/bin/env python3
"""Figures for docs/longitudinal/radard_lead_dropouts.md (the radard lane hold) from data/summaries/radard_lane_hold.json.

  python tools/radard_lane_hold_figures.py [--out img]

Writes radard_lane_hold_gates.png, radard_lane_hold_dropouts.png, radard_lane_hold_event_A.png and
radard_lane_hold_unnecessary_event.png.
"""
import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BLUE, ORANGE, AQUA, GREY, INK, INK2 = "#257de0", "#f47230", "#00b894", "#bdbdbd", "#191919", "#666666"
RULES = [("fixed_2m", "fixed |yRel| < 2 m", ORANGE), ("lane_lines", "model lane lines", AQUA),
         ("model_path", "model path ± half a lane", BLUE)]


def style():
  plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": GREY,
                       "axes.grid": True, "grid.color": "#eeeeee", "xtick.color": INK2, "ytick.color": INK2})


def gates(doc, out):
  rows = doc["gates"]
  fig, ax = plt.subplots(1, 2, figsize=(10, 3.6), sharey=True)
  h = 0.26
  for j, (key, title) in enumerate((("accepts_out_of_lane", "accepts a car outside ego's lane"),
                                    ("rejects_in_lane", "rejects a car in ego's lane"))):
    for k, (rk, lab, col) in enumerate(RULES):
      ys = [i + (k - 1) * h for i in range(len(rows))]
      vals = [100 * r[rk][key] for r in rows]
      ax[j].barh(ys, vals, height=h * 0.9, color=col, label=lab)
      for y, v in zip(ys, vals):
        ax[j].text(v + 0.5, y, f"{v:.1f} %", va="center", fontsize=8, color=INK)
    ax[j].set_title(title, loc="left", fontsize=9, color=INK)
    ax[j].set_xlabel("% of labelled radar-target observations")
    ax[j].grid(axis="y", visible=False)
  ax[0].set_yticks(range(len(rows)), [f"{r['group']}\n({r['labelled']:,} obs)" for r in rows])
  ax[0].invert_yaxis()
  fig.legend(*ax[0].get_legend_handles_labels(), frameon=False, loc="lower center", ncol=3, fontsize=8)
  fig.suptitle("Which lateral test tells a car in ego's lane apart (label: the path ego drove afterwards)", x=0.01, ha="left", fontsize=10)
  fig.tight_layout(rect=(0, 0.07, 1, 1))
  fig.savefig(out / "radard_lane_hold_gates.png", dpi=140)
  plt.close(fig)


def dropouts(doc, out):
  rows = doc["dropouts_by_lane"]
  fig, ax = plt.subplots(1, 2, figsize=(10, 3.4), sharey=True)
  panels = (("in_lane", "dropouts of a car in ego's lane: bridged (more is better)", "fixed_hold_bridged_s", "lane_hold_bridged_s"),
            ("out_of_lane", "dropouts of a car outside ego's lane: held (less is better)", "fixed_hold_held_s", "lane_hold_held_s"))
  for j, (key, title, fk, lk) in enumerate(panels):
    for i, r in enumerate(rows):
      d = r[key]
      for k, (v, col, lab) in enumerate(((d[fk], ORANGE, "fixed hold (2 m, 3 s, prob < 0.7)"), (d[lk], BLUE, "lane hold"))):
        ax[j].barh(i + (k - 0.5) * 0.36, 100 * v / d["base_dropout_s"], height=0.32, color=col, label=lab if i == 0 else None)
        txt = f"{v:.0f}" if v >= 1 or v == 0 else f"{v:.1f}"
        ax[j].text(100 * v / d["base_dropout_s"] + 1, i + (k - 0.5) * 0.36, f"{txt} of {d['base_dropout_s']:.0f} s", va="center", fontsize=8)
    ax[j].set_title(title, loc="left", fontsize=9, color=INK)
    ax[j].set_xlabel("% of the dropout time")
    ax[j].set_xlim(0, 100)
    ax[j].grid(axis="y", visible=False)
  ax[0].set_yticks(range(len(rows)), [f"{r['group']}\n({r['routes']} routes)" for r in rows])
  ax[0].invert_yaxis()
  fig.legend(*ax[0].get_legend_handles_labels(), frameon=False, loc="lower center", ncol=2, fontsize=8)
  fig.tight_layout(rect=(0, 0.07, 1, 1))
  fig.savefig(out / "radard_lane_hold_dropouts.png", dpi=140)
  plt.close(fig)


def event_a(doc, out):
  e = doc["event_A"]
  fig, ax = plt.subplots(2, 1, figsize=(8, 5.2), sharex=True)
  o = e["offsets"]
  t = [r["t"] for r in o]
  ax[0].axhspan(-1.6, 1.6, color="#f3f7fd")
  ax[0].plot(t, [r["held_track_offset_from_model_path_m"] for r in o], color=AQUA, lw=2, label="from the model's planned path")
  ax[0].plot(t, [r["held_track_offset_from_driven_path_m"] for r in o], color=INK2, lw=2, ls="--", label="from the path ego drove")
  ax[0].text(t[0] + 0.2, 1.0, "ego lane", color=INK2, fontsize=8)
  ax[0].set_ylabel("lead's lateral offset (m, + left)")
  ax[0].legend(frameon=False, fontsize=8, loc="lower right")
  for lab, key, col, ls in (("current radard", "current", GREY, "-"), ("hold without a lane test", "hold_without_lane_test", ORANGE, "-"),
                            ("lane hold (same as current here)", "lane_hold", BLUE, ":")):
    r = e["replay_requests"][key]
    ax[1].plot([x["t"] for x in r], [x["a_target"] for x in r], color=col, lw=2, ls=ls, label=lab)
  ax[1].axvspan(0, 3, color="#fdf0e8", zorder=0)
  ax[1].set_ylabel("planner request (m/s²)")
  ax[1].set_xlabel("time from the dropout start (s)")
  ax[1].legend(frameon=False, fontsize=8, loc="lower left")
  ax[0].set_title("Event A: the lead moves into the left lane while the camera is unsure", loc="left", fontsize=10, color=INK)
  fig.tight_layout()
  fig.savefig(out / "radard_lane_hold_event_A.png", dpi=140)
  plt.close(fig)


def unnecessary_event(doc, out):
  S = doc["extra_unnecessary_attribution"]["main_event"]["series"]
  cols = (("current radard", GREY), ("lane hold", BLUE), ("hindsight reference", ORANGE))
  fig, ax = plt.subplots(2, 1, figsize=(8.6, 5.2), sharex=True)
  for i, (k, c) in enumerate(cols):
    ax[0].step(S[k]["t"], [v * 0.8 + i * 1.2 for v in S[k]["lead_radar"]], where="post", color=c, lw=2)
    ax[1].plot(S[k]["t"], S[k]["a_target"], color=c, lw=2, label=k)
  ax[0].set_yticks([0.4, 1.6, 2.8], ["current radard", "lane hold", "hindsight ref."])
  ax[0].set_ylabel("lead source\n(high = radar, low = camera)")
  ax[0].grid(axis="y", visible=False)
  ax[1].set_ylabel("planner request (m/s²)")
  ax[1].set_xlabel("s")
  ax[1].legend(frameon=False, fontsize=8)
  ax[0].set_title("Most of the lane hold's extra \"unnecessary\" braking: an in-lane lead at 120 -> 100 m closing\n"
                  "at 4.5 m/s (34 m/s). Others flicker to the camera lead and wait; the lane hold keeps the radar lead",
                  loc="left", fontsize=10, color=INK)
  fig.tight_layout()
  fig.savefig(out / "radard_lane_hold_unnecessary_event.png", dpi=140)
  plt.close(fig)


def main():
  ap = argparse.ArgumentParser()
  ap.add_argument("--out", default=str(ROOT / "img"))
  out = Path(ap.parse_args().out)
  out.mkdir(parents=True, exist_ok=True)
  style()
  doc = json.load(open(ROOT / "data/summaries/radard_lane_hold.json"))
  gates(doc, out)
  dropouts(doc, out)
  event_a(doc, out)
  unnecessary_event(doc, out)


if __name__ == "__main__":
  main()
