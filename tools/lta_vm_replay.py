#!/usr/bin/env python3
"""LTA study: replay the proposed Toyota LTA limiter (vehicle model + follow the wheel on override)

For every engaged LTA run in the per-frame table (lta_extract_ticks.py): feed the logged desired angle (torque-sensor
frame) through the proposed controller limiter (apply_steer_angle_limits_vm with CarControllerParams(get_safety_CP())) and through
today's limiter (apply_std_steer_angle_limits with the old table), then send the proposed command through libsafety
with the logged wheel speed and torque-sensor angle as rx messages. Reports safety rejections (must be 0) and the
lateral accel each limiter loses against the desired angle, by speed bin.

Run inside an opendbc checkout with patches/lta/opendbc/01 and 02 applied (its venv, PYTHONPATH at the checkout):
  cd opendbc && source .venv/bin/activate && PYTHONPATH=$PWD LTA_DATA=/path/to/work python /path/to/tools/lta_vm_replay.py
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path

import numpy as np

from opendbc.car.lateral import AngleSteeringLimits, apply_std_steer_angle_limits, apply_steer_angle_limits_vm
from opendbc.car.structs import CarParams
from opendbc.car.toyota.carcontroller import get_safety_CP
from opendbc.car.toyota.values import CarControllerParams, ToyotaSafetyFlags
from opendbc.car.vehicle_model import VehicleModel
from opendbc.safety.tests.common import CANPackerSafety
from opendbc.safety.tests.libsafety import libsafety_py

FOLLOW = os.environ.get("LTA_REPLAY_FOLLOW", "1") == "1"  # patch 2 (follow the wheel while the driver overrides)
ROOT = Path(__file__).resolve().parents[1]
D = Path(os.environ.get("LTA_DATA", ROOT / "data/work"))
OLD = AngleSteeringLimits(94.9461, ([5, 25], [0.3, 0.15]), ([5, 25], [0.36, 0.26]))
BINS = [0, 5, 10, 15, 20, 25, 30, 40]


def main():
  VM = VehicleModel(get_safety_CP())
  packer = CANPackerSafety("toyota_nodsu_pt_generated")
  safety = libsafety_py.libsafety
  safety.set_safety_hooks(CarParams.SafetyModel.toyota, 73 | ToyotaSafetyFlags.LTA)
  safety.init_tests()

  t_us = 0
  sent = rejected = 0
  rej_examples = []
  prev_seg = None
  last_new = last_old = last_vm = None
  loss = {k: {"old": [], "vm": [], "new": [], "n": 0} for k in range(len(BINS) - 1)}
  returns = {"old": [], "vm": [], "new": []}  # (v, |command - wheel|) when LTA torque returns after a driver override
  drv_prev = 0.0
  def seg_key(f):
    route, seg = f.stem.split("__")[1].rsplit("--", 1)
    return route, int(seg)

  for f in sorted((D / "ticks").glob("ltacar*.npz"), key=seg_key):
    z = np.load(f)
    a = z["data"]
    if len(a) < 10:
      continue
    C = {c: i for i, c in enumerate(z["cols"])}
    eng = (a[:, C["lat_active"]] > 0) & (a[:, C["lta_req"]] > 0)
    route, seg = f.stem.split("__")[1].rsplit("--", 1)
    if (route, int(seg) - 1) != prev_seg:  # carry the limiter state across consecutive segments of one drive
      last_new = last_old = last_vm = None
      safety.set_controls_allowed(False)
    prev_seg = (route, int(seg))
    for i in range(len(a)):
      v = a[i, C["v"]]
      off = a[i, C["offset"]]
      meas_ts = a[i, C["meas"]] + off
      # rx: wheel speeds and torque sensor angle, at 50 Hz is enough for the safety's sample buffers
      t_us = (t_us + 20000) & 0xFFFFFFFF
      safety.set_timer(t_us)
      ws = packer.make_can_msg_safety("WHEEL_SPEEDS", 0, {f"WHEEL_SPEED_{n}": v * 3.6 for n in ("FR", "FL", "RR", "RL")})
      safety.safety_rx_hook(ws)
      tq = packer.make_can_msg_safety("STEER_TORQUE_SENSOR", 0, {"STEER_ANGLE": meas_ts, "STEER_ANGLE_INITIALIZING": 0})
      safety.safety_rx_hook(tq)
      if not eng[i]:
        if last_new is not None:
          safety.set_controls_allowed(False)
        last_new = last_old = last_vm = None
        continue
      if last_new is None:
        # while inactive both the controller (last angle) and the safety (desired_angle_last) track the clamped meas
        last_new = last_old = last_vm = float(np.clip(meas_ts, -94.9461, 94.9461))
        safety.set_controls_allowed(True)
        safety.set_desired_angle_last(int(np.clip(round(meas_ts * 17.452007), -1657, 1657)))
      des = a[i, C["desired"]] + off
      drv = abs(a[i, C["tq_drv"]])
      override = drv >= CarControllerParams.MAX_LTA_DRIVER_TORQUE_ALLOWANCE
      # proposed controller: vehicle-model limits, and follow the wheel while the driver overrides
      last_new = apply_steer_angle_limits_vm(meas_ts if (override and FOLLOW) else des, last_new, v, meas_ts, True, CarControllerParams(get_safety_CP()), VM)
      last_vm = apply_steer_angle_limits_vm(des, last_vm, v, meas_ts, True, CarControllerParams(get_safety_CP()), VM)
      last_old = apply_std_steer_angle_limits(des, last_old, v, meas_ts, True, OLD)
      if drv_prev >= CarControllerParams.MAX_LTA_DRIVER_TORQUE_ALLOWANCE and not override:
        for k, x in (("old", last_old), ("vm", last_vm), ("new", last_new)):
          returns[k].append((v, abs(x - meas_ts)))
      drv_prev = drv
      msg = packer.make_can_msg_safety("STEERING_LTA", 0, {"STEER_REQUEST": 1, "STEER_REQUEST_2": 1, "STEER_ANGLE_CMD": last_new,
                                                           "TORQUE_WIND_DOWN": 100, "SETME_X1": 1, "SETME_X3": 1, "PERCENTAGE": 100})
      sent += 1
      if not safety.safety_tx_hook(msg):
        rejected += 1
        if len(rej_examples) < 10:
          rej_examples.append({"seg": f.stem, "i": i, "v": round(v, 2), "cmd": round(last_new, 2), "des": round(des, 2)})
        safety.set_controls_allowed(True)
        safety.set_desired_angle_last(round(last_new * 17.452007))
      if a[i, C["pressed"]] > 0 or v <= 1:
        continue
      b = int(np.searchsorted(BINS, v, side="right") - 1)
      if 0 <= b < len(BINS) - 1:
        k = 1.0 / math.degrees(VM.get_steer_from_curvature(1.0, v, 0))  # curvature per degree
        des_c = float(np.clip(des, -94.9461, 94.9461))
        loss[b]["old"].append(abs(des_c - last_old) * k * v * v)
        loss[b]["new"].append(abs(des_c - last_new) * k * v * v)
        loss[b]["vm"].append(abs(des_c - last_vm) * k * v * v)
        loss[b]["n"] += 1
  out = {"lta_frames_sent": sent, "safety_rejections": rejected, "rejection_examples": rej_examples, "bins": {}}
  for b, d in loss.items():
    if d["n"] == 0:
      continue
    o, n, vm = np.array(d["old"]), np.array(d["new"]), np.array(d["vm"])
    out["bins"][f"{BINS[b]}-{BINS[b + 1]}"] = {
      "minutes": d["n"] / 3000,
      "vm_only_share_loss_gt_0p5": float(np.mean(vm > 0.5)),
      "old_latacc_loss_p99": float(np.percentile(o, 99)), "new_latacc_loss_p99": float(np.percentile(n, 99)),
      "old_share_loss_gt_0p2": float(np.mean(o > 0.2)), "new_share_loss_gt_0p2": float(np.mean(n > 0.2)),
      "old_share_loss_gt_0p5": float(np.mean(o > 0.5)), "new_share_loss_gt_0p5": float(np.mean(n > 0.5)),
    }
  out["torque_return"] = {}
  for k, r in returns.items():
    R = np.array(r)
    for lo, hi in [(5, 15), (15, 40)]:
      m = (R[:, 0] >= lo) & (R[:, 0] < hi)
      la = R[m, 1] / np.array([math.degrees(VM.get_steer_from_curvature(1.0, x, 0)) for x in R[m, 0]]) * R[m, 0] ** 2
      out["torque_return"][f"{k} {lo}-{hi}"] = {"events": int(m.sum()), "gap_deg_p50_p90": np.percentile(R[m, 1], [50, 90]).tolist(),
                                                "step_latacc_p50_p90_p99": np.percentile(la, [50, 90, 99]).tolist()}
  (D / ("lta_vm_replay.json" if FOLLOW else "lta_vm_replay_patch1_only.json")).write_text(json.dumps(out, indent=1))
  print(json.dumps(out, indent=1))


if __name__ == "__main__":
  main()
