#!/usr/bin/env python3
"""Unit test for the LKA error low-pass patch (docs/lka/starpilot_lowpass_and_settings.md) in a StarPilot 7.0.3 (3296da63) checkout with the patch applied.

Checks:
  1. the filter is on for TOYOTA_RAV4_TSS2_2022 and off for other Toyotas (RAV4 2019-21, Camry, Corolla);
  2. with the filter made transparent (1e12 Hz cutoff) the patched controller equals the unpatched PID path (|diff| < 1e-6, rounding only);
  3. a step in the error reaches P through the 1 Hz low-pass while the integrator sees the raw error.

Run from the StarPilot checkout's openpilot directory with its Python environment:
  PYTHONPATH=.:..:../opendbc_repo python /path/to/tools/lka_error_lowpass_test.py
"""
import math
from types import SimpleNamespace

import numpy as np

from opendbc.car.toyota.interface import CarInterface
from opendbc.car.toyota.values import CAR
from openpilot.selfdrive.controls.lib.latcontrol_torque import LatControlTorque
from openpilot.starpilot.lateral.controller_selection import ControllerMode

DT = 0.01
PARAMS = SimpleNamespace(angleOffsetDeg=0.0, roll=0.0)


class StubVM:  # measured lateral accel = CS.steeringAngleDeg
  def calc_curvature(self, sa_rad, u, roll):
    return -math.degrees(sa_rad) / max(u, 0.1) ** 2


def controller(car):
  cp = CarInterface.get_non_essential_params(car)
  ci = CarInterface(cp)
  cp = cp.as_reader() if hasattr(cp, 'as_reader') else cp
  lc = LatControlTorque(cp, ci, DT, controller_mode=ControllerMode.STARPILOT)
  lc.update_torque_parameters(1.9, 0.0, 0.14)
  return lc, lc.starpilot_extension.policy


def step(lc, cs, v, dcurv, meas, pressed=False, limited=False, active=True):
  cs.vEgo = cs.vEgoRaw = v
  cs.steeringAngleDeg = meas
  cs.steeringPressed = pressed
  torque, _, log = lc.update(active, cs, StubVM(), PARAMS, limited, dcurv, False, 0.25)
  return torque, log


def new_cs():
  return SimpleNamespace(vEgo=0.0, vEgoRaw=0.0, steeringAngleDeg=0.0, steeringPressed=False, steeringRateDeg=0.0,
                         leftBlinker=False, rightBlinker=False, standstill=False)


def test_enabled_per_car():
  assert controller(CAR.TOYOTA_RAV4_TSS2_2022)[1].error_filter is not None
  for car in (CAR.TOYOTA_RAV4_TSS2, CAR.TOYOTA_CAMRY_TSS2, CAR.TOYOTA_COROLLA_TSS2):
    assert getattr(controller(car)[1], 'error_filter', None) is None, car


def test_transparent_filter_equals_unpatched_path():
  a, _ = controller(CAR.TOYOTA_RAV4_TSS2_2022)
  b, pb = controller(CAR.TOYOTA_RAV4_TSS2_2022)
  a.starpilot_extension.policy.error_filter = None   # unpatched PID path
  pb.enable_error_filter(1e12)                       # split path, filter transparent at 100 Hz
  rng = np.random.default_rng(0)
  ca, cb = new_cs(), new_cs()
  dc = np.cumsum(rng.normal(0, 2e-6, 4000))
  meas = np.cumsum(rng.normal(0, 0.01, 4000))
  worst = 0.0
  for k in range(4000):
    kw = dict(pressed=k % 997 < 30, limited=k % 7 == 0, active=not 2000 <= k < 2050)
    ta, _ = step(a, ca, 27.0, dc[k], meas[k], **kw)
    tb, _ = step(b, cb, 27.0, dc[k], meas[k], **kw)
    worst = max(worst, abs(ta - tb))
  assert worst < 1e-6, worst  # float rounding only; the 1 Hz filter itself changes the torque by ~1e-1


def test_step_goes_through_lowpass_on_p_only():
  lc, pol = controller(CAR.TOYOTA_RAV4_TSS2_2022)
  ref, pref = controller(CAR.TOYOTA_RAV4_TSS2_2022)
  pref.error_filter = None
  c1, c2 = new_cs(), new_cs()
  for _ in range(300):  # settle at zero
    step(lc, c1, 27.0, 0.0, 0.0)
    step(ref, c2, 27.0, 0.0, 0.0)
  for _ in range(20):  # 0.2 s of a constant error (measurement offset)
    _, l1 = step(lc, c1, 27.0, 0.0, -0.3)
    _, l2 = step(ref, c2, 27.0, 0.0, -0.3)
  expected = 1 - math.exp(-20 * DT * 2 * math.pi * 1.0)  # first-order filter response after 0.2 s, ~0.72
  ratio = l1.p / l2.p
  assert abs(ratio - expected) < 0.05, (ratio, expected)
  assert abs(l1.i - l2.i) < 1e-9, (l1.i, l2.i)  # integrator unchanged (raw error)


if __name__ == '__main__':
  tests = [test_enabled_per_car, test_transparent_filter_equals_unpatched_path, test_step_goes_through_lowpass_on_p_only]
  for t in tests:
    t()
    print('ok', t.__name__)
  print(f'{len(tests)}/{len(tests)} passed')
