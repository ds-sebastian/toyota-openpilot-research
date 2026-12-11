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
  6. radar ACC mirror (boards flashed with patches/can_filter/smart_dsu_radar_acc_mirror_*.patch, marker version 2):
     the radar's own 0x343, unmodified, under MIRROR_ID on bus 0. Checks the checksum, that it keeps coming while
     openpilot drives, and that it matches the frames the board relays before the takeover. With pass-through
     enabled, compares all seven payload bytes and counts ACC-bit mismatches separately from unpaired frames.
     Summarises the radar's ACCEL_CMD, lead and fault bits from the mirror.
  7. extras: heartbeat STATE (0 relaying the radar, 5 = relay timeout = normal under openpilot long), ctrl_mode byte,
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

RADAR_UDS_SUB = 0x0F  # the radar's sub-address on 0x750
MIRROR_ID = 0x543  # smart_dsu RADAR_ACC_MIRROR_ID (patches/can_filter/smart_dsu_radar_acc_mirror_*.patch)


def toyota_checksum(addr: int, dat: bytes) -> int:
  return (len(dat) + (addr & 0xFF) + ((addr >> 8) & 0xFF) + sum(dat[:-1])) & 0xFF


def read(paths):
  sys.path.insert(0, os.environ.get("OPENPILOT", str(ROOT.parent / "openpilot")))
  from openpilot.tools.lib.logreader import LogReader

  out = {"hb": [], "radar343": [], "op343": [], "radar344": 0, "radar_uds_sent": [], "aa": 0, "mirror": [], "t_end": 0.0}
  t0 = None
  for p in paths:
    for msg in LogReader(str(p), sort_by_time=True):
      t = msg.logMonoTime * 1e-9
      t0 = t if t0 is None else t0
      t -= t0
      out["t_end"] = t
      try:
        w = msg.which()
      except Exception:  # event types of a fork that this openpilot checkout's schema lacks
        continue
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
          elif f.src == 0 and f.address == MIRROR_ID:
            out["mirror"].append((t, bytes(f.dat)))
      elif w == "sendcan":
        for f in msg.sendcan:
          d = bytes(f.dat)
          if f.address == 0x750 and len(d) >= 4 and d[0] == RADAR_UDS_SUB:
            out["radar_uds_sent"].append((t, d.hex()))
  return out


def accel_cmd(x: bytes) -> float:
  """0x343 ACCEL_CMD, 7|16 big-endian signed, 0.001 m/s^2."""
  v = (x[0] << 8) | x[1]
  return (v - 0x10000 if v & 0x8000 else v) * 0.001


def check(paths):
  return check_data(read(paths))


