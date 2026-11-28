#!/usr/bin/env python3
"""LTA study: the counts the docs quote that no other script writes (consolidated from one-off checks).

LTA car, engaged LTA frames. Writes lta_misc_counts.json with:
  catchup_episodes           frames losing > 0.5 m/s^2 to the current table at 5-15 m/s, grouped into episodes; share that start
                             within 2 s of an engagement or the end of an override
  loss_frames_near_transition share of > 0.2 m/s^2 loss frames within 2 s of engagement / override end, and base rate, by speed
  wheel_ahead_when_binding   binding frames at 5-15 m/s: wheel 0.22 s later ahead of / behind the command (> 1 deg)
  desired_rate               desired angle rate (0.1 s smoothed) p95 / p99 by speed
  curve_overrides            curves >= 0.7 m/s^2 at >= 8 m/s with driver torque >= 150: duration, pushing into the turn,
                             wheel past / at / short of the command
  engagement_starts          count and peak |wheel| / lateral-accel cap at the first engaged frame
  rt_frames_per_250ms        max 0x191 frames in any 250 ms engaged window
  cut_episodes               driver-torque cut (TORQUE_WIND_DOWN 0, EPS < 1500) episodes: count, length and gap percentiles
  request_cut_mismatch       latActive with the request cut (driver >= 500) and the sent angle != wheel (patch 0's bug)
"""
import json
import math
import os
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
D = Path(os.environ.get("LTA_DATA", ROOT / "data/work"))
PREFIX = os.environ.get("LTA_PREFIX", "ltacar")
WB, SR, SF = 2.68986, 14.3, -0.0007860298321088328
ACC = 3.0 + 9.81 * math.sin(0.06)
LAG = 11


def seg_key(f):
  route, seg = f.stem.split("__")[1].rsplit("--", 1)
  return route, int(seg)


