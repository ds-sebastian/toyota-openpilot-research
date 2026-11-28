#!/usr/bin/env python3
"""LTA study: where does Toyota LTA lose steering authority? Census on the per-frame table from lta_extract_ticks.py.

Engaged LTA frames only (lat_active, STEER_REQUEST, no driver override). Reports, by speed bin:
  - how often the carcontroller angle rate limit binds (desired vs sent command) and the lost angle
  - what the vehicle-model (_vm) jerk limit would have sent instead (open loop, same desired sequence)
  - EPS torque saturation / TORQUE_WIND_DOWN cuts
  - EPS tracking: measured torque-sensor angle vs command (lag-fitted) and the steady-state shortfall vs lateral accel
  - torque-sensor offset and learned steer ratio distributions
Writes summary.json next to the ticks.
"""
from __future__ import annotations

import json
import math
import sys
from collections import defaultdict
import os
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
D = Path(os.environ.get("LTA_DATA", ROOT / "data/work"))

# upstream opendbc constants (TOYOTA_RAV4_TSS2_2023 CarSpecs, calc_slip_factor, MAX_LATERAL_JERK/ACCEL)
WB, SR_STOCK, SF = 2.68986, 14.3, -0.0007860298321088328
JERK = ACC = 3.0 + 9.81 * math.sin(0.06)  # ISO 3.0 + g * AVERAGE_ROAD_ROLL(0.06) ~ 3.59
CUR_UP = ([5, 25], [0.3, 0.15])
CUR_DN = ([5, 25], [0.36, 0.26])
DEG_TO_CAN = 17.452007
MAX_ANGLE = 94.9461  # EPS accepts up to this (carcontroller clip)
BINS = [0, 5, 10, 15, 20, 25, 30, 40]


def deg_per_curv(v, sr):
  return sr * WB * (1 - SF * v * v) * 180 / math.pi


def load():
  segs = []
  for f in sorted((D / "ticks").glob("*.npz")):
    z = np.load(f)
    a = z["data"]
    if len(a):
      segs.append((f.stem.split("__")[0], f.stem, a, list(z["cols"])))
  return segs


def cur_limit(cmd_last, desired, v):
  up = np.interp(v, *CUR_UP)
  dn = np.interp(v, *CUR_DN)
  steer_up = cmd_last * desired >= 0 and abs(desired) > abs(cmd_last)
  lim = up if steer_up else dn
  return min(max(min(max(desired, cmd_last - lim), cmd_last + lim), -MAX_ANGLE), MAX_ANGLE)


def vm_limit(cmd_last, desired, v, sr, offset, cap):
  v = max(v, 1.0)
  d = JERK / v ** 2 * deg_per_curv(v, sr) / 50.0
  out = min(max(desired, cmd_last - d), cmd_last + d)
  if cap:
    m = ACC / v ** 2 * deg_per_curv(v, sr)
    out = min(max(out - offset, -m), m) + offset  # cap applied in the absolute frame
  return min(max(out, -MAX_ANGLE), MAX_ANGLE)


