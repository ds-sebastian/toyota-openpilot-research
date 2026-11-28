#!/usr/bin/env python3
"""LTA study: where does the wheel go after a catch-up event under each controller? EPS model simulation.

Events: LTA torque returning after a driver override (driver torque falls below 150 and stays below for 1 s) and engagement
starts. For each event, every controller's command sequence over the next 1 s is fed to the identified EPS model
(lta_eps_model.py, validated 0.12 deg RMS held-out) from the logged wheel state, with an EPS rate cap bracketing what the
EPS can do above observed rates (30 / 50 / unlimited deg/s). Reports the wheel's lateral-accel error to the plan
and the snap-back (peak wheel rate and lateral jerk in the first 0.5 s).
Controllers: current table; patch 1 (vehicle-model limits); patch 1+2 (also follows the wheel while driver >= 150).
Run in an opendbc venv. Writes catchup_sim.json.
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
WB, SF = 2.68986, -0.0007860298321088328
CAPS = (30.0, 50.0, 1e9)
H = 50  # 1 s


def main():
  eps = json.loads((D / "eps_model.json").read_text())
  p = eps["params"]
  d = eps["delay_frames"]
  VM = VehicleModel(get_safety_CP())
  P = CarControllerParams(get_safety_CP())
  allow = CarControllerParams.MAX_LTA_DRIVER_TORQUE_ALLOWANCE
  res = {kind: {c: {n: [] for n in ("current", "patch_1", "patch_1_2")} for c in CAPS} for kind in ("torque_return", "engage")}
  speeds = {kind: [] for kind in res}

  def sim(cmd, m0, m1, v, sr, cap):
    m = [m1, m0]
    for k in range(len(cmd)):
      load = v[k] ** 2 * m[-1] / (sr[k] * WB * (1 - SF * v[k] ** 2) * 57.2958)
      ck = cmd[max(k - d, 0)]
      dm = p["inertia"] * (m[-1] - m[-2]) + p["gain"] * (ck - m[-1]) + p["load"] * load
      dm = float(np.clip(dm, -cap / 50, cap / 50))
      m.append(m[-1] + dm)
    return np.array(m[2:])

  for f in sorted((D / "ticks").glob(f"{PREFIX}*.npz")):
    z = np.load(f)
    a = z["data"]
    if len(a) < 100:
      continue
    C = {c: i for i, c in enumerate(z["cols"])}
    act = (a[:, C["lat_active"]] > 0) & (a[:, C["lta_req"]] > 0)
    off = a[:, C["offset"]]
    meas = a[:, C["meas"]] + off
    des = np.clip(a[:, C["desired"]] + off, -94.9461, 94.9461)
    v = a[:, C["v"]]
    sr = np.where(np.isfinite(a[:, C["sr"]]), a[:, C["sr"]], 16.8)
    drv = np.abs(a[:, C["tq_drv"]])
    starts = [("engage", i) for i in np.where(act[1:] & ~act[:-1])[0] + 1]
    starts += [("torque_return", i) for i in np.where((drv[:-1] >= allow) & (drv[1:] < allow) & act[1:] & act[:-1])[0] + 1]
    for kind, i in starts:
      if i < 2 or i + H >= len(a) or not act[i:i + H].all() or (drv[i:i + H] >= allow).any() or v[i] < 3:
        continue
      if kind == "engage":
        init = {n: float(np.clip(meas[i - 1], -94.9461, 94.9461)) for n in ("current", "patch_1", "patch_1_2")}
      else:
        # state of each controller at the return: current / patch 1 kept tracking the plan during the override, patch 1+2 the wheel
        j0 = i - 1
        while j0 > 0 and act[j0] and drv[j0] >= allow:
          j0 -= 1
        lo = lv = ln = float(np.clip(meas[j0], -94.9461, 94.9461))
        for j in range(j0 + 1, i):
          lo = apply_std_steer_angle_limits(des[j], lo, v[j], meas[j], True, OLD)
          lv = apply_steer_angle_limits_vm(des[j], lv, v[j], meas[j], True, P, VM)
          ln = apply_steer_angle_limits_vm(meas[j], ln, v[j], meas[j], True, P, VM)
        init = {"current": lo, "patch_1": lv, "patch_1_2": ln}
      cmds = {}
      for n, last in init.items():
        seq = []
        for j in range(i, i + H):
          if n == "current":
            last = apply_std_steer_angle_limits(des[j], last, v[j], meas[j], True, OLD)
          else:
            last = apply_steer_angle_limits_vm(des[j], last, v[j], meas[j], True, P, VM)
          seq.append(last)
        cmds[n] = np.array(seq)
      dpk = np.array([math.degrees(VM.get_steer_from_curvature(1.0, max(x, 1), 0)) for x in v[i:i + H]])
      speeds[kind].append(v[i])
      for cap in CAPS:
        for n, seq in cmds.items():
          w = sim(seq, meas[i - 1], meas[i - 2], v[i:i + H], sr[i:i + H], cap)
          err = np.abs(w - des[i:i + H]) / dpk * v[i:i + H] ** 2
          wr = np.abs(np.diff(np.r_[meas[i - 1], w])) * 50  # wheel rate, deg/s
          jerk = np.abs(np.diff(np.r_[meas[i - 1], w] / np.r_[dpk[0], dpk] * np.r_[v[i], v[i:i + H]] ** 2)) * 50  # lateral jerk, m/s^3
          res[kind][cap][n].append((float(np.mean(err)), float(err[-1]), float(np.max(err)), float(np.max(wr[:25])), float(np.max(jerk[:25]))))
  out = {}
  for kind, by_cap in res.items():
    sp = np.array(speeds[kind])
    out[kind] = {"events": len(sp)}
    for cap, by_n in by_cap.items():
      key = f"eps_cap_{'none' if cap > 1e8 else int(cap)}"
      out[kind][key] = {}
      for n, rows in by_n.items():
        R = np.array(rows)
        out[kind][key][n] = {band: {"mean_err_1s_p50_p90": np.percentile(R[m, 0], [50, 90]).tolist(),
                                    "err_at_1s_p90": float(np.percentile(R[m, 1], 90)),
                                    "max_err_p90": float(np.percentile(R[m, 2], 90)),
                                    "peak_wheel_rate_0p5s_p50_p90_p99": np.percentile(R[m, 3], [50, 90, 99]).tolist(),
                                    "peak_lat_jerk_0p5s_p50_p90_p99": np.percentile(R[m, 4], [50, 90, 99]).tolist(), "events": int(m.sum())}
                             for band, m in (("3-15", (sp >= 3) & (sp < 15)), ("15-40", sp >= 15)) if m.sum() > 20}
  (D / "catchup_sim.json").write_text(json.dumps(out, indent=1))
  print(json.dumps(out, indent=1))


if __name__ == "__main__":
  main()
