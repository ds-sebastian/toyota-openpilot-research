#!/usr/bin/env python3
"""Reflash a radar CAN filter (ocelot running RetroPilot smart_dsu) over the car's CAN bus from a comma device.

How it works (RetroPilot/ocelot source, read 2026-12):
  - smart_dsu reboots into its soft-loader when it receives CAN id 0xF0 with data ce fa ad de 1e 0b b0 0a on CAN1 (car side)
  - the ocelot bootstub (built with -DGATEWAY) then runs a CAN flasher on CAN1: ISO-TP requests on 0x1, replies on 0x2,
    carrying the same commands as USB flashing (0xb0 echo, 0xb1 unlock, 0xb2 erase sector, endpoint-2 data, 0xd8 reset)
  - the flasher never erases sector 0 (the bootstub). A failure before the erase changes nothing (restart the car); after
    it, the board waits in its flasher with no heartbeat: rerun with --resume, or flash over USB
  - all-output mode also closes the comma harness relay (camera cut from the car bus) until the script restores no-output;
    the listen-only checks run before it is set

Requirements and risks:
  - the comma's panda must run a debug build (non-RELEASE, ALLOW_DEBUG): only that build offers the all-output safety mode
    needed to send ids 0xF0 / 0x1. The script checks this and stops if the mode is refused
  - openpilot must be stopped (it owns the panda); reboot the device afterwards
  - car parked, ignition on. While the board is in the flasher it relays nothing, so the radar is cut off from the car:
    PCS / cruise warnings until the board is back (a restart of the car clears them)
  - IMAGE is a signed smart_dsu app image (firmware/obj/smart_dsu.bin.signed from the ocelot build). The script checks its
    structure, not that it is smart_dsu: flashing another project's image turns the board into that project

    python can_filter_flash.py IMAGE --dry-run     # checks only, transmits nothing
    python can_filter_flash.py IMAGE               # checks, asks for confirmation, flashes
    python can_filter_flash.py IMAGE --resume      # after a failed update: the board waits in its flasher (no heartbeat)

Exit status: 0 flashed and heartbeat back, 1 refused by a check (nothing sent), 2 failed during or after flashing.
"""
from __future__ import annotations

import argparse
import hashlib
import struct
import subprocess
import sys
import time
from collections import Counter

ALL_OUTPUT, NO_OUTPUT = 17, 19          # opendbc CarParams.SafetyModel
ENTER_ADDR = 0xF0
ENTER_DATA = struct.pack("<II", 0xDEADFACE, 0x0AB00B1E)
BL_IN, BL_OUT = 0x1, 0x2                # flasher request / reply ids
HEARTBEAT, SPEED = 0x2FF, 0xB4
APP_START = 0x08004000
SECTOR_SIZES = [0x4000] * 4 + [0x10000] + [0x20000] * 11   # STM32F413
RSANUMBYTES = 128
CHUNK = 0x10                             # data bytes per endpoint-2 write, as the panda / pedal flasher sends
REQ_IN = 0xC0                            # USB bmRequestType vendor | device-to-host, as panda's REQUEST_IN


class FlashError(Exception):
  erased = False


def toyota_checksum(addr: int, dat: bytes) -> int:
  return (len(dat) + (addr & 0xFF) + ((addr >> 8) & 0xFF) + sum(dat[:-1])) & 0xFF


def check_image(code: bytes) -> dict:
  """Structure checks the bootstub also makes (length word, VERS tag); the RSA signature is left to the bootstub."""
  if len(code) < 8 + RSANUMBYTES:
    raise FlashError(f"image too short ({len(code)} bytes)")
  n = struct.unpack("<I", code[:4])[0]
  if n + RSANUMBYTES != len(code):
    raise FlashError(f"length word {n} + {RSANUMBYTES}-byte signature != file size {len(code)}: not a SETLEN-signed image")
  tag, vers = struct.unpack("<II", code[n - 8:n])
  if tag != 0x53524556 or vers < 2:
    raise FlashError("no VERS tag in the signed area: not an ocelot / panda app image")
  padded = code + b"\xff" * (-len(code) % 4)
  sectors, end, addr = [], APP_START + len(padded), APP_START
  for i, size in enumerate(SECTOR_SIZES):
    base = 0x08000000 + sum(SECTOR_SIZES[:i])
    if i == 0:
      continue
    if base < end and base + size > addr:
      sectors.append(i)
  if end > 0x08000000 + sum(SECTOR_SIZES):
    raise FlashError("image larger than the flash")
  return {"bytes": len(code), "padded": padded, "sectors": sectors, "sha256": hashlib.sha256(code).hexdigest()}


