#!/usr/bin/env python3
"""check_can_filter.py's analysis on synthetic bus data (no openpilot or logs needed).

Builds what a board running smart_dsu with the heartbeat-marker and radar-ACC-mirror patches puts on bus 0 (heartbeat,
relayed radar 0x343 until openpilot takes over, the mirror throughout) and checks the verdicts, plus the cases where
the mirror is missing, stops at the takeover, has a bad checksum or does not match the relayed frames.

    python tools/test_check_can_filter.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_can_filter as ccf  # noqa: E402

DT_HB, DT_ACC = 0.02, 0.03


def frame(addr, body):
  b = bytes(body) + b"\x00"
  return b[:-1] + bytes([ccf.toyota_checksum(addr, b)])


def radar_343(i, lead=True, pb=0):
  cmd = (-300 - i) & 0xFFFF  # ACCEL_CMD -0.3 m/s^2 and falling
  return frame(0x343, [cmd >> 8, cmd & 0xFF, 0x43 | (0x20 if lead else 0), pb << 6, 0, 0, 0])


def bus(t_end=10.0, t_op=4.0, marker_version=2, mirror=True, mirror_stops_at_op=False, bad_mirror_checksum=False,
        mirror_differs=False, pass_radar_acc_bits=True):
  d = {"hb": [], "radar343": [], "op343": [], "radar344": 400, "radar_uds_sent": [], "aa": 0, "mirror": [], "t_end": t_end}
  n = int(t_end / DT_HB)
  for i in range(n):
    t = i * DT_HB
    state = 0 if t < t_op + 0.5 else 5
    b1 = (marker_version << 3) | (0x4 if marker_version and pass_radar_acc_bits else 0)
    d["hb"].append((t, frame(0x2FF, [0, b1, (state << 4) | (i & 0xF)])))
  for i in range(int(t_end / DT_ACC)):
    t = i * DT_ACC
    x = radar_343(i)
    if t < t_op:
      d["radar343"].append((t, x))
    if t >= t_op:
      d["op343"].append(t + 0.001)
    if mirror and not (mirror_stops_at_op and t >= t_op):
      y = bytearray(x)
      if mirror_differs:
        y[0] ^= 0x01
      y = frame(ccf.MIRROR_ID, y[:7])
      if bad_mirror_checksum:
        y = y[:7] + bytes([(y[7] + 1) & 0xFF])
      d["mirror"].append((t + 0.0005, y))
  return d


def main():
  failures = []

  def check(cond, msg):
    if not cond:
      failures.append(msg)
    print(("ok   " if cond else "FAIL ") + msg)

  r = ccf.check_data(bus())
  c = r["checks"]
  m = c["radar_acc_mirror"]
  check(m["verdict"] == "PASS", f"mirror build: PASS ({m})")
  check(m["relayed_frames_matched"].split("/")[0] == m["relayed_frames_matched"].split("/")[1], "every relayed frame has its mirror")
  check(m["relayed_payload"] == {"exact_matches": 134, "acc_bit_mismatches": 0, "unpaired_frames": 0},
        "pass-through build: all seven payload bytes match")
  check(m["frames_while_openpilot_sends"] > 150, "mirror keeps coming while openpilot sends")
  under = m["radar_while_openpilot_sends"]
  check(under["accel_cmd_max"] < -0.4 and under["lead_frames"] > 0 and under["permit_braking_frames"] == 0,
        "radar's ACCEL_CMD / lead / PERMIT_BRAKING decoded from the mirror")
  check(c["firmware_marker"]["marker_version"] == 2, "marker version 2 read from the heartbeat")
  check(c["radar_0x343_blocked"]["verdict"] == "PASS", "the mirror is not counted as a radar 0x343 leak")

  check(ccf.check_data(bus(mirror=False))["checks"]["radar_acc_mirror"]["verdict"] == "FAIL", "version 2 without the mirror: FAIL")
  check(ccf.check_data(bus(mirror=False, marker_version=1))["checks"]["radar_acc_mirror"]["verdict"] == "SKIP",
        "version 1 board without the mirror: SKIP")
  check(ccf.check_data(bus(mirror=False, marker_version=0))["checks"]["radar_acc_mirror"]["verdict"] == "SKIP",
        "unmarked board: SKIP")
  check(ccf.check_data(bus(mirror_stops_at_op=True))["checks"]["radar_acc_mirror"]["verdict"] == "FAIL",
        "mirror that stops at the takeover: FAIL")
  check(ccf.check_data(bus(bad_mirror_checksum=True))["checks"]["radar_acc_mirror"]["verdict"] == "FAIL", "bad mirror checksum: FAIL")
  check(ccf.check_data(bus(mirror_differs=True))["checks"]["radar_acc_mirror"]["verdict"] == "FAIL",
        "mirror that does not match the relayed frames: FAIL")

  for byte, mask, field in ((2, 0xC0, "ACC_TYPE"), (3, 0x40, "PERMIT_BRAKING")):
    d = bus()
    t, relay = d["radar343"][0]
    changed = bytearray(relay[:7])
    changed[byte] ^= mask
    d["radar343"][0] = (t, frame(0x343, changed))
    m = ccf.check_data(d)["checks"]["radar_acc_mirror"]
    check(m["verdict"] == "FAIL" and m["relayed_payload"] == {"exact_matches": 133, "acc_bit_mismatches": 1, "unpaired_frames": 0},
          f"pass-through build with a relayed {field} change: FAIL with a diagnosed mismatch")

  for marker_version, passthrough, mixed in ((2, False, False), (0, False, False), (2, True, True)):
    d = bus(marker_version=marker_version, pass_radar_acc_bits=passthrough)
    if mixed:
      d["hb"][0] = (0, frame(0x2FF, [0, 0x10, 0]))
    t, relay = d["radar343"][0]
    d["radar343"][0] = (t, frame(0x343, relay[:3] + b"\x40" + relay[4:7]))
    m = ccf.check_data(d)["checks"]["radar_acc_mirror"]
    check(m["verdict"] == "PASS" and "relayed_payload" not in m,
          f"masked comparison still applies (marker version {marker_version}, pass-through {passthrough}, mixed {mixed})")

  d = bus()
  d["mirror"].pop(0)
  m = ccf.check_data(d)["checks"]["radar_acc_mirror"]
  check(m["verdict"] == "PASS" and m["relayed_payload"] == {"exact_matches": 133, "acc_bit_mismatches": 0, "unpaired_frames": 1},
        "a single missing mirror frame counts as unpaired within the existing allowance")

  d = bus()
  _, y = d["mirror"][0]
  d["mirror"].insert(0, (0, frame(ccf.MIRROR_ID, y[:3] + b"\x40" + y[4:7])))
  m = ccf.check_data(d)["checks"]["radar_acc_mirror"]
  check(m["verdict"] == "PASS" and m["relayed_payload"]["exact_matches"] == 134,
        "a nearby exact match takes priority over a masked-only candidate")

  m = ccf.check_data(bus(t_op=0))["checks"]["radar_acc_mirror"]
  check(m["verdict"] == "PASS" and "relayed_payload" not in m, "mirror-only segment has no relay payload comparison")

  print(f"\n{len(failures)} failure(s)")
  return 1 if failures else 0


if __name__ == "__main__":
  sys.exit(main())
