#!/usr/bin/env python3
"""Unit test for the radard lead hold (docs/longitudinal/radard_lead_dropouts.md), on any radard.py with the same get_lead as openpilot master / StarPilot 7.0.

Extracts the radard lead-selection code (Track, match_vision_to_track, get_RadarState_from_vision, the K3h constants
and get_lead) from the patched and the unpatched 3296da63 radard by AST, executes it with small stand-ins for
FirstOrderFilter / KF1D (not used by the selection logic), and drives get_lead frame by frame at DT_MDL = 0.05 s with
synthetic tracks and a fake modelV2 lead message.

Run: python tools/radard_lead_hold_test.py UNPATCHED_radard.py PATCHED_radard.py   (needs numpy only)
(apply patches/radard/*.patch to a copy of radard.py to get the patched file)
"""
import ast
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

if len(sys.argv) != 3:
  sys.exit(__doc__)
BASE = Path(sys.argv[1])
PATCHED = Path(sys.argv[2])
DT_MDL = 0.05
KEEP = {'_LEAD_ACCEL_TAU', 'SPEED', 'ACCEL', 'V_EGO_STATIONARY', 'RADAR_TO_CAMERA', 'HOLD_FRAMES', 'HOLD_MAX_Y',
        'HOLD_MAX_PROB', '_LEAD_HOLD', 'KalmanParams', 'Track', 'laplacian_pdf', 'match_vision_to_track',
        'get_RadarState_from_vision', 'get_lead'}


class FirstOrderFilter:  # stand-in; only .x is read by get_RadarState
  def __init__(self, x0, rc, dt):
    self.x = x0

  def update(self, x):
    return self.x


class KF1D:  # stand-in; state only
  def __init__(self, x0, A, C, K):
    self.x = x0

  def update(self, meas):
    self.x = [[meas], [0.0]]


def load(path: Path) -> dict:
  src = path.read_text()
  tree = ast.parse(src)
  body = []
  for n in tree.body:
    names = set()
    if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
      names = {n.name}
    elif isinstance(n, ast.Assign):
      for t in n.targets:
        names |= {e.id for e in (t.elts if isinstance(t, ast.Tuple) else [t]) if isinstance(e, ast.Name)}
    elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name):
      names = {n.target.id}
    if names & KEEP:
      body.append(n)
  mod = ast.Module(body=body, type_ignores=[])
  ns = {'math': __import__('math'), 'np': np, 'Any': object, 'DT_MDL': DT_MDL, 'FirstOrderFilter': FirstOrderFilter,
        'KF1D': KF1D, 'capnp': SimpleNamespace(_DynamicStructReader=object)}
  exec(compile(mod, str(path), 'exec'), ns)
  return ns


def lead_msg(d_rel, y_rel, v_lead):
  # modelV2 lead convention: x = dRel + RADAR_TO_CAMERA, y = -yRel
  return SimpleNamespace(x=[d_rel + 1.52], y=[-y_rel], v=[v_lead], a=[0.0], xStd=[2.0], yStd=[0.5], vStd=[1.0])


def make_track(ns, tid, d, y, v_ego, v_lead):
  t = ns['Track'](tid, v_lead, ns['KalmanParams'](DT_MDL))
  t.update(d, y, v_lead - v_ego, v_lead)
  return t


def run(ns, frames, lead_two=False):
  """lead_two: also call get_lead for lead two each frame (low_speed_override=False, as radard does) and return
  (lead-one results, lead-two results). frames: list of (tracks_spec, lead_prob, msg) where tracks_spec = {id: (d, y, v_lead)}. Returns per-frame
  (present, radar, radarTrackId)."""
  ns.get('_LEAD_HOLD', {}).clear()
  v_ego = 20.0
  tracks = {}
  out, out2 = [], []
  for spec, prob, msg in frames:
    for tid in list(tracks):
      if tid not in spec:
        del tracks[tid]
    for tid, (d, y, vl) in spec.items():
      if tid in tracks:
        tracks[tid].update(d, y, vl - v_ego, vl)
      else:
        tracks[tid] = make_track(ns, tid, d, y, v_ego, vl)
    ld = ns['get_lead'](v_ego, True, tracks, msg, v_ego, prob, low_speed_override=True)
    out.append((ld['present'], ld.get('radar', False), ld.get('radarTrackId', None)))
    if lead_two:
      l2 = ns['get_lead'](v_ego, True, tracks, msg, v_ego, prob, low_speed_override=False)
      out2.append((l2['present'], l2.get('radar', False), l2.get('radarTrackId', None)))
  return (out, out2) if lead_two else out