def main():
  segs = load()
  C = None
  stats = defaultdict(lambda: defaultdict(list))
  offsets, srs, stiffs = defaultdict(list), [], []
  track = []
  n_frames = 0
  for lab, name, a, cols in segs:
    C = {c: i for i, c in enumerate(cols)}
    route = lab
    eng = (a[:, C["lat_active"]] > 0) & (a[:, C["lta_req"]] > 0)
    offsets[route].append(a[:, C["offset"]][np.abs(a[:, C["offset"]]) > 0])
    lp = a[:, C["sr"]]
    srs.append(lp[np.isfinite(lp)][::50])
    stiffs.append(a[:, C["stiff"]][np.isfinite(lp)][::50])
    if eng.sum() < 50:
      continue
    v = a[:, C["v"]]
    des_raw = a[:, C["desired"]] + a[:, C["offset"]]
    over_cap = np.abs(des_raw) > MAX_ANGLE
    des_ts = np.clip(des_raw, -MAX_ANGLE, MAX_ANGLE)  # losses below are rate-limit losses only
    cmd = a[:, C["cmd"]]
    meas_ts = a[:, C["meas"]] + a[:, C["offset"]]
    sr = np.where(np.isfinite(lp), lp, SR_STOCK)
    pressed = a[:, C["pressed"]] > 0
    # replay both limiters over each engaged run, starting from the logged command
    cur_sim = np.full(len(a), np.nan)
    vm_sim = np.full(len(a), np.nan)
    vm_cap = np.full(len(a), np.nan)
    lc = lv = lvc = None
    for i in range(len(a)):
      if not eng[i]:
        lc = lv = lvc = None
        continue
      if lc is None:
        lc = lv = lvc = cmd[i]
      lc = cur_limit(lc, des_ts[i], v[i])
      lv = vm_limit(lv, des_ts[i], v[i], SR_STOCK, a[i, C["offset"]], False)
      lvc = vm_limit(lvc, des_ts[i], v[i], SR_STOCK, a[i, C["offset"]], True)
      cur_sim[i], vm_sim[i], vm_cap[i] = lc, lv, lvc
    ok = eng & ~pressed & (v > 1.0)
    n_frames += int(ok.sum())
    tq = np.abs(a[:, C["tq_eps"]])
    wind = a[:, C["wind_down"]]
    # tracking: lag fit on this segment (EPS meas vs command), 0..30 frames
    best = None
    for lag in range(0, 31):
      e = meas_ts[lag:] - cmd[:len(cmd) - lag]
      m = ok[lag:] & ok[:len(ok) - lag]
      if m.sum() > 200:
        r = float(np.sqrt(np.mean(e[m] ** 2)))
        if best is None or r < best[1]:
          best = (lag, r)
    if best:
      lag = best[0]
      m = ok[lag:] & ok[:len(ok) - lag]
      track.append(np.c_[v[lag:][m], cmd[:len(cmd) - lag][m], meas_ts[lag:][m], a[lag:, C["offset"]][m],
                         sr[lag:][m], np.full(m.sum(), lag), a[lag:, C["yaw"]][m], tq[lag:][m]])
    for b0, b1 in zip(BINS[:-1], BINS[1:]):
      sel = ok & (v >= b0) & (v < b1)
      if not sel.any():
        continue
      k = f"{b0}-{b1}"
      s = stats[k]
      s["n"].append(sel.sum())
      s["bind"].append((np.abs(des_ts - cmd) > 0.1)[sel].sum())
      s["lost"].append(np.abs(des_ts - cmd)[sel])
      s["lost_vm"].append(np.abs(des_ts - vm_sim)[sel])
      s["lost_vmcap"].append(np.abs(des_ts - vm_cap)[sel])
      s["sim_err"].append(np.abs(cur_sim - cmd)[sel])
      s["over_cap"].append(over_cap[sel].sum())
      s["tq_sat"].append((tq >= 1500)[sel].sum())
      s["wind0"].append((wind == 0)[sel].sum())
      s["latacc_lost"].append((np.abs(des_ts - cmd) / deg_per_curv(np.maximum(v, 1), sr) * v ** 2)[sel])
      s["latacc_lost_vm"].append((np.abs(des_ts - vm_sim) / deg_per_curv(np.maximum(v, 1), sr) * v ** 2)[sel])
      s["latacc_lost_vmcap"].append((np.abs(des_ts - vm_cap) / deg_per_curv(np.maximum(v, 1), sr) * v ** 2)[sel])
      s["track_err"].append(np.abs(meas_ts - cmd)[sel])
  out = {"engaged_frames_50hz": n_frames, "engaged_hours": n_frames / 50 / 3600, "bins": {}}
  for k, s in stats.items():
    n = int(np.sum(s["n"]))
    cat = {kk: np.concatenate(vv) for kk, vv in s.items() if kk in (
      "lost", "lost_vm", "lost_vmcap", "sim_err", "latacc_lost", "latacc_lost_vm", "latacc_lost_vmcap", "track_err")}
    out["bins"][k] = {
      "minutes": n / 50 / 60,
      "rate_limit_binding_share": float(np.sum(s["bind"]) / n),
      "lost_angle_p95_deg": float(np.percentile(cat["lost"], 95)),
      "lost_angle_p99_deg": float(np.percentile(cat["lost"], 99)),
      "lost_latacc_p99": float(np.percentile(cat["latacc_lost"], 99)),
      "lost_latacc_share_gt_0p2": float(np.mean(cat["latacc_lost"] > 0.2)),
      "vm_lost_angle_p99_deg": float(np.percentile(cat["lost_vm"], 99)),
      "vm_lost_latacc_p99": float(np.percentile(cat["latacc_lost_vm"], 99)),
      "vm_lost_latacc_share_gt_0p2": float(np.mean(cat["latacc_lost_vm"] > 0.2)),
      "vmcap_lost_latacc_p99": float(np.percentile(cat["latacc_lost_vmcap"], 99)),
      "vmcap_lost_latacc_share_gt_0p2": float(np.mean(cat["latacc_lost_vmcap"] > 0.2)),
      "replay_check_p99_deg": float(np.nanpercentile(cat["sim_err"], 99)),
      "desired_beyond_eps_max_share": float(np.sum(s["over_cap"]) / n),
      "eps_torque_ge_1500_share": float(np.sum(s["tq_sat"]) / n),
      "wind_down_0_share": float(np.sum(s["wind0"]) / n),
      "track_err_p50_deg": float(np.percentile(cat["track_err"], 50)),
      "track_err_p95_deg": float(np.percentile(cat["track_err"], 95)),
    }
  T = np.concatenate(track) if track else np.zeros((0, 8))
  if len(T):
    v, cmd, meas, off, sr, lag, yaw, tq = T.T
    out["tracking"] = {"lag_frames_median": float(np.median(lag)), "lag_frames_p10_p90": [float(np.percentile(lag, 10)), float(np.percentile(lag, 90))]}
    # steady-state shortfall vs commanded lateral accel (absolute frame), >10 m/s
    cmd_abs = cmd - off
    latacc_cmd = cmd_abs / deg_per_curv(np.maximum(v, 1), sr) * v ** 2
    rows = []
    for lo, hi in [(0, 0.5), (0.5, 1), (1, 1.5), (1.5, 2), (2, 2.5), (2.5, 3), (3, 4)]:
      m = (v > 10) & (np.abs(latacc_cmd) >= lo) & (np.abs(latacc_cmd) < hi)
      if m.sum() > 100:
        sa = np.sign(cmd_abs[m])
        under = (cmd_abs[m] - (meas[m] - off[m])) * sa  # positive = measured short of command toward the curve
        rows.append({"latacc_cmd": f"{lo}-{hi}", "frames": int(m.sum()), "under_deg_median": float(np.median(under)),
                     "under_deg_p90": float(np.percentile(under, 90)), "eps_torque_median": float(np.median(tq[m]))})
    out["tracking"]["shortfall_vs_latacc_v_gt_10"] = rows
  allo = np.concatenate([np.concatenate(v) for v in offsets.values()])
  out["torque_sensor_offset_deg"] = {
    "p1_p50_p99": [float(np.percentile(allo, p)) for p in (1, 50, 99)],
    "per_drive_median_range": [float(min(np.median(np.concatenate(v)) for v in offsets.values() if len(np.concatenate(v)))),
                               float(max(np.median(np.concatenate(v)) for v in offsets.values() if len(np.concatenate(v))))],
  }
  s_all, st_all = np.concatenate(srs), np.concatenate(stiffs)
  out["live_steer_ratio"] = {"p5_p50_p95": [float(np.percentile(s_all, p)) for p in (5, 50, 95)],
                             "stiffness_p5_p50_p95": [float(np.percentile(st_all, p)) for p in (5, 50, 95)]}
  (D / "lta_limit_census.json").write_text(json.dumps(out, indent=1))
  print(json.dumps(out, indent=1))


if __name__ == "__main__":
  sys.exit(main())
