#!/usr/bin/env python3
"""Unit test for the radard lane hold (docs/longitudinal/radard_lead_dropouts.md), on any radard.py patched with it.

Extracts the lead-selection code (Track, match_vision_to_track, get_RadarState_from_vision, in_ego_lane, get_lead) from
the patched radard by AST and runs it frame by frame at DT_MDL = 0.05 s with synthetic tracks and a fake modelV2
(lead, planned path, lane lines). The lines of RadarD.update glue the patch adds (pick the previous frame's lead track,
keep it only if in_ego_lane, remember the published track id unless the low-speed override may have picked it) are
reproduced in run() below.

Run: python radard_lane_hold_test.py PATCHED_radard.py   (needs numpy only)
"""
import ast
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

if len(sys.argv) != 2:
  sys.exit(__doc__)
DT_MDL = 0.05
KEEP = {'_LEAD_ACCEL_TAU', 'SPEED', 'ACCEL', 'V_EGO_STATIONARY', 'RADAR_TO_CAMERA', 'KalmanParams', 'Track', 'laplacian_pdf',
        'match_vision_to_track', 'get_RadarState_from_vision', 'in_ego_lane', 'get_lead'}


class FirstOrderFilter:
  def __init__(self, x0, rc, dt):
    self.x = x0

  def update(self, x):
    return self.x


class KF1D:
  def __init__(self, x0, A, C, K):
    self.x = x0

  def update(self, meas):
    self.x = [[meas], [0.0]]


def load(path):
  tree = ast.parse(Path(path).read_text())
  body = []
  for n in tree.body:
    names = set()
    if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
      names = {n.name}
    elif isinstance(n, ast.Assign):
      for t in n.targets:
        names |= {e.id for e in (t.elts if isinstance(t, ast.Tuple) else [t]) if isinstance(e, ast.Name)}
    if names & KEEP:
      body.append(n)
  ns = {'math': __import__('math'), 'np': np, 'Any': object, 'DT_MDL': DT_MDL, 'FirstOrderFilter': FirstOrderFilter,
        'KF1D': KF1D, 'capnp': SimpleNamespace(_DynamicStructReader=object)}
  exec(compile(ast.Module(body=body, type_ignores=[]), str(path), 'exec'), ns)
  assert 'in_ego_lane' in ns, 'not a lane-hold radard'
  ns['low_speed_guard'] = 'potential_low_speed_lead(self.v_ego)' in Path(path).read_text()
  return ns


XS = np.linspace(0, 150, 33)


def model(curve=0.0, lanes=True, lead=(30.0, 0.0, 18.0)):
  """curve: lateral offset of the path / lane centre at 40 m, to the LEFT in metres (model y is to the right)."""
  cy = -curve * (XS / 40.0) ** 2
  ll = [SimpleNamespace(x=XS, y=cy + o) for o in (-5.4, -1.8, 1.8, 5.4)] if lanes else []
  d, y, v = lead
  return SimpleNamespace(position=SimpleNamespace(x=XS, y=cy), laneLines=ll,
                         lead=SimpleNamespace(x=[d + 1.52], y=[-y], v=[v], a=[0.0], xStd=[2.0], yStd=[0.5], vStd=[1.0]))


def run(ns, frames):
  """frames: (tracks {id: (d, yRel, v_lead)}, lead prob, model[, v_ego]). Returns per-frame (present, radar, id) for lead one and two."""
  tracks, lead_one_id, out1, out2 = {}, None, [], []
  for fr in frames:
    spec, prob, md = fr[:3]
    v_ego = fr[3] if len(fr) > 3 else 20.0
    for tid in list(tracks):
      if tid not in spec:
        del tracks[tid]
    for tid, (d, y, vl) in spec.items():
      if tid not in tracks:
        tracks[tid] = ns['Track'](tid, vl, ns['KalmanParams'](DT_MDL))
      tracks[tid].update(d, y, vl - v_ego, vl)
    hold = tracks.get(lead_one_id)                         # the patch's RadarD.update glue
    if hold is not None and not ns['in_ego_lane'](hold, md):
      hold = None
    l1 = ns['get_lead'](v_ego, True, tracks, md.lead, v_ego, prob, low_speed_override=True, hold=hold)
    lead = tracks.get(l1['radarTrackId']) if l1.get('radar') else None
    lead_one_id = lead.identifier if lead is not None and not (ns['low_speed_guard'] and lead.potential_low_speed_lead(v_ego)) else None
    l2 = ns['get_lead'](v_ego, True, tracks, md.lead, v_ego, prob, low_speed_override=False)
    out1.append((l1['present'], l1.get('radar', False), l1.get('radarTrackId')))
    out2.append((l2['present'], l2.get('radar', False), l2.get('radarTrackId')))
  return out1, out2


