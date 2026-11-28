#!/usr/bin/env python3
"""LTA study: does the vehicle-model limiter pass more command jitter on the highway than the current table?

Replays both limiters over the logged desired angle (engaged LTA, hands off) and compares, above 20 m/s, the sent
command's content above 1 Hz (minus a 1 s moving average) and its frame-to-frame step, plus the share of frames where the
two commands differ by more than one CAN unit (0.0573 deg). Run in an opendbc venv. Writes highway_steadiness.json.
"""
import json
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
  hf = {"current": [], "patch_1": []}
  step = {"current": [], "patch_1": []}
  differ = n = 0
  for f in sorted((D / "ticks").glob(f"{PREFIX}*.npz")):
    z = np.load(f)
    a = z["data"]
    if len(a) < 500:
      continue
    C = {c: i for i, c in enumerate(z["cols"])}
    act = (a[:, C["lat_active"]] > 0) & (a[:, C["lta_req"]] > 0)
    off = a[:, C["offset"]]
    meas = a[:, C["meas"]] + off
    des = np.clip(a[:, C["desired"]] + off, -94.9461, 94.9461)
    v = a[:, C["v"]]
    cmd = {"current": np.full(len(a), np.nan), "patch_1": np.full(len(a), np.nan)}
    lo = ln = None
    for i in range(len(a)):
      if not act[i]:
        lo = ln = None
        continue
      if lo is None:
        lo = ln = float(np.clip(meas[i], -94.9461, 94.9461))
      lo = apply_std_steer_angle_limits(des[i], lo, v[i], meas[i], True, OLD)
      ln = apply_steer_angle_limits_vm(des[i], ln, v[i], meas[i], True, P, VM)
      cmd["current"][i], cmd["patch_1"][i] = lo, ln
    sel = act & (a[:, C["pressed"]] == 0) & (v > 20)
    sel[:50] = sel[-50:] = False
    if sel.sum() < 100:
      continue
    for k, c in cmd.items():
      cc = np.nan_to_num(c)
      lp = np.convolve(cc, np.ones(50) / 50, mode="same")
      hf[k].append((cc - lp)[sel])
      step[k].append(np.abs(np.diff(cc, prepend=cc[0]))[sel])
    differ += int((np.abs(cmd["current"] - cmd["patch_1"]) > 0.0573)[sel].sum())
    n += int(sel.sum())
  out = {"frames_v_gt_20": n, "share_commands_differ_gt_1_can_unit": differ / n}
  for k in hf:
    h, s = np.concatenate(hf[k]), np.concatenate(step[k])
    out[k] = {"cmd_rms_above_1hz_deg": float(np.sqrt(np.mean(h ** 2))), "cmd_step_p99_deg": float(np.percentile(s, 99)),
              "cmd_step_max_deg": float(s.max())}
  (D / "highway_steadiness.json").write_text(json.dumps(out, indent=1))
  print(json.dumps(out, indent=1))


if __name__ == "__main__":
  main()