class Bus:
  """CAN access through a panda-like object (can_send, can_recv)."""

  def __init__(self, panda, bus: int):
    self.p, self.bus = panda, bus

  def send(self, addr: int, dat: bytes):
    try:
      self.p.can_send(addr, bytes(dat), self.bus)
    except Exception as e:  # panda SPI / USB errors (e.g. PandaSpiException after its own retries)
      raise FlashError(f"panda error while sending: {e!r}") from e

  def recv(self):
    try:
      msgs = self.p.can_recv()
    except Exception as e:
      raise FlashError(f"panda error while receiving: {e!r}") from e
    for m in msgs:
      addr, dat, src = (m[0], m[1], m[2]) if len(m) == 3 else (m[0], m[2], m[3])
      if src == self.bus:
        yield addr, bytes(dat)

  def listen(self, seconds: float):
    out, t_end = [], time.monotonic() + seconds
    while time.monotonic() < t_end:
      out.extend(self.recv())
      time.sleep(0.005)
    return out


class Flasher:
  """ISO-TP client for the ocelot bootstub's CAN flasher (spi_flasher.h, GATEWAY)."""

  def __init__(self, bus: Bus, timeout: float = 1.0):
    self.bus, self.timeout = bus, timeout

  def _wait(self, want):
    t_end = time.monotonic() + self.timeout
    while time.monotonic() < t_end:
      for addr, dat in self.bus.recv():
        if addr == BL_OUT and want(dat):
          return dat
      time.sleep(0.001)
    raise FlashError("flasher did not answer")

  def transact(self, payload: bytes, reply: bool = True) -> bytes:
    # the flasher only handles first / consecutive frames, so every request is >= 8 bytes (control 12, data 4 + 4..16)
    assert 8 <= len(payload) < 0xF0
    self.bus.send(BL_IN, bytes([0x10 | (len(payload) >> 8), len(payload) & 0xFF]) + payload[:6])
    self._wait(lambda d: d[0] & 0xF0 == 0x30)
    rest, idx = payload[6:], 1
    while rest:
      self.bus.send(BL_IN, (bytes([0x20 | (idx & 0xF)]) + rest[:7]).ljust(8, b"\x00"))
      rest, idx = rest[7:], idx + 1
    if not reply:
      return b""
    first = self._wait(lambda d: d[0] & 0xF0 in (0x00, 0x10))
    if first[0] & 0xF0 == 0x00:
      return first[1:1 + (first[0] & 0xF)]
    total = ((first[0] & 0xF) << 8) | first[1]
    data = bytearray(first[2:8])
    self.bus.send(BL_IN, bytes([0x30]) + bytes(7))
    while len(data) < total:
      data += self._wait(lambda d: d[0] & 0xF0 == 0x20)[1:8]
    return bytes(data[:total])

  def control(self, request: int, value: int = 0, index: int = 0, length: int = 0, reply: bool = True) -> bytes:
    return self.transact(struct.pack("<HHBBHHH", 0, 0, REQ_IN, request, value, index, length), reply)

  def write(self, data: bytes) -> bytes:
    return self.transact(struct.pack("<HH", 2, len(data)) + data)


def heartbeat_summary(frames):
  hb = [d for a, d in frames if a == HEARTBEAT and len(d) == 4 and d[3] == toyota_checksum(HEARTBEAT, d)]
  marker = Counter(d[1] & 0xFC for d in hb)
  return len(hb), (marker.most_common(1)[0][0] if marker else None)


