#!/usr/bin/env python3
"""Test tools/can_filter_flash.py against a simulated board (no hardware, no panda library).

The simulated board follows RetroPilot/ocelot source: smart_dsu's 0xF0 soft-loader entry and the bootstub's CAN flasher
(firmware/spi_flasher.h, GATEWAY: ISO-TP on 0x1 / 0x2, first / consecutive / flow-control frames only, spi_cb_rx ->
usb_cb_control_msg / usb_cb_ep2_out). Flash is modelled as NOR (programming can only clear bits), so a missing erase
shows up. It is a model of the C code, not the C code itself.

    python tools/test_can_filter_flash.py
"""
from __future__ import annotations

import os
import struct
import sys
import tempfile
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import can_filter_flash as cff  # noqa: E402

FLASH_BASE = 0x08000000
FLASH_SIZE = sum(cff.SECTOR_SIZES)


def make_image(n_code: int, good_sig: bool = True) -> bytes:
  body = bytes((i * 7 + 3) & 0xFF for i in range(n_code)) + b"VERS" + struct.pack("<I", 2)
  dat = struct.pack("<I", len(body)) + body[4:]
  return dat + (bytes(range(128)) if good_sig else bytes(128))  # stand-in signature; all zero = fails the check


class SimBoard:
  def __init__(self, enters=True, marker=0x00, speed_kph=0.0, heartbeat=True, drop_cf_at=None):
    self.flash = bytearray(b"\xff" * FLASH_SIZE)
    self.flash[0:0x4000] = b"\xb5" * 0x4000          # bootstub, must survive
    self.mode = "app" if heartbeat else "dead"
    self.enters, self.marker, self.speed = enters, marker, speed_kph
    self.out = []                                     # frames the board sends: (addr, dat)
    self.locked, self.unlocked, self.prog = True, False, 0
    self.buf, self.remain = bytearray(), 0
    self.resp, self.resp_idx = b"", 0
    self.counter = 0
    self.boots = 0
    self.cf_seen, self.drop_cf_at = 0, drop_cf_at

  # ---- app (smart_dsu) ----
  def tick(self):
    if self.mode == "app":
      for _ in range(5):
        d = bytearray([0, self.marker, 0x50 | (self.counter & 0xF), 0])
        d[3] = cff.toyota_checksum(0x2FF, bytes(d))
        self.out.append((0x2FF, bytes(d)))
        self.counter += 1
    v = int(self.speed * 100)  # the car's speed frame, present whatever the board does
    self.out.append((0xB4, bytes([0, 0, 0, 0, 0, v >> 8, v & 0xFF, 0])))

  def rx(self, addr, dat):
    if self.mode == "app" and addr == cff.ENTER_ADDR and dat == cff.ENTER_DATA and self.enters:
      self.mode = "flasher"
      self.locked, self.unlocked, self.prog = True, False, 0
    elif self.mode == "flasher" and addr == cff.BL_IN:
      if dat[0] & 0xF0 == 0x20:
        self.cf_seen += 1
        if self.cf_seen == self.drop_cf_at:
          return  # a lost frame on the bus
      self._isotp(dat)

  # ---- bootstub CAN flasher (spi_flasher.h) ----
  def _isotp(self, dat):
    t = dat[0] & 0xF0
    if t == 0x30:
      while len(self.resp) > self.resp_idx:
        self.out.append((cff.BL_OUT, (bytes([0x20 | (self.resp_n & 0xF)]) + self.resp[self.resp_idx:self.resp_idx + 7]).ljust(8, b"\x00")))
        self.resp_idx += 7
        self.resp_n += 1
    elif t == 0x20:
      if self.remain > 0:
        self.buf += dat[1:8]
        self.remain -= 7
      if self.remain <= 0:
        out = self._spi_cb_rx(bytes(self.buf))
        if len(out) <= 7:
          self.out.append((cff.BL_OUT, (bytes([len(out)]) + out).ljust(8, b"\x00")))
          self.resp, self.resp_idx = b"", 0
        else:
          self.out.append((cff.BL_OUT, bytes([0x10 | (len(out) >> 8), len(out) & 0xFF]) + out[:6]))
          self.resp, self.resp_idx, self.resp_n = out, 6, 1
    elif t == 0x10:
      n = ((dat[0] & 0xF) << 8) | dat[1]
      self.buf = bytearray(dat[2:8])
      if n < 0x110 - 0x10:
        self.remain = n - 6
      self.out.append((cff.BL_OUT, bytes(8)[:0] + bytes([0x30]) + bytes(7)))

  def _spi_cb_rx(self, data):
    if data[0] == 0:
      _, request, value, _index, _length = struct.unpack("<BBHHH", data[4:12])
      resp = bytearray(12)
      resp[0], resp[2], resp[3] = 0xFF, request, (~request) & 0xFF
      resp[4:8] = b"\xde\xad\xd0\x0d"
      if request == 0xB0:
        resp[1] = 0xFF
      elif request == 0xB1:
        if self.locked:
          self.locked = False
          resp[1] = 0xFF
        self.unlocked, self.prog = True, 0x08004000
      elif request == 0xB2:
        if value != 0 and value < 12 and self.unlocked:
          base = sum(cff.SECTOR_SIZES[:value])
          self.flash[base:base + cff.SECTOR_SIZES[value]] = b"\xff" * cff.SECTOR_SIZES[value]
          resp[1] = 0xFF
      elif request == 0xD8:
        self._reset()
        return b""
      resp[8:12] = struct.pack("<I", self.prog)
      return bytes(resp)
    if data[0] == 2:
      n = data[2]
      for i in range(n // 4):
        off = self.prog - FLASH_BASE
        word = data[4 + 4 * i:8 + 4 * i]
        self.flash[off:off + 4] = bytes(a & b for a, b in zip(self.flash[off:off + 4], word))  # NOR program
        self.prog += 4
      return b""
    return b""

  def _reset(self):
    self.boots += 1
    app = bytes(self.flash[0x4000:])
    n = struct.unpack("<I", app[:4])[0]
    ok = 8 <= n < len(app) and app[n - 8:n - 4] == b"VERS" and app[n:n + 128] != bytes(128)
    self.mode = "app" if ok else "flasher"
    self.marker = 0x0C if ok else self.marker


class SimPanda:
  def __init__(self, board, release=False, fail_send_at=None):
    self.board, self.release = board, release
    self.safety = cff.NO_OUTPUT
    self.sent = []
    self.modes = []
    self.fail_send_at = fail_send_at  # raise like a panda SPI error on this send (0-based)

  def set_safety_mode(self, mode):
    self.modes.append(mode)
    self.safety = mode if not (self.release and mode == cff.ALL_OUTPUT) else cff.NO_OUTPUT

  def health(self):
    return {"safety_mode": self.safety}

  def can_send(self, addr, dat, bus):
    assert self.safety == cff.ALL_OUTPUT, "sent a frame without all-output mode"
    if self.fail_send_at is not None and len(self.sent) == self.fail_send_at:
      raise OSError("simulated PandaSpiException")
    self.sent.append((addr, dat))
    self.board.rx(addr, dat)
    self.board.out.append(("echo", addr, dat))

  def can_recv(self):
    self.board.tick()
    msgs = []
    for m in self.board.out:
      if m[0] == "echo":
        msgs.append((m[1], m[2], 128))       # tx echo: must be ignored
      else:
        msgs.append((m[0], m[1], 0))
    self.board.out = []
    return msgs


def args_for(path, **kw):
  base = {"image": path, "dry_run": False, "resume": False, "bus": 0, "listen": 0.05, "boot_wait": 0.0, "yes": True}
  base.update(kw)
  return SimpleNamespace(**base)


def run_case(name, image_bytes, board=None, release=False, confirm="FLASH", panda=None, **kw):
  board = board or SimBoard()
  panda = panda or SimPanda(board, release=release)
  with tempfile.NamedTemporaryFile(suffix=".bin.signed", delete=False) as f:
    f.write(image_bytes)
  logs = []
  rc = cff.run(args_for(f.name, **kw), panda=panda, confirm=lambda _: confirm, log=logs.append)
  os.unlink(f.name)
  return rc, board, panda, logs


def main():
  img = make_image(14068)
  failures = []

  def check(cond, msg):
    if not cond:
      failures.append(msg)
    print(("ok   " if cond else "FAIL ") + msg)

  rc, board, panda, logs = run_case("flash", img)
  padded = img + b"\xff" * (-len(img) % 4)
  check(rc == 0, f"flash succeeds (rc {rc}; {logs[-1] if logs else ''})")
  check(bytes(board.flash[0x4000:0x4000 + len(padded)]) == padded, "flash holds the image")
  check(bytes(board.flash[:0x4000]) == b"\xb5" * 0x4000, "bootstub (sector 0) untouched")
  check(board.boots == 1 and board.mode == "app", "board reset once into the new image")
  check(panda.safety == cff.NO_OUTPUT, "panda left in no-output mode")

  rc, board, panda, _ = run_case("odd length", make_image(14069))
  check(rc == 0 and board.mode == "app", "image whose length is not a multiple of 4 is padded and flashed")

  big = make_image(0x9000)  # spans sectors 1-3
  rc, board, panda, logs = run_case("multi-sector", big)
  check(rc == 0 and bytes(board.flash[0x4000:0x4000 + len(big)]) == big + b"\xff" * (-len(big) % 4), "image over three sectors")

  board = SimBoard()
  board.flash[0x8000:0x8010] = b"\x00" * 16  # stale data in a sector the image needs
  rc, board, _, _ = run_case("stale", make_image(0x5000), board=board)
  check(rc == 0 and board.flash[0x8000:0x8010] != b"\x00" * 16, "sectors are erased before programming")

  rc, board, panda, _ = run_case("dry", img, dry_run=True)
  check(rc == 0 and not panda.sent and board.mode == "app" and panda.safety == cff.NO_OUTPUT, "dry run sends nothing, restores no-output")

  rc, board, panda, logs = run_case("release", img, release=True)
  check(rc == 1 and not panda.sent, "release panda firmware: refused, nothing sent")

  rc, board, panda, _ = run_case("moving", img, board=SimBoard(speed_kph=12.5))
  check(rc == 1 and not panda.sent and cff.ALL_OUTPUT not in panda.modes, "car moving: refused before all-output, nothing sent")

  rc, board, panda, logs = run_case("no board", img, board=SimBoard(heartbeat=False))
  check(rc == 1 and not panda.sent and cff.ALL_OUTPUT not in panda.modes and "--resume" in logs[-1],
        "no heartbeat: refused before all-output, points to --resume")

  rc, board, panda, _ = run_case("no confirm", img, yes=False, confirm="no")
  check(rc == 1 and not panda.sent, "confirmation not typed: nothing sent")

  rc, board, panda, _ = run_case("bad image", img[:-1])
  check(rc == 1 and not panda.sent, "malformed image: refused, nothing sent")

  rc, board, panda, logs = run_case("ignores entry", img, board=SimBoard(enters=False))
  check(rc == 2 and board.mode == "app" and "Nothing was erased" in logs[-1], "board does not enter the flasher: failure, nothing erased")

  rc, board, panda, _ = run_case("resume while running", img, resume=True)
  check(rc == 1 and not panda.sent and cff.ALL_OUTPUT not in panda.modes, "--resume with a running board: refused, nothing sent")

  board = SimBoard(drop_cf_at=200)
  rc, board, panda, logs = run_case("lost frame", img, board=board)
  check(rc == 2 and board.mode == "flasher" and "--resume" in logs[-1], "frame lost mid-write: failure, board waits in its flasher")
  board.drop_cf_at = None
  rc, board, panda, logs = run_case("resume after lost frame", img, board=board, resume=True)
  check(rc == 0 and board.mode == "app" and bytes(board.flash[0x4000:0x4000 + len(padded)]) == padded,
        "--resume after the lost frame flashes the image")

  rc, board, panda, logs = run_case("bad signature", make_image(14068, good_sig=False))
  check(rc == 2 and board.mode == "flasher" and "--resume" in logs[-1], "image failing the signature: board stays in its flasher")
  rc, board, panda, logs = run_case("resume after bad signature", img, board=board, resume=True)
  check(rc == 0 and board.mode == "app", "--resume with a good image recovers it")

  rc, board, panda, logs = run_case("dry run release", img, release=True, dry_run=True)
  check(rc == 1 and not panda.sent and "release build" in logs[-1], "dry run reports a release panda build")

  board = SimBoard()
  rc, board, panda, logs = run_case("panda error mid-write", img, board=board, panda=SimPanda(board, fail_send_at=300))
  check(rc == 2 and board.mode == "flasher" and "--resume" in logs[-1] and panda.safety == cff.NO_OUTPUT,
        "panda transport error mid-write: failure that points to --resume, no-output restored")
  board = SimBoard()
  rc, board, panda, logs = run_case("panda error at entry", img, board=board, panda=SimPanda(board, fail_send_at=0))
  check(rc == 2 and board.mode == "app" and "Nothing was erased" in logs[-1], "panda error on the first send: failure, nothing erased")

  print(f"\n{len(failures)} failure(s)")
  return 1 if failures else 0


if __name__ == "__main__":
  sys.exit(main())
