#!/usr/bin/env python3
"""LTA study: after LTA torque returns (driver torque falls below 150), how far is the command from the plan 0.2 s and 0.5 s
later, current limiter vs patch 1 + 2 (vehicle-model limits, follow the wheel while driver torque >= 150)?

Run inside an opendbc checkout with patches 01-02 (its venv, PYTHONPATH at the checkout). Writes lta_handback_return.json.
"""
import json
import math
import os
from pathlib import Path

import numpy as np

from opendbc.car.lateral import AngleSteeringLimits, apply_std_steer_angle_limits, apply_steer_angle_limits_vm
from opendbc.car.toyota.carcontroller import get_safety_CP
from opendbc.car.toyota.values import CarControllerParams
from opendbc.car.vehicle_model import VehicleModel

ROOT = Path(__file__).resolve().parents[1]
D = Path(os.environ.get("LTA_DATA", ROOT / "data/work"))
PREFIX = os.environ.get("LTA_PREFIX", "ltacar")
OLD = AngleSteeringLimits(94.9461, ([5, 25], [0.3, 0.15]), ([5, 25], [0.36, 0.26]))


def main():
  VM = VehicleModel(get_safety_CP())
  P = CarControllerParams(get_safety_CP())
  allow = CarControllerParams.MAX_LTA_DRIVER_TORQUE_ALLOWANCE
  res = {k: {10: [], 25: []} for k in ("current", "patch_1_2")}
  returns = frames = 0
  for f in sorted((D / "ticks").glob(f"{PREFIX}*.npz")):
    z = np.load(f)
    a = z["data"]
    if len(a) < 100:
      continue
    C = {c: i for i, c in enumerate(z["cols"])}
    act = (a[:, C["lat_active"]] > 0) & (a[:, C["lta_req"]] > 0)
    frames += int(act.sum())
    off = a[:, C["offset"]]
    meas = a[:, C["meas"]] + off
    des = np.clip(a[:, C["desired"]] + off, -94.9461, 94.9461)
    v = a[:, C["v"]]
    drv = np.abs(a[:, C["tq_drv"]])
    hist = {"current": np.full(len(a), np.nan), "patch_1_2": np.full(len(a), np.nan)}
    lo = ln = None
    for i in range(len(a)):
      if not act[i]:
        lo = ln = None
        continue
      if lo is None:
        lo = ln = float(np.clip(meas[i], -94.9461, 94.9461))
      lo = apply_std_steer_angle_limits(des[i], lo, v[i], meas[i], True, OLD)
      ln = apply_steer_angle_limits_vm(meas[i] if drv[i] >= allow else des[i], ln, v[i], meas[i], True, P, VM)
      hist["current"][i], hist["patch_1_2"][i] = lo, ln
    for i in np.where((drv[:-1] >= allow) & (drv[1:] < allow) & act[1:] & act[:-1])[0] + 1:
      returns += 1
      for k in (10, 25):
        j = i + k
        if j < len(a) and act[i:j + 1].all() and (drv[i:j + 1] < allow).all() and v[j] > 5:
          dpk = math.degrees(VM.get_steer_from_curvature(1.0, v[j], 0))
          for n in hist:
            res[n][k].append(abs(hist[n][j] - des[j]) / dpk * v[j] ** 2)
  out = {"returns": returns, "engaged_hours": frames / 180000, "returns_per_engaged_hour": returns / (frames / 180000),
         "gap_to_plan_latacc_p50_p90_p99": {f"{n} {k * 20} ms": np.percentile(res[n][k], [50, 90, 99]).tolist()
                                             for n in res for k in (10, 25)},
         "events": {f"{k * 20} ms": len(res["current"][k]) for k in (10, 25)}}
  (D / "lta_handback_return.json").write_text(json.dumps(out, indent=1))
  print(json.dumps(out, indent=1))


if __name__ == "__main__":
  main()
