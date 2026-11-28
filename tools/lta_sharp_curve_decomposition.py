#!/usr/bin/env python3
"""LTA study: why LTA under-tracks sharp curves (2-3 m/s^2): split achieved / desired curvature into its links.

Per hands-off engaged frame above 10 m/s, with openpilot's own vehicle model (learned steer ratio and stiffness, learned
angle offset, road roll from liveParameters):
  kappa_des   controlsState.desiredCurvature (the plan)
  kappa_cmd   curvature implied by the sent angle command (LTA only; torque-sensor frame minus steeringAngleOffsetDeg)
  kappa_meas  curvature implied by the measured wheel angle (same model)
  kappa_yaw   livePose yaw rate / v (what the car did), 0.32 s later
  a_y         livePose lateral acceleration (independent of the yaw / model chain)
Ratios by desired lateral accel bin: cmd/des (limiter, offset), meas/cmd (EPS), yaw/meas (vehicle model, tyres, roll),
yaw/des (overall). Also the same chain with the stock steer ratio 14.3, and a fit of the vehicle-model gap against
lateral accel. Run with an opendbc venv (VehicleModel). Writes sharp_curve_decomposition.json.
"""
import json
import math
import os
from pathlib import Path

import numpy as np

from opendbc.car.toyota.interface import CarInterface
from opendbc.car.vehicle_model import VehicleModel

ROOT = Path(__file__).resolve().parents[1]
D = Path(os.environ.get("LTA_DATA", ROOT / "data/work"))
LAG = 16
GROUPS = {"LTA_car": (("ltacar",), True), "LKA_car_on_LTA": (("lkacar-lta",), True),
          "LKA_car": (("lkacar",), False)}
BINS = [(0.5, 1), (1, 1.5), (1.5, 2), (2, 3), (3, 4)]


def model_curv(VM, angle_deg, v, roll, sr, stiff):
  """openpilot: angle = degrees(get_steer_from_curvature(-kappa, v, roll)); invert per frame with that frame's params."""
  out = np.empty(len(angle_deg))
  for i in range(len(angle_deg)):
    VM.update_params(stiff[i], sr[i])
    out[i] = -VM.calc_curvature(math.radians(angle_deg[i]), v[i], roll[i])
  return out


def collect(prefixes, lta, VM):
  rows = []
  for f in sorted((D / "ticks").glob("*.npz")):
    if not f.stem.startswith(prefixes):
      continue
    z = np.load(f)
    a = z["data"]
    if len(a) < 100:
      continue
    C = {c: i for i, c in enumerate(z["cols"])}
    lat = a[:, C["lat_active"]] > 0
    mode = (a[:, C["lta_req"]] > 0) if lta else (a[:, C["lta_req"]] == 0)
    v, kd = a[:, C["v"]], a[:, C["des_curv"]]
    ok = lat & mode & (a[:, C["pressed"]] == 0) & (v > 10) & np.isfinite(kd) & np.isfinite(a[:, C["sr"]]) & np.isfinite(a[:, C["roll"]])
    n = len(a)
    m = ok[:n - LAG] & ok[LAG:] & np.isfinite(a[LAG:, C["yaw"]])
    i = np.where(m & (np.abs(v[:n - LAG] ** 2 * kd[:n - LAG]) >= 0.5))[0]
    if not len(i):
      continue
    j = i + LAG
    aoff = np.nan_to_num(a[i, C["aoff"]])
    sr, st, roll = a[i, C["sr"]], np.clip(a[i, C["stiff"]], 0.5, 2.0), a[i, C["roll"]]
    k_meas = model_curv(VM, a[j, C["meas"]] - aoff, v[i], roll, sr, st)
    k_meas_stock = model_curv(VM, a[j, C["meas"]] - aoff, v[i], roll, np.full(len(i), 14.3), np.ones(len(i)))
    k_cmd = model_curv(VM, a[i, C["cmd"]] - a[i, C["offset"]] - aoff, v[i], roll, sr, st) if lta else np.full(len(i), np.nan)
    rows.append(np.c_[v[i], kd[i], k_cmd, k_meas, a[j, C["yaw"]] / v[j], a[j, C["ay"]], k_meas_stock, sr, a[j, C["tq_eps"]]])
  return np.concatenate(rows)


def ratios(R, lta):
  v, kd, kc, km, ky, ay, kms, sr, tq = R.T
  lat = np.abs(v ** 2 * kd)
  out = {}
  for lo, hi in BINS:
    m = (lat >= lo) & (lat < hi)
    if m.sum() < 25:
      continue
    s = np.sign(kd[m])
    med = lambda x: float(np.median(x[m] * s))  # noqa: E731
    r = {"seconds": float(m.sum() / 50), "desired_latacc_median": float(np.median(lat[m])),
         "yaw_over_des": med(ky) / med(kd), "meas_over_des": med(km) / med(kd),
         "yaw_over_meas": med(ky) / med(km), "yaw_over_meas_stock_sr": med(ky) / med(kms),
         "ay_over_des_latacc": float(np.median(ay[m] * -s) / np.median(lat[m])),
         "learned_sr_median": float(np.median(sr[m])), "eps_torque_median": float(np.median(np.abs(tq[m])))}
    if lta:
      r["cmd_over_des"] = med(kc) / med(kd)
      r["meas_over_cmd"] = med(km) / med(kc)
    out[f"{lo}-{hi}"] = r
  return out


def main():
  VM = VehicleModel(CarInterface.get_non_essential_params("TOYOTA_RAV4_TSS2_2023"))
  res = {}
  for name, (prefixes, lta) in GROUPS.items():
    R = collect(prefixes, lta, VM)
    res[name] = ratios(R, lta)
    print(name, json.dumps(res[name], indent=1))
  (D / "sharp_curve_decomposition.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
  main()