def speeds_kph(frames):
  return [((d[5] << 8) | d[6]) * 0.01 for a, d in frames if a == SPEED and len(d) == 8]


def preflight(bus: Bus, listen_s: float) -> dict:
  frames = bus.listen(listen_s)
  n_hb, marker = heartbeat_summary(frames)
  v = speeds_kph(frames)
  return {"frames": len(frames), "heartbeats": n_hb, "marker": marker, "speed_frames": len(v), "max_speed_kph": max(v) if v else None}


def flash(bus: Bus, image: dict, log=print, enter_wait: float = 5.0, resume: bool = False) -> None:
  """Raises FlashError; its .erased says whether the old firmware may already be gone."""
  t_end = time.monotonic() + enter_wait
  if not resume:
    for _ in range(3):
      bus.send(ENTER_ADDR, ENTER_DATA)
      time.sleep(0.02)
    # wait for the heartbeat to stop: while smart_dsu still runs it relays car-side frames to the radar, so the flasher's
    # 0x1 requests are only sent once the board has rebooted into the bootstub
    quiet_since = time.monotonic()
    while time.monotonic() - quiet_since < 0.3:
      if any(a == HEARTBEAT for a, _ in bus.recv()):
        quiet_since = time.monotonic()
      if time.monotonic() > t_end:
        raise FlashError("the board kept sending its heartbeat: it did not reboot into its flasher")
      time.sleep(0.005)
  fl = Flasher(bus, timeout=0.2)
  while True:
    try:
      echo = fl.control(0xB0, length=0xC)
      break
    except FlashError:
      if time.monotonic() > t_end:
        raise FlashError("no answer from the board's flasher (0x2)") from None
  if echo[4:8] != b"\xde\xad\xd0\x0d":
    raise FlashError(f"unexpected flasher echo {echo.hex()}")
  log("flasher answered")
  fl.timeout = 6.0  # a 128 KB sector erase can take seconds; the board answers once it is done
  fl.control(0xB1)
  try:
    for s in image["sectors"]:
      r = fl.control(0xB2, value=s)
      if len(r) < 2 or r[1] != 0xFF:
        raise FlashError(f"erase of sector {s} refused ({r.hex()})")
    log(f"erased sectors {image['sectors']}")
    fl.timeout = 1.0
    code = image["padded"]
    for i in range(0, len(code), CHUNK):
      fl.write(code[i:i + CHUNK])
    log(f"wrote {len(code)} bytes")
    fl.control(0xD8, reply=False)  # reset into the new image; the board reboots before it can answer
  except FlashError as e:
    e.erased = True
    raise


def pandad_running() -> bool:
  try:
    # match the process name exactly: `pgrep -f pandad` also matched the ssh command line that ran this script
    return subprocess.run(["pgrep", "-x", "pandad"], capture_output=True).returncode == 0
  except FileNotFoundError:
    return False


