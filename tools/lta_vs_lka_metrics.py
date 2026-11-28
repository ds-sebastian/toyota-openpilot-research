#!/usr/bin/env python3
"""LTA study: lateral tracking quality, LTA (angle, ltacar*) vs LKA (torque, owner drives), from the per-frame table.

Per engaged, non-overridden frame at v > 5 m/s: actual curvature = livePose yaw rate / v, desired = controlsState
desiredCurvature, compared after the best lag per group. Reports lateral-accel error (v^2 * dk) RMS / p95 by speed and
by desired lateral accel, curve under-tracking ratio, and driver override share / events per engaged hour.
Writes lta_vs_lka.json.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
D = Path(os.environ.get("LTA_DATA", ROOT / "data/work"))
GROUPS = {"LTA car": ("ltacar",), "LKA car": ("lkacar",)}


def load(prefixes):
  out = []
  for f in sorted((D / "ticks").glob("*.npz")):
    if not f.stem.startswith(prefixes):
      continue
    z = np.load(f)
    a = z["data"]
    if len(a) < 100:
      continue
    out.append((f.stem, a, {c: i for i, c in enumerate(z["cols"])}))
  return out


def group_metrics(segs, lta, lag=None):
  # pick the lag (frames at 50 Hz) that best aligns actual with desired curvature
  def pieces(L):
    res = []
    for _, a, C in segs:
      act = (a[:, C["lat_active"]] > 0) & ((a[:, C["lta_req"]] > 0) if lta else (a[:, C["lta_req"]] == 0))
      v = a[:, C["v"]]
      kd = a[:, C["des_curv"]]
      ka = a[:, C["yaw"]] / np.maximum(v, 1)
      ok = act & (a[:, C["pressed"]] == 0) & (v > 5) & np.isfinite(ka) & np.isfinite(kd)
      n = len(a)
      m = ok[L:] & ok[:n - L]
      res.append(np.c_[v[L:][m], kd[:n - L][m], ka[L:][m]])
    return np.concatenate(res)

  if lag is None:
    best = None
    for L in range(0, 40, 2):
      P = pieces(L)
      e = np.sqrt(np.mean((P[:, 0] ** 2 * (P[:, 2] - P[:, 1])) ** 2))
      if best is None or e < best[1]:
        best = (L, e)
    lag = best[0]
  P = pieces(lag)
  v, kd, ka = P.T
  err = v ** 2 * (ka - kd)
  lat_d = v ** 2 * kd
  out = {"lag_s": lag / 50, "hours": len(v) / 50 / 3600, "speed": {}, "latacc": {}}
  for lo, hi in [(5, 10), (10, 15), (15, 20), (20, 25), (25, 30), (30, 40)]:
    m = (v >= lo) & (v < hi)
    if m.sum() > 500:
      out["speed"][f"{lo}-{hi}"] = {"min": float(m.sum() / 3000), "err_rms": float(np.sqrt(np.mean(err[m] ** 2))),
                                    "err_p95": float(np.percentile(np.abs(err[m]), 95))}
  for lo, hi in [(0, 0.5), (0.5, 1), (1, 1.5), (1.5, 2), (2, 3)]:
    m = (np.abs(lat_d) >= lo) & (np.abs(lat_d) < hi) & (v > 10)
    if m.sum() > 500:
      s = np.sign(kd[m])
      out["latacc"][f"{lo}-{hi}"] = {"min": float(m.sum() / 3000), "err_rms": float(np.sqrt(np.mean(err[m] ** 2))),
                                     "achieved_ratio_median": float(np.median(ka[m] * s) / np.median(kd[m] * s)),
                                     "under_mean": float(np.mean(-err[m] * s))}
  # driver override share and events while lateral is active
  eng = pr = ev = 0
  for _, a, C in segs:
    act = (a[:, C["lat_active"]] > 0) & ((a[:, C["lta_req"]] > 0) if lta else (a[:, C["lta_req"]] == 0)) & (a[:, C["v"]] > 5)
    p = (a[:, C["pressed"]] > 0) & act
    eng += act.sum()
    pr += p.sum()
    ev += int(np.sum(np.diff(p.astype(int)) == 1))
  out["override_share"] = float(pr / max(eng, 1))
  out["override_events_per_h"] = float(ev / max(eng / 50 / 3600, 1e-9))
  return out


def main():
  res = {}
  for name, prefixes in GROUPS.items():
    segs = load(prefixes)
    res[name] = group_metrics(segs, lta=name.startswith("LTA"))
  (D / "lta_vs_lka_metrics.json").write_text(json.dumps(res, indent=1))
  print(json.dumps(res, indent=1))


if __name__ == "__main__":
  main()
