#!/usr/bin/env python3
"""LTA study: how Toyota's own camera drives STEERING_LTA (bus 2, 0x191) while its LTA is active.

For each log: every bus-2 0x191 frame with the latest bus-0 STEER_TORQUE_SENSOR (driver / EPS torque, torque-sensor
angle), EPS_STATUS LTA_STATE and carState speed. Output: lta_stock_camera.npz (one row per frame).
"""
import sys
import os
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, os.environ.get("OPENPILOT", str(ROOT.parent / "openpilot")))
from openpilot.tools.lib.logreader import LogReader  # noqa: E402

COLS = ["t", "v", "req", "req2", "cmd", "pct", "wind", "angle_field", "setme_x3", "drv", "eps", "ts_angle", "lta_state", "op_lat"]


def s16(b0, b1):
  x = (b0 << 8) | b1
  return x - 65536 if x & 0x8000 else x


def main():
  logs = [ln.strip() for ln in open(sys.argv[1]) if ln.strip()]
  out = Path(os.environ.get("LTA_DATA", ROOT / "data/work"))
  rows = []
  for k, p in enumerate(logs):
    v = 0.0
    drv = eps = ang = 0.0
    lta_state = -1
    op_lat = 0
    try:
      for m in LogReader(p):
        try:
          w = m.which()
        except Exception:
          continue
        if w == "carState":
          v = m.carState.vEgo
        elif w == "carControl":
          op_lat = int(m.carControl.latActive)
        elif w == "can":
          for c in m.can:
            d = c.dat
            if c.src == 0 and c.address == 0x260 and len(d) >= 7:
              drv = s16(d[1], d[2])
              ang = s16(d[3], d[4]) * 0.0573
              eps = s16(d[5], d[6])
            elif c.src == 0 and c.address == 0x262 and len(d) >= 2:
              lta_state = (d[1] >> 3) & 0x1F
            elif c.src == 2 and c.address == 0x191 and len(d) >= 7:
              rows.append((m.logMonoTime * 1e-9, v, d[0] & 1, (d[3] >> 1) & 1, s16(d[1], d[2]) * 0.0573, d[4], d[5],
                           (d[6] - 256 if d[6] > 127 else d[6]) * 0.5, (d[3] >> 4) & 3, drv, eps, ang, lta_state, op_lat))
    except Exception as e:
      print(k, e, flush=True)
    print(k, len(rows), flush=True)
  np.savez_compressed(out / "lta_stock_camera.npz", data=np.array(rows), cols=np.array(COLS))


if __name__ == "__main__":
  main()
