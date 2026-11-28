#!/usr/bin/env python3
"""LTA study figures: LTA limits, torque-return steps, EPS step rates, LTA vs LKA tracking, stock PERCENTAGE blending.

Reads summary JSONs next to the ticks (vm_replay.json, extra_stats.json); writes PNGs to the same directory, or to
--out. Usage: python lta_limits_figure.py [--data DIR] [--out DIR]
"""
import argparse
import json
import math
import os
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

WB, SR, SF, JERK = 2.68986, 14.3, -0.0007860298321088328, 3.0 + 9.81 * math.sin(0.06)
GREY, BLUE, ORANGE, GREEN = "#8a8a8a", "#1f6feb", "#e8730c", "#2da44e"


def vm_rate(v, cap=50.0):
  return np.minimum(JERK / v ** 2 * SR * WB * (1 - SF * v ** 2) * 180 / math.pi, cap)


def main():
  ap = argparse.ArgumentParser()
  root = Path(os.environ.get("LTA_DATA", Path(__file__).resolve().parents[1] / "data/work"))
  ap.add_argument("--data", default=str(root))
  ap.add_argument("--out", default=None)
  a = ap.parse_args()
  D = Path(a.data)
  out_dir = Path(a.out) if a.out else D
  out_dir.mkdir(parents=True, exist_ok=True)
  r = json.loads((D / "lta_vm_replay.json").read_text())
  x = json.loads((D / "lta_extra_stats.json").read_text())
  plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "font.size": 9})

  # 1. limits and what each limiter cuts
  v = np.linspace(2, 38, 200)
  fig, ax = plt.subplots(1, 2, figsize=(11, 4))
  ax[0].plot(v, np.interp(v, [5, 25], [0.3, 0.15]) * 50, color=GREY, label="current table, wind-up")
  ax[0].plot(v, np.interp(v, [5, 25], [0.36, 0.26]) * 50, color=GREY, ls="--", label="current table, unwind")
  ax[0].plot(v, vm_rate(v), color=BLUE, lw=2, label="vehicle model 3.6 m/s³, 50 °/s cap")
  ax[0].set(xlabel="speed (m/s)", ylabel="max steering-wheel rate (°/s)", ylim=(0, 60), title="LTA angle rate limit")
  ax[0].legend(frameon=False, fontsize=8)
  bins = list(r["bins"])
  i = np.arange(len(bins))
  ax[1].bar(i - 0.27, [100 * r["bins"][b]["old_share_loss_gt_0p5"] for b in bins], 0.27, color=GREY, label="current table")
  ax[1].bar(i, [100 * r["bins"][b]["vm_only_share_loss_gt_0p5"] for b in bins], 0.27, color=BLUE, label="vehicle model")
  ax[1].bar(i + 0.27, [100 * r["bins"][b]["new_share_loss_gt_0p5"] for b in bins], 0.27, color=GREEN,
            label="vehicle model + follow wheel on override")
  ax[1].set_xticks(i, bins)
  ax[1].set(xlabel="speed (m/s)", ylabel="% of engaged frames", title="desired angle cut by > 0.5 m/s² lateral accel")
  ax[1].legend(frameon=False, fontsize=8)
  fig.tight_layout()
  fig.savefig(out_dir / "lta_limits.png", dpi=130)

  # 2. torque-return step
  tr = r["torque_return"]
  fig, ax = plt.subplots(1, 2, figsize=(11, 3.6), sharey=True)
  for k, band in enumerate(["5-15", "15-40"]):
    names = ["old", "vm", "new"]
    lab = ["current", "vehicle model", "+ follow wheel"]
    cols = [GREY, BLUE, GREEN]
    for j, (n, c) in enumerate(zip(names, cols)):
      p = tr[f"{n} {band}"]["step_latacc_p50_p90_p99"]
      ax[k].bar(np.arange(3) + (j - 1) * 0.27, p, 0.27, color=c, label=lab[j])
    ax[k].set_xticks(range(3), ["p50", "p90", "p99"])
    ax[k].set(title=f"{band} m/s, {tr['old ' + band]['events']} torque returns", ylabel="lateral accel step (m/s²)" if k == 0 else None)
  ax[0].legend(frameon=False, fontsize=8)
  fig.suptitle("Jump when LTA torque returns after a driver override (command-to-wheel gap as lateral accel)", fontsize=10)
  fig.tight_layout()
  fig.savefig(out_dir / "lta_torque_return.png", dpi=130)

  # 3. EPS step response rates
  e = x["eps_step_rates"]["bins"]["away_from_centre_eps_driven"]
  mids = {"2-5": 3.5, "5-10": 7.5, "10-15": 12.5, "15-25": 20, "25-40": 32.5}
  fig, ax = plt.subplots(figsize=(6.5, 4))
  ax.plot(v, np.interp(v, [5, 25], [0.3, 0.15]) * 50, color=GREY, label="current table, wind-up")
  ax.plot(v, vm_rate(v, cap=np.inf), color=BLUE, lw=1, ls=":", label="vehicle model 3.6 m/s³ (no cap)")
  ax.plot(v, vm_rate(v), color=BLUE, lw=2, label="proposed (50 °/s cap)")
  for b, m in mids.items():
    p50, p90, p99 = e[b]["wheel_rate_deg_s_p50_p90_p99"]
    ax.vlines(m, p50, p99, color=ORANGE, lw=1)
    ax.plot([m], [p90], "o", color=ORANGE)
  ax.plot([], [], "o-", color=ORANGE, label="EPS-driven wheel rate, command further out than the wheel (p90; line p50-p99)")
  ax.set(xlabel="speed (m/s)", ylabel="steering-wheel rate (°/s)", ylim=(0, 80), title="After torque returns the EPS moves the wheel faster than the table")
  ax.legend(frameon=False, fontsize=7)
  fig.tight_layout()
  fig.savefig(out_dir / "lta_eps_step_rates.png", dpi=130)

  # 4. LTA vs LKA
  t = x["tracking_hands_off"]
  bins = list(t["LKA_car"])
  fig, ax = plt.subplots(1, 2, figsize=(11, 3.8))
  i = np.arange(len(bins))
  ax[0].bar(i - 0.2, [t["LTA_car"].get(b, {}).get("achieved_over_desired", np.nan) for b in bins], 0.4, color=BLUE, label="LTA car")
  ax[0].bar(i + 0.2, [t["LKA_car"][b]["achieved_over_desired"] for b in bins], 0.4, color=ORANGE, label="LKA car")
  ax[0].axhline(1, color="k", lw=0.5)
  ax[0].set_xticks(i, [f"{b}\n({t['LTA_car'][b]['seconds'] / 60:.1f} / {t['LKA_car'][b]['seconds'] / 60:.0f} min)" for b in bins])
  ax[0].set(ylim=(0.8, 1.05), xlabel="desired lateral accel (m/s²), > 10 m/s, driver not pressing", ylabel="achieved / desired curvature",
            title="Curve tracking when the driver is not pressing")
  ax[0].legend(frameon=False, fontsize=8)
  dt = x["driver_torque"]
  groups = [("LTA_car", "LTA car", BLUE), ("LKA_car_on_LTA", "LKA car on LTA (13 min, same driver)", GREEN), ("LKA_car", "LKA car", ORANGE)]
  i = np.arange(3)
  for j, (g, lab, c) in enumerate(groups):
    vals = [dt[g]["share_pressed_in_curves_ge_0p7"], dt[g]["share_driver_torque_gt_100"], dt[g].get("share_torque_cut", 0)]
    ax[1].bar(i + (j - 1) * 0.27, [100 * q for q in vals], 0.27, color=c, label=lab)
  ax[1].set_xticks(i, ["driver pressing\nin curves ≥ 0.7 m/s²", "driver torque > 100\n(all engaged)", "LTA torque cut\n(driver > 150)"])
  ax[1].set(ylabel="% of engaged time", title="Where LTA loses: drivers press, openpilot cuts")
  ax[1].legend(frameon=False, fontsize=8)
  fig.tight_layout()
  fig.savefig(out_dir / "lta_vs_lka.png", dpi=130)

  # 5. stock camera PERCENTAGE vs driver torque
  s = np.array(x["stock_camera_percentage_vs_driver_torque"]["bins_center_n_median_q25_q75"])
  fig, ax = plt.subplots(figsize=(6.5, 3.8))
  ax.fill_between(s[:, 0], s[:, 3], s[:, 4], color=GREY, alpha=0.3, label="stock camera, interquartile")
  ax.plot(s[:, 0], s[:, 2], color="k", label="stock camera PERCENTAGE, median")
  ax.step([0, 150, 150, 200], [100, 100, 0, 0], where="post", color=BLUE, lw=2, label="openpilot (PERCENTAGE 100, TORQUE_WIND_DOWN 0 at 150)")
  ax.set(xlabel="|driver torque| (STEER_TORQUE_DRIVER units)", ylabel="LTA authority (%)", title="How Toyota's own LTA yields to the driver")
  ax.legend(frameon=False, fontsize=7, loc="center right")
  fig.tight_layout()
  fig.savefig(out_dir / "lta_stock_percentage.png", dpi=130)

  # 6. sharp-curve decomposition (needs sharp_curve_decomposition.json)
  if (D / "sharp_curve_decomposition.json").exists():
    sc = json.loads((D / "sharp_curve_decomposition.json").read_text())
    lta, lka = sc["LTA_car"], sc["LKA_car"]
    bins = [b for b in lta if b in lka]
    fig, ax = plt.subplots(1, 2, figsize=(11, 3.8), sharey=True)
    i = np.arange(len(bins))
    ax[0].bar(i - 0.3, [lta[b]["cmd_over_des"] for b in bins], 0.2, color=GREY, label="command / plan (limiter)")
    ax[0].bar(i - 0.1, [lta[b]["meas_over_cmd"] for b in bins], 0.2, color=ORANGE, label="wheel / command (EPS)")
    ax[0].bar(i + 0.1, [lta[b]["yaw_over_meas"] for b in bins], 0.2, color=GREEN, label="car / wheel (vehicle model, tyres)")
    ax[0].bar(i + 0.3, [lta[b]["yaw_over_des"] for b in bins], 0.2, color=BLUE, label="car / plan (overall)")
    ax[0].set_xticks(i, [f"{b}\n({lta[b]['seconds'] / 60:.1f} min)" for b in bins])
    ax[0].set(ylim=(0.8, 1.05), title="LTA car: where curvature is lost", ylabel="ratio", xlabel="desired lateral accel (m/s²)")
    ax[0].axhline(1, color="k", lw=0.5)
    ax[0].legend(frameon=False, fontsize=7, loc="lower left")
    ax[1].bar(i - 0.2, [lka[b]["meas_over_des"] for b in bins], 0.2, color=ORANGE, label="wheel / plan (torque control)")
    ax[1].bar(i, [lka[b]["yaw_over_meas"] for b in bins], 0.2, color=GREEN, label="car / wheel")
    ax[1].bar(i + 0.2, [lka[b]["yaw_over_des"] for b in bins], 0.2, color=BLUE, label="car / plan (overall)")
    ax[1].set_xticks(i, [f"{b}\n({lka[b]['seconds'] / 60:.1f} min)" for b in bins])
    ax[1].set(title="LKA car", xlabel="desired lateral accel (m/s²)")
    ax[1].axhline(1, color="k", lw=0.5)
    ax[1].legend(frameon=False, fontsize=7, loc="lower left")
    fig.tight_layout()
    fig.savefig(out_dir / "lta_sharp_curves.png", dpi=130)

  # 7. rate-cap sweep and patch 2 trade-off (EPS-model simulation)
  if (D / "rate_cap_sweep.json").exists() and (D / "catchup_sim.json").exists():
    sweep = json.loads((D / "rate_cap_sweep.json").read_text())
    sw, en = sweep["torque_return"]["eps_cap_50"], sweep["engage"]["eps_cap_50"]
    rates = [k for k in sw if k.startswith("rate_")]
    xs = [float(k[5:]) for k in rates]
    xs_plot = [x if x < 10 else 3.0 for x in xs]
    fig, ax = plt.subplots(1, 2, figsize=(11, 3.8))
    for data, lab, c in ((sw, "after torque returns", BLUE), (en, "after engaging", GREEN)):
      ax[0].plot(xs_plot, [data[k]["3-15"]["mean_err_1s_p50_p90"][1] for k in rates], "o-", color=c, label=lab)
      ax[0].axhline(data["current"]["3-15"]["mean_err_1s_p50_p90"][1], color=c, ls=":", lw=1)
    ax[0].axvline(1.0, color="k", lw=0.5)
    ax[0].set_xticks(xs_plot, [("none" if x >= 10 else f"{x:g}") for x in xs])
    ax[0].set(xlabel="controller MAX_ANGLE_RATE (°/frame)", ylabel="wheel error to plan, mean over 1 s, p90 (m/s²)",
              title="3-15 m/s, simulated wheel (dotted: current table)")
    ax[0].legend(frameon=False, fontsize=8)
    cs = json.loads((D / "catchup_sim.json").read_text())["torque_return"]["eps_cap_50"]
    for n, lab, c in (("current", "current", GREY), ("patch_1", "patch 1", BLUE), ("patch_1_2", "patch 1 + 2", GREEN)):
      for band, mk in (("3-15", "o"), ("15-40", "s")):
        x = cs[n][band]
        ax[1].plot(x["peak_lat_jerk_0p5s_p50_p90_p99"][2], x["mean_err_1s_p50_p90"][1], mk, color=c, ms=8, label=f"{lab}, {band} m/s")
    ax[1].set(xlabel="snap-back: peak lateral jerk in 0.5 s, p99 (m/s³)", ylabel="wheel error to plan, p90 (m/s²)",
              title="After torque returns: tracking vs snap-back")
    ax[1].legend(frameon=False, fontsize=7)
    fig.tight_layout()
    fig.savefig(out_dir / "lta_catchup_sim.png", dpi=130)

  # 8. LTA faults vs wheel rate (needs the baseline fault JSON)
  fault_json = D / "baseline_fault_rates.json" if (D / "baseline_fault_rates.json").exists() else D / "lta_baseline_faults.json"
  if fault_json.exists():
    fj = json.loads(fault_json.read_text())
    hz = fj["hazard_by_rate"]
    xs = [float(k) for k in hz]
    fig, ax = plt.subplots(figsize=(6.5, 3.8))
    ax.plot(xs, [100 * hz[k]["fault_within_0p5s"] for k in hz], "o-", color=ORANGE, label="fault within 0.5 s after the wheel rate crosses x")
    if "crossings_50_staying_below_100" in fj:
      cb = fj["crossings_50_staying_below_100"]
      ax.plot([75], [100 * cb["fault_within_0p5s"]], "s", color=GREEN, ms=8,
              label=f"crossed 50 °/s but stayed < 100: {100 * cb['fault_within_0p5s']:.2f} % of {cb['crossings']}")
    ax.axvspan(0, 18, color=GREY, alpha=0.25, label="current table (≤ 18 °/s)")
    ax.axvline(50, color=BLUE, lw=2, label="patch 1 controller cap (50 °/s)")
    ax.axvline(fj["peak_rate_before_p10_p50_p90"][0], color="k", ls=":", label=f"p10 wheel rate before a fault ({fj['peak_rate_before_p10_p50_p90'][0]:.0f} °/s)")
    ax.set(xlabel="steering-wheel rate (°/s)", ylabel="% followed by an LTA fault", xlim=(0, 210),
           title=f"LTA faults follow fast wheel motion ({fj['onsets']} faults, all ≥ 100 °/s)")
    ax.legend(frameon=False, fontsize=7, loc="upper left")
    fig.tight_layout()
    fig.savefig(out_dir / "lta_faults_vs_rate.png", dpi=130)
  print("figures in", out_dir)


if __name__ == "__main__":
  main()
