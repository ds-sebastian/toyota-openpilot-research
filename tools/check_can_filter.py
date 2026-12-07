#!/usr/bin/env python3
"""Check a radar CAN filter (smartDSU-style board, e.g. an ocelot running RetroPilot smart_dsu) from openpilot logs.

The board has no link to the comma device, so its firmware cannot be read. This reads what it does on the car bus, from
the rlogs the device records, and compares that with the smart_dsu source (RetroPilot/ocelot firmware/smart_dsu/main.c):

  1. the board is seen: 0x2FF heartbeat on bus 0, ~50 Hz, 4 bytes, Toyota checksum (forks detect the board by it)
  2. the radar is left on: openpilot sent no UDS "communication control" to the radar (0x750 sub-address 0x0F)
     and the radar's 0x344 keeps arriving
  3. the block works: once openpilot sends 0x343, the radar's own 0x343 (src 0) stops reaching the car bus
  4. the 2022 RAV4 edit: unedited smart_dsu forces PERMIT_BRAKING and ACC_TYPE to 1 on every radar 0x343 it relays;
     a relayed PERMIT_BRAKING 0 means the edit is in
  5. firmware marker (only boards flashed with patches/can_filter/smart_dsu_heartbeat_marker_*.patch): 0x2FF byte 1
     bits 3-7 = marker version, bit 2 = radar ACC bits passed unmodified; bits 2-7 all zero = a build without the marker
  6. extras: heartbeat STATE (0 relaying the radar, 5 = relay timeout = normal under openpilot long), ctrl_mode byte,
     follow-distance button presses

Use rlogs (qlogs drop most CAN). Segment 0 of a drive shows the start-up handover; any later segment works for 1-3.

    OPENPILOT=/path/to/openpilot python tools/check_can_filter.py RLOG [RLOG ...] [--json OUT.json [--label NAME]]

With --label the result is merged into OUT.json under that name (how data/summaries/can_filter_check.json was built).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, os.environ.get("OPENPILOT", str(ROOT.parent / "openpilot")))
from openpilot.tools.lib.logreader import LogReader  # noqa: E402

RADAR_UDS_SUB = 0x0F  # the radar's sub-address on 0x750


def toyota_checksum(addr: int, dat: bytes) -> int:
  return (len(dat) + (addr & 0xFF) + ((addr >> 8) & 0xFF) + sum(dat[:-1])) & 0xFF


def read(paths):
  out = {"hb": [], "radar343": [], "op343": [], "radar344": 0, "radar_uds_sent": [], "aa": 0, "t_end": 0.0}
  t0 = None
  for p in paths:
    for msg in LogReader(str(p), sort_by_time=True):
      t = msg.logMonoTime * 1e-9
      t0 = t if t0 is None else t0
      t -= t0
      out["t_end"] = t
      w = msg.which()
      if w == "can":
        for f in msg.can:
          if f.src == 0 and f.address == 0x2FF:
            out["hb"].append((t, bytes(f.dat)))
          elif f.src == 0 and f.address == 0x343:
            out["radar343"].append((t, bytes(f.dat)))
          elif f.src == 128 and f.address == 0x343:
            out["op343"].append(t)
          elif f.src == 0 and f.address == 0x344:
            out["radar344"] += 1
          elif f.src == 0 and f.address == 0x2AA:
            out["aa"] += 1
      elif w == "sendcan":
        for f in msg.sendcan:
          d = bytes(f.dat)
          if f.address == 0x750 and len(d) >= 4 and d[0] == RADAR_UDS_SUB:
            out["radar_uds_sent"].append((t, d.hex()))
  return out


def check(paths):
  d = read(paths)
  dur = d["t_end"]
  hb, r343, op = d["hb"], d["radar343"], d["op343"]
  res = {"duration_s": round(dur, 1), "checks": {}}

  def put(name, verdict, detail):
    res["checks"][name] = {"verdict": verdict, **detail}

  # 1 heartbeat
  if not hb:
    put("board_seen", "FAIL", {"note": "no 0x2FF on bus 0: forks will not detect the board; with openpilot longitudinal on they "
                                      "disable the radar instead" + (" (0x2AA present: a canfilter-type board)" if d["aa"] else "")})
  else:
    ok = sum(x[3] == toyota_checksum(0x2FF, x) for _, x in hb if len(x) == 4)
    put("board_seen", "PASS" if ok == len(hb) else "WARN",
        {"frames": len(hb), "rate_hz": round(len(hb) / dur, 1) if dur else None,
         "lengths": dict(Counter(len(x) for _, x in hb)), "checksum_ok": ok})

  # 2 radar on
  comm_ctrl = [x for x in d["radar_uds_sent"] if x[1][2:4] == "28"]
  put("radar_left_on", "FAIL" if comm_ctrl or d["radar344"] == 0 else "PASS",
      {"comm_control_to_radar": len(comm_ctrl), "radar_0x344_frames": d["radar344"],
       "other_radar_uds_frames": len(d["radar_uds_sent"]) - len(comm_ctrl),
       "note": "other UDS frames are openpilot's start-up firmware query (3E, 10 01, 10 03, 22 F181)"})

  # 3 block
  if not op:
    put("radar_0x343_blocked", "SKIP", {"note": "openpilot sent no 0x343 in these logs (longitudinal off?)"})
  else:
    op_sorted = sorted(op)
    import bisect

    def op_recent(t, window=0.5):
      i = bisect.bisect_right(op_sorted, t)
      return i > 0 and t - op_sorted[i - 1] <= window

    leaks = [t for t, _ in r343 if t > op_sorted[0] + 0.3 and op_recent(t)]
    before = [t for t, _ in r343 if t <= op_sorted[0]]
    detail = {"openpilot_0x343_frames": len(op), "radar_0x343_while_openpilot_sends": len(leaks)}
    if before and op_sorted[0] < dur:
      detail["last_radar_0x343_minus_first_openpilot_s"] = round(max(before) - op_sorted[0], 3)
    put("radar_0x343_blocked", "PASS" if not leaks else "FAIL", detail)

  # 4 PERMIT_BRAKING edit, on radar frames the board relayed
  if not hb:
    put("permit_braking_edit", "SKIP", {"note": "no board: these are the radar's own bits"})
  elif not r343:
    put("permit_braking_edit", "SKIP", {"note": "no relayed radar 0x343 in these logs (use segment 0 of a drive)"})
  else:
    pb = Counter((x[3] >> 6) & 1 for _, x in r343)
    at = Counter((x[2] >> 6) & 3 for _, x in r343)
    if pb.get(0):
      verdict, note = "PASS", "PERMIT_BRAKING 0 passed through: the edit is in (unedited firmware forces 1)"
    elif len(r343) >= 100:
      verdict, note = "WARN", "PERMIT_BRAKING 1 on every relayed frame: likely unedited firmware (forces the bit)"
    else:
      verdict, note = "SKIP", "too few relayed frames to tell"
    put("permit_braking_edit", verdict, {"relayed_frames": len(r343), "PERMIT_BRAKING": dict(pb), "ACC_TYPE": dict(at), "note": note})

  # 5 firmware marker in heartbeat byte 1
  if hb:
    b1 = Counter(x[1] for _, x in hb if len(x) > 1)
    markers = Counter(v & 0xFC for v in b1.elements())
    if len(markers) == 1 and 0 in markers:
      put("firmware_marker", "INFO", {"note": "no marker: firmware built without the heartbeat-marker patch"})
    elif len(markers) == 1:
      m = next(iter(markers))
      put("firmware_marker", "PASS", {"marker_version": m >> 3, "pass_radar_acc_bits": bool(m & 0x4), "byte1": hex(m)})
    else:
      put("firmware_marker", "WARN", {"note": "byte 1 marker bits change within the log", "values": {hex(k): v for k, v in markers.items()}})

  # 6 extras
  if hb:
    runs, last = [], None
    for t, x in hb:
      st = x[2] >> 4
      if st != last:
        runs.append([round(t, 2), st])
        last = st
    res["heartbeat"] = {"state_counts": dict(Counter(x[2] >> 4 for _, x in hb)), "state_runs": runs[:20],
                        "ctrl_mode": dict(Counter(x[1] & 0x3 for _, x in hb if len(x) > 1)),
                        "button_frames": sum(x[0] >> 7 for _, x in hb)}
  return res


def main():
  ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
  ap.add_argument("rlogs", nargs="+")
  ap.add_argument("--json", help="write the result here")
  ap.add_argument("--label", help="merge into --json under this key instead of overwriting")
  a = ap.parse_args()
  res = check(a.rlogs)
  print(f"duration {res['duration_s']} s")
  for name, c in res["checks"].items():
    extra = {k: v for k, v in c.items() if k != "verdict"}
    print(f"{c['verdict']:5} {name:22} {json.dumps(extra)}")
  if "heartbeat" in res:
    print("heartbeat", json.dumps(res["heartbeat"]))
  if a.json:
    out = res
    if a.label:
      p = Path(a.json)
      out = json.loads(p.read_text()) if p.exists() else {}
      out[a.label] = res
    Path(a.json).write_text(json.dumps(out, indent=1) + "\n")
  return 1 if any(c["verdict"] == "FAIL" for c in res["checks"].values()) else 0


if __name__ == "__main__":
  sys.exit(main())