def sec(s):
  return int(round(s / DT_MDL))


def case_a():
  """camera prob 0.75 for 1 s, dips to 0.45 for 1.5 s, recovers to 0.75; radar track 7 at 30 m present throughout."""
  f = []
  for i in range(sec(1.0) + sec(1.5) + sec(1.0)):
    d = 30.0 - 0.1 * i
    prob = 0.45 if sec(1.0) <= i < sec(2.5) else 0.75
    f.append(({7: (d, 0.3, 18.0)}, prob, lead_msg(d, 0.3, 18.0)))
  return f, slice(sec(1.0), sec(2.5))


def case_b():
  """track 7 followed at 30 m; then a confident camera (0.95) sees a different object (track 9 at 55 m)."""
  f = []
  for i in range(sec(1.0)):
    f.append(({7: (30.0, 0.3, 18.0), 9: (55.0, 0.0, 20.0)}, 0.75, lead_msg(30.0, 0.3, 18.0)))
  for i in range(sec(1.0)):
    f.append(({7: (30.0, 0.3, 18.0), 9: (55.0, 0.0, 20.0)}, 0.95, lead_msg(55.0, 0.0, 20.0)))
  return f, slice(sec(1.0), sec(2.0))


def case_b2():
  """track 7 followed; then a confident camera (0.95) lead with no sane radar match (vision-only at 80 m)."""
  f = []
  for i in range(sec(1.0)):
    f.append(({7: (30.0, 0.3, 18.0)}, 0.75, lead_msg(30.0, 0.3, 18.0)))
  for i in range(sec(1.0)):
    f.append(({7: (30.0, 0.3, 18.0)}, 0.95, lead_msg(80.0, 0.0, 25.0)))
  return f, slice(sec(1.0), sec(2.0))


def case_c():
  """track 7 matched at y 0.3, then during the dip (prob 0.45) its lateral is 2.5 m."""
  f = []
  for i in range(sec(1.0)):
    f.append(({7: (30.0, 0.3, 18.0)}, 0.75, lead_msg(30.0, 0.3, 18.0)))
  for i in range(sec(1.5)):
    f.append(({7: (30.0, 2.5, 18.0)}, 0.45, lead_msg(30.0, 0.3, 18.0)))
  return f, slice(sec(1.0), sec(2.5))


def case_d():
  """dip to 0.45 lasting 4 s with the track present: hold for 3 s (60 frames) then drop."""
  f = []
  for i in range(sec(1.0)):
    f.append(({7: (30.0, 0.3, 18.0)}, 0.75, lead_msg(30.0, 0.3, 18.0)))
  for i in range(sec(4.0)):
    f.append(({7: (30.0, 0.3, 18.0)}, 0.45, lead_msg(30.0, 0.3, 18.0)))
  return f, slice(sec(1.0), sec(5.0))


def case_e():
  """dip to 0.45 for 1.5 s; track 7 disappears 0.5 s into the dip (track 8 appears elsewhere at 40 m)."""
  f = []
  for i in range(sec(1.0)):
    f.append(({7: (30.0, 0.3, 18.0)}, 0.75, lead_msg(30.0, 0.3, 18.0)))
  for i in range(sec(1.5)):
    spec = {7: (30.0, 0.3, 18.0)} if i < sec(0.5) else {8: (40.0, 0.2, 18.0)}
    f.append((spec, 0.45, lead_msg(30.0, 0.3, 18.0)))
  return f, slice(sec(1.0), sec(2.5))


def case_mismatch(prob):
  """the SCR-1648 mechanism: track 7 followed; then camera prob in [0.5, 0.7] with its lead far from any radar track
  (no sane match, 80 m) for 1 s."""
  f = []
  for i in range(sec(1.0)):
    f.append(({7: (30.0, 0.3, 18.0)}, 0.75, lead_msg(30.0, 0.3, 18.0)))
  for i in range(sec(1.0)):
    f.append(({7: (30.0, 0.3, 18.0)}, prob, lead_msg(80.0, 0.0, 25.0)))
  return f, slice(sec(1.0), sec(2.0))