def main():
  ep = []
  near = {}
  signed = []
  rates = {}
  curve = {"frames": 0, "into_turn": 0, "past": 0, "at": 0, "short": 0}
  starts = []
  rt_max = 0
  cut_len, cut_gap = [], []
  mis_frames = mis_episodes = 0
  frames = 0
  last_eng = False
  prev = None
  for f in sorted((D / "ticks").glob(f"{PREFIX}*.npz"), key=seg_key):
    z = np.load(f)
    a = z["data"]
    if len(a) < 20:
      continue
    C = {c: i for i, c in enumerate(z["cols"])}
    r, s = seg_key(f)
    if prev != (r, s - 1):
      last_eng = False
    prev = (r, s)
    eng = (a[:, C["lat_active"]] > 0) & (a[:, C["lta_req"]] > 0)
    frames += int(eng.sum())
    v, off = a[:, C["v"]], a[:, C["offset"]]
    des = np.clip(a[:, C["desired"]] + off, -94.9461, 94.9461)
    cmd, meas = a[:, C["cmd"]], a[:, C["meas"]] + off
    pressed = a[:, C["pressed"]] > 0
    drv = a[:, C["tq_drv"]]
    sr = np.where(np.isfinite(a[:, C["sr"]]), a[:, C["sr"]], 16.8)
    dpk = sr * WB * (1 - SF * v ** 2) * 57.2958
    loss = np.abs(des - cmd) / dpk * np.maximum(v, 1) ** 2
    ok = eng & ~pressed

    # time since engagement start or override end
    since = np.zeros(len(a))
    c = 0.0
    for i in range(len(a)):
      c = c + 0.02 if (ok[i] and i > 0 and ok[i - 1]) else 0.0
      since[i] = c
    b = ok & (v >= 5) & (v < 15) & (loss > 0.5)
    d = np.diff(np.r_[0, b.astype(int), 0])
    for s0, e0 in zip(np.where(d == 1)[0], np.where(d == -1)[0]):
      ep.append(((e0 - s0) / 50, since[s0]))
    for lo, hi in [(0, 5), (5, 10), (10, 15), (15, 25), (25, 40)]:
      m = ok & (v >= lo) & (v < hi) & (v > 1)
      n = near.setdefault(f"{lo}-{hi}", [0, 0, 0, 0])
      n[0] += int(m.sum())
      n[1] += int((m & (since <= 2)).sum())
      n[2] += int((m & (loss > 0.2)).sum())
      n[3] += int((m & (loss > 0.2) & (since <= 2)).sum())

    bind = ok & (np.abs(des - cmd) > 0.1) & (v >= 5) & (v < 15)
    idx = np.where(bind[:-LAG])[0]
    idx = idx[ok[idx + LAG]]
    sgn = np.sign(des[idx] - cmd[idx])
    signed.append((meas[idx + LAG] - cmd[idx]) * sgn)

    dr = np.abs(des[5:] - des[:-5]) / 0.1
    ok2 = ok[5:] & ok[:-5]
    for lo, hi in [(3, 5), (5, 8), (8, 10), (10, 15), (25, 40)]:
      m = ok2 & (v[5:] >= lo) & (v[5:] < hi)
      rates.setdefault(f"{lo}-{hi}", []).append(dr[m])

    kd = np.nan_to_num(a[:, C["des_curv"]])
    cm = eng & (v > 8) & (np.abs(v ** 2 * kd) >= 0.7) & (np.abs(drv) >= 150)
    turn = np.sign(a[:, C["desired"]] - np.nan_to_num(a[:, C["aoff"]]))
    err = (cmd - meas) * np.sign(drv)
    curve["frames"] += int(cm.sum())
    curve["into_turn"] += int((cm & (np.sign(drv) == turn)).sum())
    curve["past"] += int((cm & (err < -0.5)).sum())
    curve["at"] += int((cm & (np.abs(err) <= 0.5)).sum())
    curve["short"] += int((cm & (err > 0.5)).sum())

    e_prev = np.r_[last_eng, eng[:-1]]
    for i in np.where(eng & ~e_prev)[0]:
      vv = max(v[i], 1)
      starts.append(abs(meas[i]) / (ACC / vv ** 2 * SR * WB * (1 - SF * vv ** 2) * 57.2958))
    last_eng = bool(eng[-1])

    te = a[eng, C["t"]]
    if len(te) > 20:
      j = np.searchsorted(te, te + 0.25) - np.arange(len(te))
      rt_max = max(rt_max, int(j.max()))

    w = (a[:, C["wind_down"]] == 0) & eng & (np.abs(a[:, C["tq_eps"]]) < 1500)
    d = np.diff(np.r_[0, w.astype(int), 0])
    st, en = np.where(d == 1)[0], np.where(d == -1)[0]
    cut_len += list(en - st)
    cut_gap += list(st[1:] - en[:-1])

    cc = a[:, C["lat_active"]] > 0
    mm = cc & ~(a[:, C["lta_req"]] > 0) & (np.abs(drv) >= 500) & (np.abs(cmd - np.clip(meas, -94.9461, 94.9461)) * 17.452 > 2)
    mis_frames += int(mm.sum())
    mis_episodes += int(np.sum(np.diff(np.r_[0, mm.astype(int)]) == 1))

  E = np.array(ep)
  S = np.concatenate(signed)
  L, G = np.array(cut_len), np.array(cut_gap)
  hours = frames / 180000
  out = {
    "engaged_hours": hours,
    "catchup_episodes": {"episodes": len(E), "seconds": float(E[:, 0].sum()), "median_s": float(np.median(E[:, 0])),
                         "share_starting_within_2s_of_engage_or_override_end": float((E[:, 1] <= 2).mean())},
    "loss_frames_near_transition": {k: {"share_of_frames_within_2s": n[1] / max(n[0], 1),
                                        "share_of_loss_gt_0p2_frames_within_2s": n[3] / max(n[2], 1)} for k, n in near.items()},
    "wheel_ahead_when_binding": {"frames": len(S), "ahead_gt_1deg": float((S > 1).mean()), "behind_gt_1deg": float((S < -1).mean()),
                                 "p90_deg": float(np.percentile(S, 90))},
    "desired_rate_deg_s": {k: {"p95": float(np.percentile(np.concatenate(x), 95)), "p99": float(np.percentile(np.concatenate(x), 99))}
                           for k, x in rates.items()},
    "curve_overrides": {"minutes": curve["frames"] / 3000, "into_turn": curve["into_turn"] / curve["frames"],
                        "past": curve["past"] / curve["frames"], "at": curve["at"] / curve["frames"], "short": curve["short"] / curve["frames"]},
    "engagement_starts": {"count": len(starts), "max_fraction_of_cap": float(max(starts))},
    "rt_frames_per_250ms_max": rt_max,
    "cut_episodes": {"count": len(L), "length_ms_p50": float(np.median(L)) * 20, "share_le_40ms": float((L <= 2).mean()),
                     "share_of_cut_time_in_le_40ms": float(L[L <= 2].sum() / L.sum()), "gap_ms_p50": float(np.median(G)) * 20},
    "request_cut_mismatch": {"frames": mis_frames, "episodes": mis_episodes, "episodes_per_h": mis_episodes / hours},
  }
  (D / "lta_misc_counts.json").write_text(json.dumps(out, indent=1))
  print(json.dumps(out, indent=1))


if __name__ == "__main__":
  main()