def check_data(d):
  dur = d["t_end"]
  hb, r343, op = d["hb"], d["radar343"], d["op343"]
  res = {"duration_s": round(dur, 1), "checks": {}}

  def put(name, verdict, detail):
    res["checks"][name] = {"verdict": verdict, **detail}

  # 1 heartbeat
  heartbeat_valid = False
  if not hb:
    put("board_seen", "FAIL", {"note": "no 0x2FF on bus 0: forks will not detect the board; with openpilot longitudinal on they "
                                      "disable the radar instead" + (" (0x2AA present: a canfilter-type board)" if d["aa"] else "")})
  else:
    ok = sum(x[3] == toyota_checksum(0x2FF, x) for _, x in hb if len(x) == 4)
    heartbeat_valid = ok == len(hb)
    put("board_seen", "PASS" if heartbeat_valid else "WARN",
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
  check_relay_payload = False
  if hb:
    b1 = Counter(x[1] for _, x in hb if len(x) > 1)
    markers = Counter(v & 0xFC for v in b1.elements())
    if len(markers) == 1 and 0 in markers:
      put("firmware_marker", "INFO", {"note": "no marker: firmware built without the heartbeat-marker patch"})
    elif len(markers) == 1:
      m = next(iter(markers))
      marker_version = m >> 3
      pass_radar_acc_bits = bool(m & 0x4)
      check_relay_payload = heartbeat_valid and marker_version >= 2 and pass_radar_acc_bits
      put("firmware_marker", "PASS", {"marker_version": marker_version, "pass_radar_acc_bits": pass_radar_acc_bits, "byte1": hex(m)})
    else:
      put("firmware_marker", "WARN", {"note": "byte 1 marker bits change within the log", "values": {hex(k): v for k, v in markers.items()}})

  # 6 radar ACC mirror
  mir = d.get("mirror", [])
  version = None
  if hb:
    vs = Counter((x[1] & 0xFC) >> 3 for _, x in hb if len(x) > 1)
    version = vs.most_common(1)[0][0] if vs else None
  if not mir:
    if version is not None and version >= 2:
      put("radar_acc_mirror", "FAIL", {"note": f"marker version {version} (mirror build) but no 0x{MIRROR_ID:X} on bus 0"})
    else:
      put("radar_acc_mirror", "SKIP", {"note": f"no 0x{MIRROR_ID:X}: firmware without the mirror patch"})
  else:
    ok = sum(len(x) == 8 and x[7] == toyota_checksum(MIRROR_ID, x) for _, x in mir)
    detail = {"frames": len(mir), "rate_hz": round(len(mir) / dur, 1) if dur else None, "checksum_ok": ok}
    verdict = "PASS" if ok == len(mir) else "FAIL"
    # Match on the bits shared by both firmware settings first. A nearby exact match takes priority over a
    # masked-only match, since two radar cycles can fall inside the timestamp window.
    if r343:
      import bisect
      mir_by_time = sorted(mir)
      mt = [t for t, _ in mir_by_time]
      matched = 0
      exact_matches = 0
      acc_bit_mismatches = 0
      for t, x in r343:
        if len(x) != 8:
          continue
        relay_valid = check_relay_payload and x[7] == toyota_checksum(0x343, x)
        masked_match = valid_pair = exact_match = False
        i = bisect.bisect_left(mt, t - 0.02)
        while i < len(mt) and mt[i] <= t + 0.02:
          y = mir_by_time[i][1]
          if (len(y) == 8 and y[:2] == x[:2] and y[4:7] == x[4:7]
              and (y[2] & 0x3F) == (x[2] & 0x3F) and (y[3] & 0xBF) == (x[3] & 0xBF)):
            masked_match = True
            if not relay_valid:
              break
            if y[7] == toyota_checksum(MIRROR_ID, y):
              valid_pair = True
              if y[:7] == x[:7]:
                exact_match = True
                break
          i += 1
        matched += masked_match
        exact_matches += exact_match
        acc_bit_mismatches += valid_pair and not exact_match
      detail["relayed_frames_matched"] = f"{matched}/{len(r343)}"
      if matched < 0.95 * len(r343):
        verdict = "FAIL"
      if check_relay_payload:
        detail["relayed_payload"] = {
          "exact_matches": exact_matches,
          "acc_bit_mismatches": acc_bit_mismatches,
          "unpaired_frames": len(r343) - exact_matches - acc_bit_mismatches,
        }
        if acc_bit_mismatches or exact_matches < 0.95 * len(r343):
          verdict = "FAIL"
    if op:
      t_op0, t_op1 = min(op), max(op)
      under = [x for t, x in mir if t_op0 + 0.3 < t <= t_op1 and ok == len(mir)]
      detail["frames_while_openpilot_sends"] = len(under)
      if len(under) == 0 and t_op1 - t_op0 > 2:
        verdict = "FAIL"
      if under:
        acc = [accel_cmd(x) for x in under]
        detail["radar_while_openpilot_sends"] = {
          "accel_cmd_min": round(min(acc), 3), "accel_cmd_max": round(max(acc), 3),
          "lead_frames": sum((x[2] >> 5) & 1 for x in under),
          "acc_malfunction_frames": sum((x[2] >> 2) & 1 for x in under),
          "radar_dirty_frames": sum((x[2] >> 3) & 1 for x in under),
          "distance_bit_frames": sum((x[2] >> 4) & 1 for x in under),
          "permit_braking_frames": sum((x[3] >> 6) & 1 for x in under)}
    put("radar_acc_mirror", verdict, detail)

  # 7 extras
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
