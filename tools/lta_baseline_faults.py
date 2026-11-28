#!/usr/bin/env python3
"""LTA study: when does the Toyota EPS fault LTA? Fault onsets (EPS_STATUS.LTA_STATE temporary / permanent fault codes, as in
opendbc carstate) while LTA is engaged, the steering-wheel rate and driver torque in the 0.5 s before, and the share of
wheel-rate threshold crossings followed by a fault within 0.5 s. Writes lta_baseline_faults.json.
"""
import json
import os
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
D = Path(os.environ.get("LTA_DATA", ROOT / "data/work"))
PREFIX = os.environ.get("LTA_PREFIX", "ltacar")
FAULTS = (9, 11, 21, 25, 3, 17)  # opendbc toyota carstate TEMP_STEER_FAULTS (without 0 = unavailable) + PERM_STEER_FAULTS
RATES = (50, 75, 100, 125, 150, 200)


def main():
  onsets, frames = [], 0
  hazard = {b: [0, 0] for b in RATES}
  capped = [0, 0]  # wheel rate crosses 50 deg/s but stays below 100 for the next 0.5 s
  for f in sorted((D / "ticks").glob(f"{PREFIX}*.npz")):
    z = np.load(f)
    a = z["data"]
    if len(a) < 10:
      continue
    C = {c: i for i, c in enumerate(z["cols"])}
    act = (a[:, C["lat_active"]] > 0) & (a[:, C["lta_req"]] > 0)
    frames += int(act.sum())
    fault = np.isin(a[:, C["lta_state"]].astype(int), FAULTS)
    rate, v, drv, wd = np.abs(a[:, C["rate"]]), a[:, C["v"]], np.abs(a[:, C["tq_drv"]]), a[:, C["wind_down"]]
    for i in np.where((np.diff(np.r_[0, fault.astype(int)]) == 1) & act)[0]:
      k0 = max(i - 25, 0)
      onsets.append((v[i], rate[k0:i + 1].max(), drv[k0:i + 1].max(), (wd[k0:i + 1] == 0).any()))
    for b in RATES:
      cross = np.where(act & (rate >= b) & (np.diff(np.r_[0, (rate >= b).astype(int)]) == 1))[0]
      hazard[b][0] += len(cross)
      hazard[b][1] += sum(1 for i in cross if fault[i:i + 25].any())
      if b == 50:
        below = [i for i in cross if rate[i:i + 25].max() < 100]
        capped[0] += len(below)
        capped[1] += sum(1 for i in below if fault[i:i + 25].any())
  ons = np.array(onsets, dtype=float)
  out = {"engaged_hours": frames / 180000, "onsets": len(ons), "onsets_per_engaged_hour": len(ons) / (frames / 180000),
         "speed_p50_p90": np.percentile(ons[:, 0], [50, 90]).tolist(),
         "peak_rate_before_p10_p50_p90": np.percentile(ons[:, 1], [10, 50, 90]).tolist(),
         "share_peak_rate_ge_100": float((ons[:, 1] >= 100).mean()), "share_driver_gt_150": float((ons[:, 2] > 150).mean()),
         "share_torque_cut": float(ons[:, 3].mean()),
         "crossings_50_staying_below_100": {"crossings": capped[0], "fault_within_0p5s": capped[1] / max(capped[0], 1)},
         "hazard_by_rate": {str(b): {"crossings": n, "fault_within_0p5s": k / max(n, 1)} for b, (n, k) in hazard.items()}}
  (D / "lta_baseline_faults.json").write_text(json.dumps(out, indent=1))
  print(json.dumps(out, indent=1))


if __name__ == "__main__":
  main()