def run(args, panda=None, confirm=input, log=print) -> int:
  try:
    image = check_image(open(args.image, "rb").read())
  except (OSError, FlashError) as e:
    log(f"REFUSED: {e}")
    return 1
  log(f"image {args.image}: {image['bytes']} bytes, sha256 {image['sha256'][:16]}..., erases sectors {image['sectors']}")

  if panda is None:
    if pandad_running():
      log("REFUSED: openpilot is running (pandad). Stop it first (`sudo systemctl stop comma`) and reboot the device when done")
      return 1
    from panda import Panda  # only on a device or a PC with a panda
    panda = Panda()  # disable_checks=True (default): no host heartbeat needed while flashing
  bus = Bus(panda, args.bus)

  # 1. listen-only checks, before the safety mode is touched (all-output also closes the harness relay)
  try:
    pf = preflight(bus, args.listen)
  except FlashError as e:
    log(f"REFUSED: {e}; nothing sent")
    return 1
  log(f"bus {args.bus}: {pf['frames']} frames in {args.listen} s, board heartbeats {pf['heartbeats']}, "
      f"marker {pf['marker'] if pf['marker'] is None else hex(pf['marker'])}, speed frames {pf['speed_frames']}, "
      f"max speed {pf['max_speed_kph']} km/h")
  if pf["speed_frames"] == 0 or pf["max_speed_kph"] > 0:
    log("REFUSED: the car is not provably stopped (0xB4 speed missing or above 0); nothing sent")
    return 1
  if args.resume and pf["heartbeats"] >= 10:
    log("REFUSED: --resume, but the board is running normally (heartbeat present); run without --resume; nothing sent")
    return 1
  if not args.resume and pf["heartbeats"] < 10:
    log("REFUSED: no board heartbeat (0x2FF) on this bus: board unpowered, ignition off, wrong bus, or the board is "
        "waiting in its flasher after a failed update (then rerun with --resume); nothing sent")
    return 1

  # 2. all-output, verified, then confirmation
  try:
    panda.set_safety_mode(ALL_OUTPUT)
    mode = panda.health()["safety_mode"]
    if mode != ALL_OUTPUT:
      log(f"REFUSED: the panda refused all-output mode (safety mode {mode}): its firmware is a release build. "
          "A debug panda build is needed to send these ids; nothing was sent")
      return 1
    if args.dry_run:
      log("dry run: all checks passed (all-output available); nothing sent")
      return 0
    if args.resume:
      log("Resuming: the board is assumed to be waiting in its flasher. The radar stays cut off from the car until it is flashed.")
    else:
      log("About to flash. The radar is cut off from the car until the board restarts; PCS / cruise warnings are expected.")
    if not args.yes and confirm("Type FLASH to continue: ").strip() != "FLASH":
      log("aborted, nothing sent")
      return 1
    try:
      flash(bus, image, log, resume=args.resume)
    except FlashError as e:
      if e.erased or args.resume:
        log(f"FAILED: {e}. The board's old firmware is erased or incomplete: it waits in its flasher and relays nothing "
            "(radar cut off). Rerun with --resume, or flash it over USB")
      else:
        log(f"FAILED: {e}. Nothing was erased. If the board reached its flasher it relays nothing until restarted: switch "
            "the car off and on, and it boots its old firmware")
      return 2
    time.sleep(args.boot_wait)
    try:
      post = preflight(bus, args.listen)
    except FlashError as e:
      log(f"FAILED: the image was written but the check after the reset failed ({e}). Run the tool again with --dry-run: "
          "a heartbeat means the board runs the new image, none means rerun with --resume")
      return 2
    if post["heartbeats"] < 10:
      log("FAILED: no heartbeat after the reset. The image likely failed the bootstub's signature check, so the board "
          "waits in its flasher: rerun with --resume and a correctly signed image, or flash over USB")
      return 2
    log(f"done: heartbeat back, marker {post['marker'] if post['marker'] is None else hex(post['marker'])}. "
        "Restart the car to clear warnings, reboot the comma, then run tools/check_can_filter.py on the next drive")
    return 0
  finally:
    panda.set_safety_mode(NO_OUTPUT)


def main():
  ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
  ap.add_argument("image", help="signed smart_dsu image (firmware/obj/smart_dsu.bin.signed)")
  ap.add_argument("--dry-run", action="store_true", help="checks only (incl. that all-output is available); transmits nothing")
  ap.add_argument("--resume", action="store_true", help="the board waits in its flasher after a failed update (no heartbeat): "
                  "skip the 0xF0 entry and flash")
  ap.add_argument("--bus", type=int, default=0, help="panda bus that carries the board's heartbeat (0 on a comma 3 / 3X)")
  ap.add_argument("--listen", type=float, default=2.0, help="seconds to listen before and after flashing")
  ap.add_argument("--boot-wait", type=float, default=3.0, help="seconds to wait after the reset")
  ap.add_argument("--yes", action="store_true", help="skip the FLASH confirmation")
  sys.exit(run(ap.parse_args()))


if __name__ == "__main__":
  main()
