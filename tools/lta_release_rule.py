#!/usr/bin/env python3
"""Release-rule study (patch 4): does dropping the LTA request while the driver turns the wheel hard prevent EPS faults?

  python tools/lta_release_rule.py [GROUP ...]     # default: ltacar; reads $LTA_DATA/ticks/<GROUP>*.npz

Per group: EPS fault share after the wheel crosses 150 deg/s with LTA requested vs released, and for each candidate rule
(held 0.5 s) the share of fault onsets with the request already released >= 0.06 s before, the share of engaged time
released and releases per engaged hour. Prints JSON (the published numbers are in data/summaries/lta_release_rule.json).
"""
import json
import os
import sys
from pathlib import Path

import numpy as np

D = Path(os.environ.get("LTA_DATA", Path(__file__).resolve().parents[1] / "data/work"))
FAULTS = (9, 11, 21, 25, 3, 17)
HOLD = 25  # frames at 50 Hz
RULES = {
  "rate>=75": lambda s: s["rate"] >= 75,
  "rate>=75 or wheel>=90": lambda s: (s["rate"] >= 75) | (s["wheel"] >= 90),
  "H: drv>=60 and (rate>=75 or wheel>=90)": lambda s: ((s["rate"] >= 75) | (s["wheel"] >= 90)) & (s["drv"] >= 60),
}


def segments(group):
  for f in sorted((D / "ticks").glob(f"{group}*.npz")):
    z = np.load(f)
    a = z["data"]
    if len(a) < 60:
      continue
    C = {c: i for i, c in enumerate(z["cols"])}
    req = a[:, C["lta_req"] if "lta_req" in C else C["req"]] > 0
    yield {"act": (a[:, C["lat_active"]] > 0) & req, "req": req, "rate": np.abs(a[:, C["rate"]]),
           "wheel": np.abs(a[:, C["meas"]] + a[:, C["offset"]]), "drv": np.abs(a[:, C["tq_drv"]]),
           "fault": np.isin(a[:, C["lta_state"]].astype(int), FAULTS)}


def study(group):
  S = list(segments(group))
  out = {"requested": [0, 0], "released": [0, 0]}
  for s in S:
    for i in np.where(np.diff(np.r_[0, (s["rate"] >= 150).astype(int)]) == 1)[0]:
      if i < 50 or s["fault"][i - 25:i].any():
        continue
      k = "requested" if s["req"][i - 25:i + 1].all() else ("released" if not s["req"][i - 50:i + 25].any() else None)
      if k:
        out[k][0] += 1
        out[k][1] += int(s["fault"][i:i + 25].any())
  res = {k: {"n": n, "fault_within_0p5s": f / max(n, 1)} for k, (n, f) in out.items()}
  for name, rule in RULES.items():
    on = cov = rel_frames = act_frames = n_rel = 0
    for s in S:
      trig = rule(s) & s["act"]
      rel = np.zeros(len(trig), bool)
      h = 0
      for i in range(len(trig)):
        h = HOLD if trig[i] else max(h - 1, 0)
        rel[i] = (trig[i] or h > 0) and s["act"][i]
      for i in np.where((np.diff(np.r_[0, s["fault"].astype(int)]) == 1) & np.r_[False, s["act"][:-1]])[0]:
        on += 1
        cov += int(i >= 3 and rel[i - 3:i].all())
      rel_frames += int(rel.sum())
      act_frames += int(s["act"].sum())
      n_rel += int(np.sum(np.diff(np.r_[0, rel.astype(int)]) == 1))
    res[name] = {"onsets": on, "covered": cov / max(on, 1), "released_share": rel_frames / max(act_frames, 1),
                 "releases_per_h": n_rel / max(act_frames / 180000, 1e-9)}
  return res


if __name__ == "__main__":
  groups = sys.argv[1:] or ["ltacar"]
  print(json.dumps({g: study(g) for g in groups}, indent=1))
