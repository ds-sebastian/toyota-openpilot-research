#!/usr/bin/env python3
"""Fuzz the Toyota LTA car controller against the compiled panda safety (libsafety in the loop).

Each seed runs 3000 controller frames (100 Hz) of a random but physically plausible drive: speed 0-45 m/s changing by at most
0.1 m/s per frame (10 m/s^2), wheel angle random walk with fast spins, sign flips and jumps, beyond 94.9 deg too, random
desired angle, lateral control toggling, driver torque including the 150 / 500 thresholds, torque-sensor offset +-5 deg,
optionally controls_allowed toggling. Every STEERING_LTA (0x191) the controller sends goes through safety_tx_hook; a seed
fails at its first rejected frame. Adapted from the third adversarial review's probe.

Run with PYTHONPATH at the opendbc tree to test:
  python lta_safety_fuzz.py --seeds 300 [--copies 6] [--controls-toggle] [--negative-torque] [--out result.json]
"""
import argparse
import inspect
import json
import math
import random

from opendbc.car import DT_CTRL, structs
from opendbc.car.toyota.interface import CarInterface
from opendbc.car.toyota.values import CAR
from opendbc.safety.tests.common import CANPackerSafety
from opendbc.safety.tests.libsafety import libsafety_py

Q = 0.0573  # STEER_ANGLE scale
T0 = [0]


class Harness:
  def __init__(self, copies):
    self.CP = CarInterface.get_non_essential_params(CAR.TOYOTA_RAV4_TSS2_2023)
    # sunnypilot's interfaces take an extra CarParamsSP / CarControlSP
    self.sp = "CP_SP" in inspect.signature(CarInterface.__init__).parameters
    self.CI = CarInterface(self.CP, structs.CarParamsSP()) if self.sp else CarInterface(self.CP)
    self.safety = libsafety_py.libsafety
    self.safety.set_safety_hooks(self.CP.safetyConfigs[0].safetyModel.raw, self.CP.safetyConfigs[0].safetyParam)
    self.safety.init_tests()
    self.packer = CANPackerSafety("toyota_nodsu_pt_generated")
    self.frame = T0[0]
    self.copies = copies

  def step(self, speed, angle, lat, desired, offset, drv, ca):
    angle_q = math.floor(angle / Q + 0.5) * Q
    for _ in range(self.copies):
      self.safety.safety_rx_hook(self.packer.make_can_msg_safety("WHEEL_SPEEDS", 0, {f"WHEEL_SPEED_{n}": speed * 3.6 for n in ("FR", "FL", "RR", "RL")}))
      self.safety.safety_rx_hook(self.packer.make_can_msg_safety("STEER_TORQUE_SENSOR", 0, {"STEER_ANGLE": angle_q, "STEER_TORQUE_DRIVER": drv}))
    self.safety.set_controls_allowed(ca)
    v = round(speed * 3.6 / 0.01) * 0.01 / 3.6
    rate = (angle_q - getattr(self, 'prev_angle', angle_q)) / DT_CTRL
    self.prev_angle = angle_q
    self.CI.CS.out = structs.CarState(vEgo=v, vEgoRaw=v, steeringAngleDeg=angle_q - offset, steeringAngleOffsetDeg=offset, steeringTorque=drv,
                                      steeringRateDeg=rate)
    CC = structs.CarControl(latActive=lat, enabled=lat)
    CC.actuators.steeringAngleDeg = desired - offset
    sp_args = (structs.CarControlSP(),) if self.sp else ()
    _, sends = self.CI.CC.update(CC.as_reader(), *sp_args, self.CI.CS, int(self.frame * DT_CTRL * 1e9))
    self.frame += 1
    self.safety.set_timer(int(self.frame * DT_CTRL * 1e6) % (1 << 32))
    for addr, dat, bus in sends:
      if addr == 0x191:
        return self.safety.safety_tx_hook(libsafety_py.make_CANPacket(addr, bus, dat))
    return True


def run(seed, copies, controls_toggle, sign, n=3000):
  rnd = random.Random(seed)
  h = Harness(copies)
  speed = rnd.uniform(0, 40)
  angle = rnd.uniform(-120, 120)
  desired = angle
  offset = rnd.choice([0., rnd.uniform(-5, 5)])
  lat, drv, ca = False, 0., True
  for i in range(n):
    speed = min(45., max(0., speed + max(-0.1, min(0.1, rnd.gauss(0, 0.05)))))
    if rnd.random() < 0.01:
      angle = -angle
    elif rnd.random() < 0.01:
      angle = rnd.uniform(-150, 150)
    else:
      angle += rnd.gauss(0, rnd.choice([0.05, 0.5, 3.]))
    angle = max(min(angle, 500), -500)
    desired = rnd.uniform(-150, 150) if rnd.random() < 0.02 else desired + rnd.gauss(0, 1.)
    if rnd.random() < 0.02:
      lat = not lat
    if rnd.random() < 0.02:
      drv = rnd.choice([0., 0., 100., 160., 400., 499., 500., 501., 800., 600.]) * sign
    if controls_toggle and rnd.random() < 0.01:
      ca = not ca
    if rnd.random() < 0.002:
      offset = rnd.uniform(-5, 5)
    if not h.step(speed, angle, lat and ca, desired, offset, drv, ca):
      T0[0] = h.frame + 1000
      return i
  T0[0] = h.frame + 1000
  return None


def main():
  ap = argparse.ArgumentParser()
  ap.add_argument("--seeds", type=int, default=300)
  ap.add_argument("--copies", type=int, default=6, help="rx samples per frame (the safety keeps the last 6)")
  ap.add_argument("--controls-toggle", action="store_true")
  ap.add_argument("--negative-torque", action="store_true")
  ap.add_argument("--out")
  a = ap.parse_args()
  fails = [s for s in range(a.seeds) if run(s, a.copies, a.controls_toggle, -1 if a.negative_torque else 1) is not None]
  res = {"seeds": a.seeds, "copies": a.copies, "controls_toggle": a.controls_toggle, "negative_torque": a.negative_torque,
         "failed_seeds": len(fails), "first_failed": fails[:10]}
  print(json.dumps(res))
  if a.out:
    json.dump(res, open(a.out, "w"), indent=1)


if __name__ == "__main__":
  main()
