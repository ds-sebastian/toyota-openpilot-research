#!/usr/bin/env python3
"""LTA study round 2: LTA vs LKA, driver-torque cuts, EPS step response, override handback, pre-override curve state.

From the per-frame table (lta_extract_ticks.py). Groups (frame-level steering mode from STEERING_LTA.STEER_REQUEST):
  LTA_car  ltacar*      RAV4 Hybrid 2025, LTA
  LKA_car_on_LTA   lkacar-lta*      owner's car on LTA (StarPilot fingerprinted it as RAV4 2023, SCR-999); 12.6 engaged min
  LKA_car   lkacar  owner's car on LKA torque control (RAV4 2022 platform)
Writes extra_stats.json (stock-camera PERCENTAGE bins are added by lta_stock_camera_census.py's analysis and kept).
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
D = Path(os.environ.get("LTA_DATA", ROOT / "data/work"))
WB, SF = 2.68986, -0.0007860298321088328
LAG = 16  # frames at 50 Hz, best yaw alignment (lta_vs_lka_metrics.py)
GROUPS = {
  "LTA_car": (("ltacar",), True),
  "LKA_car_on_LTA": (("lkacar-lta",), True),
  "LKA_car": (("lkacar",), False),
}


def segs(prefixes):
  for f in sorted((D / "ticks").glob("*.npz")):
    if f.stem.startswith(prefixes):
      z = np.load(f)
      if len(z["data"]) >= 100:
        yield f.stem, z["data"], {c: i for i, c in enumerate(z["cols"])}


def active(a, C, lta):
  lat = a[:, C["lat_active"]] > 0
  return lat & ((a[:, C["lta_req"]] > 0) if lta else (a[:, C["lta_req"]] == 0))


def deg_per_curv(a, C, idx):
  sr = np.where(np.isfinite(a[idx, C["sr"]]), a[idx, C["sr"]], 16.8)
  st = np.where(np.isfinite(a[idx, C["stiff"]]), a[idx, C["stiff"]], 1.0)
  v = a[idx, C["v"]]
  return sr * WB * (1 - SF / np.maximum(st, 0.5) * v ** 2) * 57.2958


def tracking(prefixes, lta):
  """Hands-off frames only (no steeringPressed): survivorship, the driver's pressing time is excluded."""
  rows = []
  for _, a, C in segs(prefixes):
    act = active(a, C, lta) & (a[:, C["pressed"]] == 0)
    v, kd, yaw = a[:, C["v"]], a[:, C["des_curv"]], a[:, C["yaw"]]
    n = len(a)
    m = act[:n - LAG] & act[LAG:] & (v[:n - LAG] > 10) & np.isfinite(yaw[LAG:]) & np.isfinite(kd[:n - LAG])
    i = np.where(m)[0]
    j = i + LAG
    dpk = deg_per_curv(a, C, i)
    kc = -(a[i, C["cmd"]] - a[i, C["offset"]] - np.nan_to_num(a[i, C["aoff"]])) / dpk
    km = -(a[j, C["meas"]] - np.nan_to_num(a[j, C["aoff"]])) / dpk
    rows.append(np.c_[v[i], kd[i], yaw[j] / v[j], km, kc])
  v, kd, ka, km, kc = np.concatenate(rows).T
  lat = kd * v ** 2
  out = {}
  for lo, hi in [(0.5, 1), (1, 1.5), (1.5, 2), (2, 3)]:
    m = (np.abs(lat) >= lo) & (np.abs(lat) < hi)
    if m.sum() < 50:
      continue
    s = np.sign(kd[m])
    md = np.median(kd[m] * s)
    r = {"seconds": float(m.sum() / 50), "achieved_over_desired": float(np.median(ka[m] * s) / md),
         "lat_err_rms": float(np.sqrt(np.mean((v[m] ** 2 * (ka[m] - kd[m])) ** 2)))}
    if lta:
      r["eps_meas_over_cmd"] = float(np.median(km[m] * s) / np.median(kc[m] * s))
    out[f"{lo}-{hi}"] = r
  return out