def main():
  k3h, base = load(PATCHED), load(BASE)
  assert 'HOLD_FRAMES' in k3h and 'HOLD_FRAMES' not in base
  assert k3h['HOLD_FRAMES'] == 60 and k3h['HOLD_MAX_Y'] == 2.0 and k3h['HOLD_MAX_PROB'] == 0.7
  results = []

  def check(name, cond, detail):
    results.append((name, bool(cond), detail))

  f, w = case_a()
  rk, rb = run(k3h, f)[w], run(base, f)[w]
  check('a: dip 0.75->0.45 for 1.5 s, same track: K3h keeps', all(p and r and t == 7 for p, r, t in rk),
        f'K3h present {sum(p for p, _, _ in rk)}/{len(rk)} frames on track 7')
  check('a: ... without K3h dropped', not any(p for p, _, _ in rb), f'base present {sum(p for p, _, _ in rb)}/{len(rb)}')
  full = run(k3h, f)
  check('a: after recovery, matched normally', all(p and t == 7 for p, _, t in full[sec(2.5):]), '')

  f, w = case_b()
  rk, rb = run(k3h, f)[w], run(base, f)[w]
  check('b: confident camera on another object: camera wins', all(t == 9 for _, _, t in rk) and rk == rb,
        f'K3h ids {sorted(set(t for _, _, t in rk))}, identical to base: {rk == rb}')
  f, w = case_b2()
  rk, rb = run(k3h, f)[w], run(base, f)[w]
  check('b2: confident camera, no radar match: vision lead, no hold', all(p and not r for p, r, _ in rk) and rk == rb,
        f'K3h radar flags {sorted(set(r for _, r, _ in rk))}, identical to base: {rk == rb}')

  f, w = case_c()
  rk = run(k3h, f)[w]
  check('c: track lateral 2.5 m: no hold', not any(p for p, _, _ in rk), f'K3h present {sum(p for p, _, _ in rk)}/{len(rk)}')

  f, w = case_d()
  rk = run(k3h, f)[w]
  n_held = sum(p for p, _, _ in rk)
  check('d: hold expires after 3 s', n_held == 60 and all(p for p, _, _ in rk[:60]) and not any(p for p, _, _ in rk[60:]),
        f'held {n_held} frames = {n_held * DT_MDL:.2f} s of a 4.0 s dip')

  f, w = case_e()
  rk = run(k3h, f)[w]
  check('e: track disappears: hold stops, no switch to other track',
        all(p and t == 7 for p, _, t in rk[:sec(0.5)]) and not any(p for p, _, _ in rk[sec(0.5):]),
        f'held {sum(p for p, _, _ in rk[:sec(0.5)])}/{sec(0.5)} frames while present, '
        f'{sum(p for p, _, _ in rk[sec(0.5):])} after')

  f, w = case_mismatch(0.6)
  rk, rb = run(k3h, f)[w], run(base, f)[w]
  check('m: prob 0.6, camera lead with no sane radar match: K3h holds radar track, base takes vision lead',
        all(p and r and t == 7 for p, r, t in rk) and all(p and not r for p, r, _ in rb),
        f'K3h radar-7 {sum(r and t == 7 for _, r, t in rk)}/{len(rk)}, base vision {sum(p and not r for p, r, _ in rb)}/{len(rb)}')
  f, w = case_mismatch(0.70)
  rk, rb = run(k3h, f)[w], run(base, f)[w]
  check('m: prob exactly 0.70: no hold (strict < 0.7)', rk == rb and not any(r for _, r, _ in rk), f'identical to base: {rk == rb}')

  f, w = case_a()
  (k1, k2), (_b1, b2) = run(k3h, f, lead_two=True), run(base, f, lead_two=True)
  check('l2: lead two never held; lead-one hold undisturbed by lead-two calls', k2 == b2 and k1 == run(k3h, f),
        f'lead two present K3h {sum(p for p, _, _ in k2[w])}/{len(k2[w])} = base {sum(p for p, _, _ in b2[w])}; '
        f'lead one held {sum(p for p, _, _ in k1[w])}/{len(k1[w])}')

  for name, ok, detail in results:
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")
  n_fail = sum(not ok for _, ok, _ in results)
  print(f'{len(results) - n_fail}/{len(results)} passed')
  sys.exit(1 if n_fail else 0)


if __name__ == '__main__':
  main()
