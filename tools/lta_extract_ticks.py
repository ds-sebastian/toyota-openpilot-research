#!/usr/bin/env python3
"""Extract a 50 Hz per-LTA-frame table from Toyota rlogs (LTA study, LTA angle limits).

One row per STEERING_LTA (0x191, bus 0) frame in sendcan, joined with the latest carState, carControl,
liveParameters, livePose and EPS_STATUS. Output: one .npz per segment under <out>/ticks/.

Needs openpilot's LogReader (run from an openpilot checkout's venv, with OPENPILOT set to that checkout).
  python tools/lta_extract_ticks.py LOGS.txt     # LOGS.txt: one "<group> <path/to/rlog>" per line, group e.g. ltacar / lkacar
Segments are written as <group>__<segment dir name>.npz under $LTA_DATA/ticks (default data/work/ticks).
"""
from __future__ import annotations

import argparse
import os
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, os.environ.get("OPENPILOT", str(ROOT.parent / "openpilot")))
from openpilot.tools.lib.logreader import LogReader  # noqa: E402

COLS = [
  "t", "v", "lat_active", "desired", "offset", "cmd", "lta_req", "wind_down", "meas", "rate", "tq_eps", "tq_drv",
  "pressed", "lta_state", "lka_state", "sr", "stiff", "aoff", "yaw", "des_curv", "cs_curv", "abs_angle", "roll", "ay",
]


def s16(b0, b1):
  v = (b0 << 8) | b1
  return v - 65536 if v & 0x8000 else v


def extract(seg: Path):
  rows = []
  cs = cc = lp = None
  yaw = ay = np.nan
  lta_state = lka_state = -1
  des_curv = cs_curv = np.nan
  abs_angle = np.nan
  try:
    for m in LogReader(str(seg)):
      try:
        w = m.which()
      except Exception:
        continue
      if w == "carState":
        cs = m.carState
      elif w == "carControl":
        cc = m.carControl
      elif w == "liveParameters":
        lp = m.liveParameters
      elif w == "livePose":
        yaw = m.livePose.angularVelocityDevice.z
        ay = m.livePose.accelerationDevice.y
      elif w == "controlsState":
        des_curv = m.controlsState.desiredCurvature
        cs_curv = m.controlsState.curvature
      elif w == "can":
        for c in m.can:
          if c.src == 0 and c.address == 0x262 and len(c.dat) >= 4:
            d = c.dat
            lta_state = (d[1] >> 3) & 0x1F
            lka_state = (d[3] >> 1) & 0x7F
          elif c.src == 0 and c.address == 0x25 and len(c.dat) >= 5:
            d = c.dat
            raw = ((d[0] & 0x0F) << 8) | d[1]
            if raw & 0x800:
              raw -= 4096
            frac = (d[4] >> 4) & 0x0F
            if frac & 0x8:
              frac -= 16
            abs_angle = raw * 1.5 + frac * 0.1
      elif w == "sendcan" and cs is not None and cc is not None:
        for c in m.sendcan:
          if c.src == 0 and c.address == 0x191 and len(c.dat) >= 6:
            d = c.dat
            rows.append((
              m.logMonoTime * 1e-9, cs.vEgo, cc.latActive, cc.actuators.steeringAngleDeg, cs.steeringAngleOffsetDeg,
              s16(d[1], d[2]) * 0.0573, d[0] & 1, d[5], cs.steeringAngleDeg, cs.steeringRateDeg, cs.steeringTorqueEps,
              cs.steeringTorque, cs.steeringPressed, lta_state, lka_state,
              lp.steerRatio if lp is not None else np.nan, lp.stiffnessFactor if lp is not None else np.nan,
              lp.angleOffsetDeg if lp is not None else np.nan, yaw, des_curv, cs_curv, abs_angle,
              lp.roll if lp is not None else np.nan, ay,
            ))
  except Exception as e:  # truncated logs
    if not rows:
      return seg, f"error {e!r}"
  return seg, np.array(rows, dtype=np.float64) if rows else None


def segments_for(list_file):
  segs = []
  for line in open(list_file):
    if line.strip() and not line.startswith("#"):
      group, path = line.split(maxsplit=1)
      path = Path(path.strip())
      segs.append((group, path.parent.name, path))
  return sorted(segs)


def main():
  ap = argparse.ArgumentParser()
  ap.add_argument("logs", help='file with one "<group> <rlog path>" per line')
  ap.add_argument("--out", default=str(Path(os.environ.get("LTA_DATA", ROOT / "data/work"))))
  ap.add_argument("--jobs", type=int, default=8)
  a = ap.parse_args()
  out = Path(a.out) / "ticks"
  out.mkdir(parents=True, exist_ok=True)
  segs = [s for s in segments_for(a.logs) if not (out / f"{s[0]}__{s[1]}.npz").exists()]
  print(f"{len(segs)} segments to do", flush=True)
  lookup = {str(p): (lab, name) for lab, name, p in segs}
  with Pool(a.jobs) as pool:
    for i, (seg, arr) in enumerate(pool.imap_unordered(extract, [p for _, _, p in segs])):
      lab, name = lookup[str(seg)]
      if isinstance(arr, str):
        print(name, arr, flush=True)
        arr = None
      np.savez_compressed(out / f"{lab}__{name}.npz", data=arr if arr is not None else np.zeros((0, len(COLS))),
                          cols=np.array(COLS))
      if i % 50 == 0:
        print(i, name, 0 if arr is None else len(arr), flush=True)


if __name__ == "__main__":
  main()