def driver_torque(prefixes, lta):
  tot = wd0 = 0
  drv, curve_pressed, curve_tot = [], 0, 0
  for _, a, C in segs(prefixes):
    act = active(a, C, lta) & (a[:, C["v"]] > 5)
    d = a[:, C["tq_drv"]]
    tot += act.sum()
    drv.append(np.abs(d[act]))
    curve = act & (a[:, C["v"]] > 8) & (np.abs(a[:, C["v"]] ** 2 * np.nan_to_num(a[:, C["des_curv"]])) >= 0.7)
    curve_tot += curve.sum()
    curve_pressed += (curve & (a[:, C["pressed"]] > 0)).sum()
    if lta:
      wd0 += (act & (a[:, C["wind_down"]] == 0)).sum()
  Dd = np.concatenate(drv)
  out = {"engaged_hours_v_gt_5": float(tot / 180000), "driver_torque_p50_p90": np.percentile(Dd, [50, 90]).tolist(),
         "share_driver_torque_gt_150": float((Dd > 150).mean()), "share_driver_torque_gt_100": float((Dd > 100).mean()),
         "share_pressed_in_curves_ge_0p7": float(curve_pressed / max(curve_tot, 1)), "curve_minutes": float(curve_tot / 3000)}
  if lta:
    out["share_torque_cut"] = float(wd0 / tot)
  return out


def band_split(prefixes, lta):
  """Tracking error above 15 m/s split at 1 Hz (1 s moving average); steering-wheel angle jitter above 1 Hz."""
  def lp(x, n):
    return np.convolve(x, np.ones(n) / n, mode="same")
  hf, lf, whf = [], [], []
  for _, a, C in segs(prefixes):
    act = active(a, C, lta) & (a[:, C["pressed"]] == 0) & (a[:, C["v"]] > 15)
    fin = np.isfinite(a[:, C["yaw"]]) & np.isfinite(a[:, C["des_curv"]])
    if len(a) < 500 or act.sum() < 500 or (~fin).mean() > 0.05:
      continue
    act &= fin
    v = a[:, C["v"]]
    kd = np.nan_to_num(a[:, C["des_curv"]])
    ka = np.nan_to_num(a[:, C["yaw"]]) / np.maximum(v, 1)
    n = len(a)
    e = v[LAG:] ** 2 * (ka[LAG:] - kd[:n - LAG])
    m = act[:n - LAG] & act[LAG:]
    el = lp(e, 50)
    hf.append((e - el)[m])
    lf.append(el[m])
    w = a[:, C["meas"]]
    whf.append((w - lp(w, 50))[act])
  if not hf:
    return None
  hf, lf, whf = map(np.concatenate, (hf, lf, whf))
  return {"hours": float(len(hf) / 180000), "err_rms_below_1hz": float(np.sqrt(np.mean(lf ** 2))),
          "err_rms_above_1hz": float(np.sqrt(np.mean(hf ** 2))), "wheel_angle_rms_above_1hz_deg": float(np.sqrt(np.mean(whf ** 2)))}


def torque_returns(prefixes):
  """Every return of LTA torque (TORQUE_WIND_DOWN 0 -> 100) while engaged, with the 0.5-1 s that follow."""
  ev = []
  for _, a, C in segs(prefixes):
    act = active(a, C, True)
    w = a[:, C["wind_down"]]
    meas = a[:, C["meas"]] + a[:, C["offset"]]
    cmd, v, rate, drv, eps = a[:, C["cmd"]], a[:, C["v"]], a[:, C["rate"]], a[:, C["tq_drv"]], a[:, C["tq_eps"]]
    for i in np.where(act[1:] & act[:-1] & (w[:-1] == 0) & (w[1:] == 100))[0] + 1:
      j = i + 50
      if j >= len(a) or not act[i:j].all():
        continue
      gap = cmd[i] - meas[i]
      s = np.sign(gap)
      away = abs(cmd[i]) > abs(meas[i])  # command further from centre than the wheel: self-centring cannot close the gap
      eps_toward = np.median(eps[i:i + 25] * s) > 50
      driver_toward = (drv[i:i + 25] * s > 50).any()
      rerecut = bool((w[i + 1:j] == 0).any())  # driver torque back over the cut within 1 s
      srr = a[i, C["sr"]] if np.isfinite(a[i, C["sr"]]) else 16.8
      dpk = srr * WB * (1 - SF * v[i] ** 2) * 57.2958
      ev.append((v[i], abs(gap), float(np.max(rate[i:i + 25] * s)), away, eps_toward, driver_toward, rerecut,
                 abs(gap) / dpk * v[i] ** 2))
  return np.array(ev, dtype=float)