def sec(s):
  return int(round(s / DT_MDL))


def seq(n, spec, prob, md):
  return [(spec(i) if callable(spec) else spec, prob(i) if callable(prob) else prob, md(i) if callable(md) else md) for i in range(n)]


def main():
  ns = load(sys.argv[1])
  res = []

  def ok(name, cond, detail=''):
    res.append((name, bool(cond), detail))

  T7 = {7: (30.0, 0.3, 18.0)}
  pre = seq(sec(1), T7, 0.9, model(lead=(30.0, 0.3, 18.0)))

  f = pre + seq(sec(5), T7, 0.3, model())
  o, _ = run(ns, f)
  w = o[sec(1):]
  ok('a: camera unsure (0.3) for 5 s, track in lane: held the whole time, no time limit',
     all(r and t == 7 for _, r, t in w), f'{sum(r for _, r, _ in w)}/{len(w)}')

  f = pre + seq(sec(3), lambda i: {7: (30.0, 0.3 + 0.08 * i, 18.0)}, 0.3, model())
  o, _ = run(ns, f)
  w = o[sec(1):]
  first_out = next(i for i in range(len(w)) if 0.3 + 0.08 * i >= 1.8)
  ok('b: track cuts out to the left during the dip: released once it leaves the lane',
     all(r for _, r, _ in w[:first_out]) and not any(r for _, r, _ in w[first_out:]), f'released at frame {first_out}')

  mdc = model(curve=5.0, lead=(40.0, 5.0, 18.0))
  f = seq(sec(1), {7: (40.0, 5.0, 18.0)}, 0.9, mdc) + seq(sec(2), {7: (40.0, 5.0, 18.0)}, 0.3, mdc)
  o, _ = run(ns, f)
  w = o[sec(1):]
  ok('c: curve, track 5 m left at 40 m but on the lane: held (a fixed 2 m limit would drop it)', all(r and t == 7 for _, r, t in w))

  f = pre + seq(sec(1), {7: (30.0, 0.3, 18.0), 9: (55.0, 0.0, 20.0)}, 0.95, model(lead=(55.0, 0.0, 20.0)))
  o, _ = run(ns, f)
  w = o[sec(1):]
  ok('d: confident camera on another object: camera wins', all(t == 9 for _, _, t in w))

  f = pre + seq(sec(1), T7, 0.6, model(lead=(80.0, 0.0, 25.0)))
  o, _ = run(ns, f)
  w = o[sec(1):]
  ok('e: camera confident (0.6) on a lead with no radar match: vision lead, as radard without the patch', all(p and not r for p, r, _ in w))

  f = pre + seq(sec(1), lambda i: T7 if i < 10 else {8: (40.0, 0.2, 18.0)}, 0.3, model())
  o, _ = run(ns, f)
  w = o[sec(1):]
  ok('f: held track disappears: released, the other track is not picked up', all(r for _, r, _ in w[:10]) and not any(p for p, _, _ in w[10:]))

  f = pre + seq(sec(1), T7, 0.3, model(lanes=False))
  o, _ = run(ns, f)
  w = o[sec(1):]
  ok('g: no lane lines from the model: no hold', not any(p for p, _, _ in w))

  f = pre + seq(sec(2), T7, 0.3, model())
  _, o2 = run(ns, f)
  w = o2[sec(1):]
  ok('h: lead two is never held', not any(p for p, _, _ in w))

  f = [({7: (5.0, 0.0, 0.0)}, 0.1, model(), 2.0)] * sec(1) + [({7: (5.0, 0.0, 0.0)}, 0.1, model(), 5.0)] * sec(1)
  o, _ = run(ns, f)
  ok('i: near point published by the low-speed override (ego 2 m/s, camera 0.1): not held once ego passes 4 m/s',
     all(r for _, r, _ in o[:sec(1)]) and not any(p for p, _, _ in o[sec(1):]))

  for name, passed, detail in res:
    print(('PASS ' if passed else 'FAIL ') + name + (f'  [{detail}]' if detail else ''))
  print(f'{sum(p for _, p, _ in res)}/{len(res)} passed')
  sys.exit(0 if all(p for _, p, _ in res) else 1)


if __name__ == '__main__':
  main()
