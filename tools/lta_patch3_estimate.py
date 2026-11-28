#!/usr/bin/env python3
"""LTA study: can patch 3 (gradual yield) be estimated offline? Fit EPS torque on LTA frames with full torque above 8 m/s:
  EPS torque ~ k_err * (command - wheel) + k_latacc * desired lateral accel + k_drv * driver torque + c
and compare the angle-error torque opposing a hands-on driver (40-150) in curves, current vs patch 3's blend.
Writes lta_patch3_estimate.json. Result: the angle-error term is too small (and the fit too weak) to estimate it.
"""
import json
import os
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
D = Path(os.environ.get("LTA_DATA", ROOT / "data/work"))
PREFIX = os.environ.get("LTA_PREFIX", "ltacar")


def main():
  rows = []
  for f in sorted((D / "ticks").glob(f"{PREFIX}*.npz")):
    z = np.load(f)
    a = z["data"]
    if len(a) < 100:
      continue
    C = {c: i for i, c in enumerate(z["cols"])}
    m = (a[:, C["lat_active"]] > 0) & (a[:, C["lta_req"]] > 0) & (a[:, C["wind_down"]] == 100) & (a[:, C["v"]] > 8)
    err = a[:, C["cmd"]] - (a[:, C["meas"]] + a[:, C["offset"]])
    lat = a[:, C["v"]] ** 2 * np.nan_to_num(a[:, C["des_curv"]])
    m &= np.isfinite(err)
    rows.append(np.c_[err[m], lat[m], a[m, C["tq_drv"]], a[m, C["tq_eps"]]])
  err, lat, drv, eps = np.concatenate(rows).T
  X = np.c_[err, lat, drv, np.ones(len(err))]
  p, *_ = np.linalg.lstsq(X, eps, rcond=None)
  r2 = 1 - np.var(eps - X @ p) / np.var(eps)
  m = (np.abs(drv) >= 40) & (np.abs(drv) < 150) & (np.abs(lat) >= 0.7)
  blend = np.clip((np.abs(drv) - 40) / 110, 0, 1)
  old = np.maximum(-np.sign(drv) * p[0] * err, 0)[m]
  new = np.maximum(-np.sign(drv) * p[0] * err * (1 - blend), 0)[m]
  out = {"fit": {"k_err_per_deg": p[0], "k_latacc": p[1], "k_drv": p[2], "c": p[3], "r2": r2, "n": len(err)},
         "curve_hands_on_frames": int(m.sum()), "opposing_torque_mean_current": float(old.mean()),
         "opposing_torque_mean_patch3": float(new.mean())}
  (D / "lta_patch3_estimate.json").write_text(json.dumps(out, indent=1))
  print(json.dumps(out, indent=1))


if __name__ == "__main__":
  main()
