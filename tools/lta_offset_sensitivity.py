#!/usr/bin/env python3
"""LTA study: how close does LTA demand come to the vehicle-model lateral-accel cap if the angle offset is wrong by d?

For each extra offset error d (deg), the share of engaged hands-off frames above 5 m/s where max(|desired + d|, |desired - d|)
in the torque-sensor frame exceeds the cap the controller and safety apply (TOYOTA_RAV4_TSS2_2023 model, 3.59 m/s^2), and the
peak demand / cap. Writes offset_sensitivity.json.
"""
import json
import math
import os
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
D = Path(os.environ.get("LTA_DATA", ROOT / "data/work"))
PREFIX = os.environ.get("LTA_PREFIX", "ltacar")
WB, SR, SF = 2.68986, 14.3, -0.0007860298321088328
ACC = 3.0 + 9.81 * math.sin(0.06)


def main():
  deltas = [0, 2, 4, 6, 8]
  res = {d: [0, 0, 0.0] for d in deltas}
  for f in sorted((D / "ticks").glob(f"{PREFIX}*.npz")):
    z = np.load(f)
    a = z["data"]
    if len(a) < 10:
      continue
    C = {c: i for i, c in enumerate(z["cols"])}
    ok = (a[:, C["lat_active"]] > 0) & (a[:, C["lta_req"]] > 0) & (a[:, C["pressed"]] == 0) & (a[:, C["v"]] > 5)
    if not ok.any():
      continue
    v = np.maximum(a[:, C["v"]], 1)
    des = a[:, C["desired"]] + a[:, C["offset"]]
    cap = ACC / v ** 2 * SR * WB * (1 - SF * v ** 2) * 57.2958
    for d in deltas:
      worst = np.maximum(np.abs(des + d), np.abs(des - d))[ok] / cap[ok]
      res[d][0] += int(ok.sum())
      res[d][1] += int((worst > 1).sum())
      res[d][2] = max(res[d][2], float(worst.max()))
  out = {str(d): {"share_frames_cap_binds": r[1] / r[0], "peak_demand_over_cap": r[2]} for d, r in res.items()}
  (D / "offset_sensitivity.json").write_text(json.dumps(out, indent=1))
  print(json.dumps(out, indent=1))


if __name__ == "__main__":
  main()