def eps_step_rates(E):
  """EPS-driven wheel rate toward the command after torque returns. Evidence only when the command is further from centre
  than the wheel (no self-centring help), the EPS torque points toward the command and the driver is not pushing that way."""
  v, gap, rate, away, eps_t, drv_t = E[:, 0], E[:, 1], E[:, 2], E[:, 3] > 0, E[:, 4] > 0, E[:, 5] > 0
  out = {"bins": {}}
  for name, sel in (("away_from_centre_eps_driven", away & eps_t & ~drv_t & (gap >= 2)),
                    ("toward_centre", ~away & ~drv_t & (gap >= 2))):
    out["bins"][name] = {}
    for lo, hi in [(2, 5), (5, 10), (10, 15), (15, 25), (25, 40)]:
      m = sel & (v >= lo) & (v < hi)
      if m.sum() < 10:
        out["bins"][name][f"{lo}-{hi}"] = {"events": int(m.sum())}
        continue
      vm = (lo + hi) / 2
      out["bins"][name][f"{lo}-{hi}"] = {
        "events": int(m.sum()), "gap_deg_p50": float(np.median(gap[m])),
        "wheel_rate_deg_s_p50_p90_p99": np.percentile(rate[m], [50, 90, 99]).tolist(),
        "old_table_up_deg_s": float(np.interp(vm, [5, 25], [0.3, 0.15]) * 50),
      }
  return out


def handback(E):
  """Does a larger command-to-wheel gap at torque return go with the driver cutting in again within 1 s?"""
  v, recut, step = E[:, 0], E[:, 6] > 0, E[:, 7]
  out = {}
  for lo, hi in [(0, 0.1), (0.1, 0.2), (0.2, 0.4), (0.4, 0.8), (0.8, 99)]:
    m = (v > 5) & (step >= lo) & (step < hi)
    if m.sum() > 50:
      out[f"{lo}-{hi}"] = {"events": int(m.sum()), "recut_within_1s": float(recut[m].mean())}
  return out


def before_press(prefixes, lta):
  """In curves, the 1.5 s before driver torque first crosses 100: is the car already short of the plan?"""
  rows = []
  for _, a, C in segs(prefixes):
    act = active(a, C, lta)
    v, kd, yaw, d = a[:, C["v"]], np.nan_to_num(a[:, C["des_curv"]]), a[:, C["yaw"]], np.abs(a[:, C["tq_drv"]])
    over = d >= 100
    for i in np.where(over[1:] & ~over[:-1])[0] + 1:
      k0 = i - 75
      if k0 < 0 or not act[k0:i + 1].all() or over[k0:i].any() or v[i] < 8:
        continue
      if np.abs(v[i] ** 2 * kd[i]) < 0.7 or not np.isfinite(yaw[k0:i]).all():
        continue
      s = np.sign(kd[i])
      ka = yaw[k0 + LAG:i] / v[k0 + LAG:i]
      kdd = kd[k0:i - LAG]
      ratio = np.median(ka * s) / max(np.median(kdd * s), 1e-6)
      rows.append((ratio,))
  R = np.array(rows)
  if not len(R):
    return None
  return {"events": len(R), "achieved_over_desired_before_press_p25_p50_p75": np.percentile(R[:, 0], [25, 50, 75]).tolist(),
          "share_short_by_more_than_10pct": float((R[:, 0] < 0.9).mean())}


def main():
  prev = json.loads((D / "lta_extra_stats.json").read_text()) if (D / "lta_extra_stats.json").exists() else {}
  out = {"groups": {k: {"prefixes": list(p), "lta": lta} for k, (p, lta) in GROUPS.items()}}
  out["tracking_hands_off"] = {k: tracking(p, lta) for k, (p, lta) in GROUPS.items()}
  out["driver_torque"] = {k: driver_torque(p, lta) for k, (p, lta) in GROUPS.items()}
  out["band_split_v_gt_15"] = {k: band_split(p, lta) for k, (p, lta) in GROUPS.items()}
  out["before_press_in_curves"] = {k: before_press(p, lta) for k, (p, lta) in GROUPS.items()}
  E = np.concatenate([torque_returns(GROUPS[k][0]) for k in ("LTA_car", "LKA_car_on_LTA")])
  out["eps_step_rates"] = eps_step_rates(E)
  out["handback"] = handback(E)
  if "stock_camera_percentage_vs_driver_torque" in prev:
    out["stock_camera_percentage_vs_driver_torque"] = prev["stock_camera_percentage_vs_driver_torque"]
  (D / "lta_extra_stats.json").write_text(json.dumps(out, indent=1))
  print(json.dumps({k: v for k, v in out.items() if k != "stock_camera_percentage_vs_driver_torque"}, indent=1))


if __name__ == "__main__":
  main()
