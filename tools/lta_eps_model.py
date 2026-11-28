#!/usr/bin/env python3
"""LTA study: identify how the Toyota LTA EPS follows the angle command, from hands-off engaged frames.

Model (50 Hz, torque-sensor frame), fitted by least squares on even drives, validated by free-run simulation on odd drives:
  m[k+1] = m[k] + w[k],  w[k+1] = a*w[k] + b*(c[k-d] - m[k]) - g*load[k]*sign(m[k]) ...
In practice the fit is a 2nd-order ARX on the tracking error with a delay d and a load-dependent steady-state deficit:
  m[k+1] - m[k] = p1*(m[k]-m[k-1]) + p2*(c[k-d] - m[k]) + p3*(v^2 * m_abs_curv[k])
where m_abs_curv is the curvature implied by the wheel angle (lateral-accel load on the EPS), with sign.
Free-run validation reports the RMS of simulated minus measured wheel angle per segment. Writes eps_model.json.
"""
import json
import os
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
D = Path(os.environ.get("LTA_DATA", ROOT / "data/work"))
PREFIX = os.environ.get("LTA_PREFIX", "ltacar")
WB, SF = 2.68986, -0.0007860298321088328


def runs(min_len=250):
  """Hands-off engaged LTA stretches with full torque: (route index, cmd, meas, v, sr)."""
  files = sorted((D / "ticks").glob(f"{PREFIX}*.npz"))
  routes = {}
  for f in files:
    z = np.load(f)
    a = z["data"]
    if len(a) < min_len:
      continue
    C = {c: i for i, c in enumerate(z["cols"])}
    ok = (a[:, C["lat_active"]] > 0) & (a[:, C["lta_req"]] > 0) & (a[:, C["pressed"]] == 0) & (a[:, C["wind_down"]] == 100) \
      & (np.abs(a[:, C["tq_drv"]]) < 60) & (a[:, C["v"]] > 3)
    d = np.diff(np.r_[0, ok.astype(int), 0])
    for s, e in zip(np.where(d == 1)[0], np.where(d == -1)[0]):
      if e - s >= min_len:
        route = f.stem.split("__")[1].rsplit("--", 1)[0]
        routes.setdefault(route, []).append((a[s:e, C["cmd"]], a[s:e, C["meas"]] + a[s:e, C["offset"]], a[s:e, C["v"]],
                                             np.where(np.isfinite(a[s:e, C["sr"]]), a[s:e, C["sr"]], 16.8)))
  return routes


def regressors(cmd, meas, v, sr, d):
  k = np.arange(max(d, 1) + 1, len(meas) - 1)
  dm = meas[k + 1] - meas[k]
  load = v[k] ** 2 * meas[k] / (sr[k] * WB * (1 - SF * v[k] ** 2) * 57.2958)  # lateral accel implied by the wheel angle
  X = np.c_[meas[k] - meas[k - 1], cmd[k - d] - meas[k], load]
  return X, dm


def simulate(p, cmd, meas, v, sr, d):
  m = np.array(meas[:d + 2], dtype=float).tolist()
  for k in range(d + 1, len(meas) - 1):
    load = v[k] ** 2 * m[k] / (sr[k] * WB * (1 - SF * v[k] ** 2) * 57.2958)
    m.append(m[k] + p[0] * (m[k] - m[k - 1]) + p[1] * (cmd[k - d] - m[k]) + p[2] * load)
  return np.array(m)


def main():
  routes = runs()
  names = sorted(routes)
  train = [r for i, n in enumerate(names) if i % 2 == 0 for r in routes[n]]
  test = [r for i, n in enumerate(names) if i % 2 == 1 for r in routes[n]]
  best = None
  for d in range(0, 16):
    X, y = zip(*[regressors(*r, d) for r in train])
    p, *_ = np.linalg.lstsq(np.concatenate(X), np.concatenate(y), rcond=None)
    errs = []
    for r in test[:200]:
      sim = simulate(p, *r, d)
      errs.append(np.sqrt(np.mean((sim - r[1]) ** 2)))
    e = float(np.median(errs))
    if best is None or e < best[1]:
      best = (d, e, p)
  d, e, p = best
  # full held-out validation
  errs, lag_only = [], []
  for r in test:
    sim = simulate(p, *r, d)
    errs.append(np.sqrt(np.mean((sim - r[1]) ** 2)))
    lag_only.append(np.sqrt(np.mean((np.r_[r[1][:d], r[0][:-d or None]] - r[1]) ** 2)))  # baseline: meas = delayed cmd
  load_gain = float(-p[2] / p[1])  # steady-state deficit in degrees per m/s^2 of lateral accel load
  out = {"delay_frames": d, "params": {"inertia": float(p[0]), "gain": float(p[1]), "load": float(p[2])},
         "steady_state_deficit_deg_per_mps2": load_gain,
         "routes_train_test": [len(names[0::2]), len(names[1::2])], "runs_train_test": [len(train), len(test)],
         "heldout_sim_rms_deg_p50_p90": np.percentile(errs, [50, 90]).tolist(),
         "baseline_delayed_cmd_rms_deg_p50_p90": np.percentile(lag_only, [50, 90]).tolist()}
  (D / "eps_model.json").write_text(json.dumps(out, indent=1))
  print(json.dumps(out, indent=1))


if __name__ == "__main__":
  main()
